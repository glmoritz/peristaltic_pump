/*
 * Firmware update state machine (ota.h). Rules it keeps, learnt on
 * hello_eink (docs/OTA.md there):
 *
 *  1. Never write slot1 while the running image is unconfirmed: it holds
 *     the image MCUboot would go back to. (fota_http refuses it as well.)
 *  2. slot1 is marked for the test boot only right before our own reboot.
 *     Marked at the end of the download, a power cut would install it at
 *     once, maybe with the reservoir full.
 *  3. No network never causes a reboot: an unconfirmed image just keeps
 *     running.
 *  4. The version in the image header must be the one announced, or the
 *     pump would be offered the same update forever.
 *
 * The signature is MCUboot's job: it never boots an image not signed with
 * keys/mcuboot-ecdsa-p256.pem, whoever wrote the manifest.
 */

#include "ota.h"

#include <errno.h>
#include <string.h>

#include <zephyr/app_version.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/mgmt/fota_http.h>
#include <zephyr/settings/settings.h>
#include <zephyr/storage/flash_map.h>
#include <zephyr/sys/atomic.h>

#include "app.h"
#include "persist.h"
#include "pumpnet.h"

LOG_MODULE_REGISTER(ota, LOG_LEVEL_INF);

#ifdef CONFIG_SOC_SERIES_ESP32C3
/*
 * The flash layout is FROZEN once a pump is flashed over USB: an update only
 * replaces the application, so it must find MCUboot's slots and the settings
 * where the first image left them. The table is the board's default; if a
 * Zephyr upgrade moves it, copy the old one into the overlay instead of
 * changing these numbers.
 */
BUILD_ASSERT((PARTITION_OFFSET(slot0_partition) == 0x20000) &&
	     (PARTITION_SIZE(slot0_partition) == 0x1c0000) &&
	     (PARTITION_OFFSET(slot1_partition) == 0x1e0000) &&
	     (PARTITION_SIZE(slot1_partition) == 0x1c0000) &&
	     (PARTITION_OFFSET(storage_partition) == 0x3b0000) &&
	     (PARTITION_SIZE(storage_partition) == 0x30000),
	     "the flash layout of pumps in use must not change");
#endif

BUILD_ASSERT(CONFIG_FOTA_HTTP_THREAD_PRIORITY > CONFIG_PUMP_NET_PRIO,
	     "the download writes flash: keep it below the control and network threads");

#define PERCENT_STEP 5 /* progress is published in steps of this many % */

/* ---- State, under `lock` ------------------------------------------------- */

static K_MUTEX_DEFINE(lock);
static enum ota_phase phase;
static struct ota_manifest offer;    /* latest manifest; version "" = none */
static struct ota_manifest job;      /* the one being installed */
static bool force_reboot;            /* do not wait for the reservoir */
static bool confirmed;               /* running image is permanent */
static int64_t ready_ms;             /* uptime when the image was ready */
static int32_t percent = -1;         /* published progress */
static char error[96];               /* why the last update failed, "" = fine */
static char error_version[OTA_VERSION_SIZE]; /* ... and to which version */
static char pending[OTA_VERSION_SIZE]; /* stored: version whose test boot we asked for */

static atomic_t generation;

/* ---- Written by fota_http's thread --------------------------------------- */

static atomic_t dl_percent;          /* -1 while the size is unknown */
static atomic_t dl_result;           /* valid once dl_done is set */
static atomic_t dl_done;

static void tick(struct k_work *w);
static K_WORK_DELAYABLE_DEFINE(tick_work, tick);

static void changed(void)
{
	(void)atomic_inc(&generation);
}

static void set_phase(enum ota_phase p)
{
	phase = p;
	percent = -1;
	changed();
}

static void fail(const char *what, int err)
{
	snprintk(error, sizeof(error), "Update to %s failed: %s (%d)", job.version, what, err);
	strcpy(error_version, job.version);
	LOG_ERR("%s", error);
	set_phase(OTA_IDLE);
}

/* ---- Stored state ----------------------------------------------------------- */

static int h_set(const char *key, size_t len, settings_read_cb read_cb, void *cb_arg)
{
	if ((strcmp(key, "pending") == 0) && (len < sizeof(pending))) {
		const ssize_t n = read_cb(cb_arg, pending, len);

		pending[(n > 0) ? (size_t)n : 0u] = '\0';
	}
	return 0;
}

SETTINGS_STATIC_HANDLER_DEFINE(pump_ota, "ota", NULL, h_set, NULL, NULL);

