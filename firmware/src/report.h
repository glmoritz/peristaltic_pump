/*
 * JSON reports shared by the MQTT telemetry and the `Status` command, and a
 * small JSON writer for them. Integers only: a scaled integer is printed
 * with its decimal point (jw_dec), nothing goes through float.
 */

#ifndef PUMP_REPORT_H_
#define PUMP_REPORT_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "app.h"

struct jw {
	char *buf;      /* output */
	size_t size;    /* capacity, including the NUL */
	size_t len;     /* used */
	bool first;     /* no member written yet in the current object */
	bool overflow;  /* something did not fit: the result is unusable */
};

void jw_init(struct jw *w, char *buf, size_t size);
void jw_raw(struct jw *w, const char *s);            /* verbatim */
void jw_escape(struct jw *w, const char *s);         /* string body, escaped */
void jw_key(struct jw *w, const char *key);          /* [,]"key": */
void jw_str(struct jw *w, const char *key, const char *val);
void jw_int(struct jw *w, const char *key, int64_t val);
/* val / 10^decimals, e.g. jw_dec(w, "total", 1234, 3) -> "total":1.234 */
void jw_dec(struct jw *w, const char *key, int64_t val, uint32_t decimals);
void jw_bool(struct jw *w, const char *key, bool val);
void jw_obj_open(struct jw *w, const char *key);     /* key NULL: bare { */
void jw_obj_close(struct jw *w);

/* tele/<topic>/SENSOR: the pump. Returns the length, or -ENOSPC. */
const char *report_ac_name(enum ctl_ac ac);
int report_sensor(char *buf, size_t size, const struct app_status *st);
/* tele/<topic>/STATE: device and network diagnostics. */
int report_state(char *buf, size_t size);
/* stat/<topic>/PARAMS: every tunable, in its text form. */
int report_params(char *buf, size_t size);

/* stat/<topic>/OTA: the state of Home Assistant's update entity. */
int report_ota(char *buf, size_t size);

#endif /* PUMP_REPORT_H_ */
