/*
 * Firmware update decisions that need no hardware: the release manifest,
 * version order, and when the pump may stop for the update. Pure functions,
 * tested in tests/ota. The update itself is in ota.c.
 */

#ifndef PUMP_OTA_MANIFEST_H_
#define PUMP_OTA_MANIFEST_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "app.h"

#define OTA_VERSION_SIZE 16u /* "255.255.65535" + NUL */
#define OTA_SHA256_SIZE  32u

/* What scripts/release.sh publishes (retained) for every pump. */
struct ota_manifest {
	char version[OTA_VERSION_SIZE];          /* "0.3.1" */
	char url[CONFIG_PUMP_OTA_URL_SIZE];      /* http://... of zephyr.signed.bin */
	uint8_t sha256[OTA_SHA256_SIZE];         /* of that file */
	char summary[CONFIG_PUMP_OTA_SUMMARY_SIZE]; /* release note, may be empty */
};

/*
 * {"version":"0.3.1","url":"http://...","sha256":"<64 hex>","summary":"..."}
 * Summary is optional, other members are ignored. Modifies `json`.
 * 0, or -EINVAL with *out untouched.
 */
int ota_manifest_parse(char *json, size_t len, struct ota_manifest *out);

/* "a.b.c" is newer than "x.y.z". False if either is not a version. */
bool ota_version_newer(const char *candidate, const char *running);

/*
 * The pump may stop for the bootloader's image swap now. The reservoir keeps
 * filling meanwhile, so wait for L dry, its lowest point in every cycle.
 * After CONFIG_PUMP_OTA_LOW_WAIT_S, H dry is enough (~81 mL left above H).
 * Never during a fault, an emergency or a manual run.
 */
bool ota_reboot_ok(const struct app_status *st, int64_t waited_s);

#endif /* PUMP_OTA_MANIFEST_H_ */