static void store_pending(const char *version)
{
	int err;

	if (version[0] != '\0') {
		strcpy(pending, version);
		err = settings_save_one("ota/pending", pending, strlen(pending));
	} else {
		pending[0] = '\0';
		err = settings_delete("ota/pending");
	}
	if (err != 0) {
		LOG_ERR("storing the pending version failed (%d)", err);
	}
}

/* ---- Download (callbacks on fota_http's thread: no lock here) ------------- */

static void on_progress(const struct fota_http_progress *p, void *user)
{
	ARG_UNUSED(user);
	if (p->total > 0u) {
		atomic_set(&dl_percent, (atomic_val_t)(((uint64_t)p->written * 100u) / p->total));
	}
}

static void on_done(int result, void *user)
{
	ARG_UNUSED(user);
	atomic_set(&dl_result, result);
	atomic_set(&dl_done, 1);
	persist_schedule(&tick_work, 0);
}

static void start_download(void)
{
	const struct fota_http_download_params p = {
		.url = job.url,
		.sha256 = job.sha256, /* job does not change until on_done() */
		.progress_cb = on_progress,
	};

	atomic_set(&dl_percent, -1);
	atomic_set(&dl_done, 0);
	const int err = fota_http_download_async(&p, on_done);

	if (err == 0) {
		LOG_INF("downloading %s from %s", job.version, job.url);
		set_phase(OTA_DOWNLOADING);
	} else {
		fail("download not started", err);
	}
}

/* Rule 4: the image says the version it was announced with. */
static bool header_matches(void)
{
	struct mcuboot_img_header h;
	char v[24] = "";

	if (fota_http_get_image_header(0u, &h) == 0) {
		snprintk(v, sizeof(v), "%u.%u.%u", h.h.v1.sem_ver.major, h.h.v1.sem_ver.minor,
			 h.h.v1.sem_ver.revision);
	}
	return strcmp(v, job.version) == 0;
}

static void download_step(void)
{
	if (atomic_get(&dl_done) != 0) {
		const int result = (int)atomic_get(&dl_result);

		if (result == -ECANCELED) {
			LOG_INF("download cancelled");
			set_phase(OTA_IDLE);
		} else if (result != 0) {
			fail("download", result);
		} else if (!header_matches()) {
			fail("image version differs from the announced one", -EBADMSG);
		} else {
			LOG_INF("%s verified, waiting for a low reservoir", job.version);
			ready_ms = k_uptime_get();
			set_phase(OTA_WAITING);
		}
	} else {
		const int32_t now = (int32_t)atomic_get(&dl_percent);

		if (now >= (percent + PERCENT_STEP)) {
			percent = now - (now % PERCENT_STEP);
			changed();
		}
	}
}

/* ---- Reboot into the update, confirm it ------------------------------------ */

static void reboot_step(void)
{
	struct app_status st;

	app_get_status(&st);
	if (force_reboot || ota_reboot_ok(&st, (k_uptime_get() - ready_ms) / MSEC_PER_SEC)) {
		const int err = fota_http_apply(0u, false); /* rule 2: only now */

		if (err == 0) {
			store_pending(job.version);
			LOG_WRN("rebooting into %s (test boot)", job.version);
			set_phase(OTA_REBOOTING);
			persist_request_restart(false);
		} else {
			fail("not marked for boot", err);
		}
	}
}

static void confirm_step(void)
{
	struct pumpnet_stats ns;

	pumpnet_get_stats(&ns);
	if (ns.mqtt_up && (k_uptime_get() >= ((int64_t)CONFIG_PUMP_OTA_CONFIRM_S * MSEC_PER_SEC))) {
		const int err = fota_http_confirm(0u);

		if (err == 0) {
			confirmed = true;
			store_pending("");
			LOG_INF("firmware %s confirmed", APP_VERSION_STRING);
			changed();
		} else {
			LOG_ERR("confirming the image failed (%d)", err);
		}
	}
}

/* Storage queue: one step, then again later while there is something to do. */
static void tick(struct k_work *w)
{
	ARG_UNUSED(w);
	(void)k_mutex_lock(&lock, K_FOREVER);
	switch (phase) {
	case OTA_STARTING:
		start_download();
		break;
	case OTA_DOWNLOADING:
		download_step();
		break;
	case OTA_WAITING:
		reboot_step();
		break;
	case OTA_IDLE:
	case OTA_REBOOTING:
	default:
		/* nothing to advance */
		break;
	}
	if (!confirmed) {
		confirm_step();
	}
	if ((phase != OTA_REBOOTING) && ((phase != OTA_IDLE) || !confirmed)) {
		persist_schedule(&tick_work, CONFIG_PUMP_OTA_TICK_MS);
	}
	(void)k_mutex_unlock(&lock);
}

