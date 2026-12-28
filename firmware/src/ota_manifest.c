#include "ota_manifest.h"

#include <errno.h>
#include <stdlib.h>
#include <string.h>

#include <zephyr/data/json.h>
#include <zephyr/sys/util.h>

#define VERSION_PARTS 3u

/* The JSON members, as pointers into the parsed text. */
struct manifest_json {
	const char *version;
	const char *url;
	const char *sha256;
	const char *summary;
};

static const struct json_obj_descr manifest_descr[] = {
	JSON_OBJ_DESCR_PRIM(struct manifest_json, version, JSON_TOK_STRING),
	JSON_OBJ_DESCR_PRIM(struct manifest_json, url, JSON_TOK_STRING),
	JSON_OBJ_DESCR_PRIM(struct manifest_json, sha256, JSON_TOK_STRING),
	JSON_OBJ_DESCR_PRIM(struct manifest_json, summary, JSON_TOK_STRING),
};

/* Exactly "a.b.c", with the ranges of an MCUboot image version. */
static bool version_parse(const char *s, uint32_t part[VERSION_PARTS])
{
	static const unsigned long max[VERSION_PARTS] = {UINT8_MAX, UINT8_MAX, UINT16_MAX};
	const char *p = s;
	bool ok = true;

	for (size_t i = 0u; ok && (i < VERSION_PARTS); i++) {
		const char sep = (i < (VERSION_PARTS - 1u)) ? '.' : '\0';
		char *end = NULL;
		const unsigned long v = strtoul(p, &end, 10);

		/* strtoul also takes signs and spaces: insist on a digit */
		ok = (*p >= '0') && (*p <= '9') && (v <= max[i]) && (*end == sep);
		part[i] = (uint32_t)v;
		p = &end[1];
	}
	return ok;
}

bool ota_version_newer(const char *candidate, const char *running)
{
	uint32_t a[VERSION_PARTS] = {0};
	uint32_t b[VERSION_PARTS] = {0};
	bool newer = false;

	if (version_parse(candidate, a) && version_parse(running, b)) {
		size_t i = 0u;

		while ((i < (VERSION_PARTS - 1u)) && (a[i] == b[i])) {
			i++;
		}
		newer = (a[i] > b[i]);
	}
	return newer;
}

/* Copy a whole string, or fail: a cut URL or UTF-8 text is worse than none. */
static bool copy_str(char *dst, size_t size, const char *src)
{
	const size_t n = strlen(src);
	const bool fits = (n < size);

	if (fits) {
		memcpy(dst, src, n + 1u);
	}
	return fits;
}

int ota_manifest_parse(char *json, size_t len, struct ota_manifest *out)
{
	const int64_t required = (int64_t)(BIT(0) | BIT(1) | BIT(2));
	struct manifest_json j = {0};
	struct ota_manifest m = {0};
	uint32_t part[VERSION_PARTS] = {0};
	int rc = -EINVAL;
	const int64_t got = json_obj_parse(json, len, manifest_descr, ARRAY_SIZE(manifest_descr),
					   &j);

	if ((got >= 0) && ((got & required) == required) && version_parse(j.version, part) &&
	    copy_str(m.version, sizeof(m.version), j.version) &&
	    (strncmp(j.url, "http://", strlen("http://")) == 0) &&
	    copy_str(m.url, sizeof(m.url), j.url) &&
	    copy_str(m.summary, sizeof(m.summary), (j.summary != NULL) ? j.summary : "") &&
	    (strlen(j.sha256) == (2u * OTA_SHA256_SIZE)) &&
	    (hex2bin(j.sha256, 2u * OTA_SHA256_SIZE, m.sha256, sizeof(m.sha256)) ==
	     OTA_SHA256_SIZE)) {
		*out = m;
		rc = 0;
	}
	return rc;
}

bool ota_reboot_ok(const struct app_status *st, int64_t waited_s)
{
	const bool healthy = !st->problem && !st->sensor_fault && !st->overflow && !st->manual &&
			     (st->state != CTL_EMERGENCY) && (st->state != CTL_SENSOR_FAULT);

	return healthy && !st->high_wet &&
	       (!st->low_wet || (waited_s >= CONFIG_PUMP_OTA_LOW_WAIT_S));
}
