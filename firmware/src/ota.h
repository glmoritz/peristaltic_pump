/*
 * Firmware update: announced over MQTT, downloaded over HTTP (Zephyr's
 * fota_http), installed by MCUboot. firmware/README.md "Firmware updates".
 *
 *   manifest (retained MQTT) -> offer -> Upgrade 1 -> download into slot1,
 *   SHA-256 -> wait until the reservoir is low -> test boot -> up for a while
 *   with MQTT connected -> confirmed. A reset before that rolls back.
 *
 * The work runs on the storage queue (persist.h) and on fota_http's own
 * thread. These functions take a mutex that may be held during a flash
 * write: never call them from the control thread.
 */

#ifndef PUMP_OTA_H_
#define PUMP_OTA_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "ota_manifest.h"

enum ota_phase {
	OTA_IDLE,
	OTA_STARTING,    /* accepted, the storage queue starts the download */
	OTA_DOWNLOADING,
	OTA_WAITING,     /* image ready, waiting for a low reservoir */
	OTA_REBOOTING,
};

struct ota_status {
	enum ota_phase phase;
	bool confirmed;                  /* false: running image is on its test boot */
	int32_t percent;                 /* download progress, -1 when unknown */
	char latest[OTA_VERSION_SIZE];   /* newest version known, at least the running one */
	char note[CONFIG_PUMP_OTA_SUMMARY_SIZE + 96]; /* what is going on, or the release note */
};

/* After params_init() and persist_init(). Detects a rollback. */
void ota_init(void);

/* A manifest arrived (modified while parsing); len 0 withdraws the offer. */
int ota_offer(char *json, size_t len);

/*
 * Install the offered version. force: reboot without waiting for the
 * reservoir; also accepted while already waiting.
 * -ENOENT nothing newer offered, -EBUSY already updating, -EAGAIN the running
 * image is not confirmed yet (slot1 holds the way back).
 */
int ota_install(bool force);

/* -EALREADY: nothing to cancel; -EBUSY: too late. */
int ota_cancel(void);

void ota_get_status(struct ota_status *out);
const char *ota_phase_name(enum ota_phase p);

/* Moves whenever ota_get_status() has something new to publish. */
uint32_t ota_generation(void);

#endif /* PUMP_OTA_H_ */