/* ---- Interface ---------------------------------------------------------------- */

void ota_init(void)
{
	(void)settings_load_subtree("ota");
	confirmed = !fota_http_confirm_pending();
	LOG_INF("firmware %s, %s", APP_VERSION_STRING,
		confirmed ? "confirmed" : "TEST BOOT, not confirmed yet");

	if (pending[0] == '\0') {
		/* no update was under way */
	} else if (strcmp(pending, APP_VERSION_STRING) != 0) {
		/* We asked for a test boot of `pending` and are still the old
		 * image: MCUboot rolled it back or refused it. */
		snprintk(error, sizeof(error), "Update to %s was rolled back", pending);
		strcpy(error_version, pending);
		LOG_ERR("%s", error);
		store_pending("");
	} else if (confirmed) {
		/* reset between confirming and clearing the note */
		store_pending("");
	} else {
		/* on the test boot: cleared by confirm_step() */
	}

	if (!confirmed) {
		persist_schedule(&tick_work, CONFIG_PUMP_OTA_TICK_MS);
	}
}

int ota_offer(char *json, size_t len)
{
	struct ota_manifest m = {0};
	int rc = 0;

	if (len > 0u) {
		rc = ota_manifest_parse(json, len, &m);
	}
	if (rc == 0) {
		(void)k_mutex_lock(&lock, K_FOREVER);
		offer = m;
		if (strcmp(m.version, error_version) != 0) {
			error[0] = '\0'; /* another release: that failure is history */
		}
		(void)k_mutex_unlock(&lock);
		changed();
		LOG_INF("release on offer: %s", (m.version[0] != '\0') ? m.version : "none");
	} else {
		LOG_WRN("invalid release manifest ignored");
	}
	return rc;
}

int ota_install(bool force)
{
	int rc = 0;

	(void)k_mutex_lock(&lock, K_FOREVER);
	if ((phase == OTA_WAITING) && force) {
		force_reboot = true;
	} else if (phase != OTA_IDLE) {
		rc = -EBUSY;
	} else if (!ota_version_newer(offer.version, APP_VERSION_STRING)) {
		rc = -ENOENT;
	} else if (!confirmed) {
		rc = -EAGAIN;
	} else {
		job = offer;
		force_reboot = force;
		error[0] = '\0';
		set_phase(OTA_STARTING);
	}
	(void)k_mutex_unlock(&lock);
	if (rc == 0) {
		persist_schedule(&tick_work, 0);
	}
	return rc;
}

int ota_cancel(void)
{
	int rc = 0;

	(void)k_mutex_lock(&lock, K_FOREVER);
	switch (phase) {
	case OTA_STARTING:
	case OTA_WAITING:
		/* slot1 is not marked: the image there is never booted */
		set_phase(OTA_IDLE);
		break;
	case OTA_DOWNLOADING:
		(void)fota_http_cancel(); /* download_step() sees -ECANCELED */
		break;
	case OTA_REBOOTING:
		rc = -EBUSY;
		break;
	case OTA_IDLE:
	default:
		rc = -EALREADY;
		break;
	}
	(void)k_mutex_unlock(&lock);
	return rc;
}

void ota_get_status(struct ota_status *out)
{
	const char *note = "";

	(void)k_mutex_lock(&lock, K_FOREVER);
	const bool newer = ota_version_newer(offer.version, APP_VERSION_STRING);

	out->phase = phase;
	out->confirmed = confirmed;
	out->percent = percent;
	strcpy(out->latest, newer ? offer.version : APP_VERSION_STRING);
	if (phase == OTA_WAITING) {
		note = "Downloaded. Restarts when the reservoir is low.";
	} else if (phase == OTA_REBOOTING) {
		note = "Restarting into the new version.";
	} else if (error[0] != '\0') {
		note = error;
	} else if (!confirmed) {
		note = "Test boot: a reset now returns to the previous version.";
	} else if (newer) {
		note = offer.summary;
	} else {
		/* up to date */
	}
	snprintk(out->note, sizeof(out->note), "%s", note);
	(void)k_mutex_unlock(&lock);
}

const char *ota_phase_name(enum ota_phase p)
{
	static const char *const names[] = {
		[OTA_IDLE] = "idle",       [OTA_STARTING] = "starting",
		[OTA_DOWNLOADING] = "downloading", [OTA_WAITING] = "waiting",
		[OTA_REBOOTING] = "rebooting",
	};

	return ((uint32_t)p < (uint32_t)ARRAY_SIZE(names)) ? names[p] : "?";
}

uint32_t ota_generation(void)
{
	return (uint32_t)atomic_get(&generation);
}
