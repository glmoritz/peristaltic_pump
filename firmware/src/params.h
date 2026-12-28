/*
 * Runtime tunables and persistent state, in settings (NVS).
 *
 *   pump/p/<name>   tunables, editable from the shell, MQTT and HA
 *   pump/s/<name>   state: q̂, total pumped volume, hose microsteps
 *
 * Defaults come from Kconfig (menuconfig: "Defaults of the runtime
 * tunables"). Every tunable is one aligned 32-bit word, written by the shell
 * or MQTT threads and read by the control thread: a reader sees the old or
 * the new value, never a torn one.
 *
 * Representation (no float anywhere):
 *   PARAM_INT    int32_t in its unit; `decimals` > 0 means the text form is
 *                scaled: v_rev is stored in uL and shown as "1.700" mL
 *   PARAM_FIX16  fix16_t gain, shown with 3 decimals
 *   PARAM_BOOL   int32_t 0/1, a switch in HA
 */

#ifndef PUMP_PARAMS_H_
#define PUMP_PARAMS_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "control.h"

struct app_params {
	struct ctl_params ctl;    /* the controller's own tunables */
	int32_t v_rev_ul;         /* pumped volume per rotor revolution (calibrate), uL */
	int32_t ramp_mlh_s;       /* normal speed ramp, mL/h per second */
	int32_t ramp_fast_mlh_s;  /* emergency speed ramp, mL/h per second */
	int32_t hose_life_revs;   /* hose replacement interval, rev; 0 = unknown */
	int32_t night_sched;      /* bool: apply the night cap between the hours below */
	int32_t quiet;            /* bool: apply the night cap now, whatever the time */
	int32_t night_start_ch;   /* night start, local time, hundredths of an hour */
	int32_t night_end_ch;     /* night end, local time, hundredths of an hour */
	int32_t tz_ch;            /* UTC offset, hundredths of an hour (-300 = UTC-3) */
	int32_t float_fitted;     /* bool: the overflow float is installed */
	int32_t tele_period_s;    /* MQTT telemetry heartbeat */
};

/* State saved across reboots. */
struct app_state {
	int32_t q_hat_mlh;        /* inflow estimate */
	int64_t total_ul;         /* water pumped, lifetime */
	int64_t hose_usteps;      /* motor microsteps on the current hose */
};

extern struct app_params g_par;
extern struct app_state g_state; /* as loaded at boot */

enum param_kind {
	PARAM_INT,
	PARAM_FIX16,
	PARAM_BOOL,
};

struct param_desc {
	const char *name;   /* command, settings key and HA object id */
	const char *label;  /* human name (HA) */
	const char *unit;   /* of the text form */
	int32_t *ptr;       /* the 32-bit word (fix16_t is an int32_t) */
	enum param_kind kind;
	uint8_t decimals;   /* PARAM_INT: text = value / 10^decimals */
	int32_t min;        /* range, in the stored representation */
	int32_t max;
	int32_t step;       /* HA step, stored representation */
};

/* Load the defaults, then whatever is stored. */
int params_init(void);

/* Parse, range-check, apply and store one tunable (name case-insensitive;
 * bools take 0/1/on/off/true/false/toggle). 0, -ENOENT, -EINVAL, or a
 * storage error (then the value is applied but not stored). */
int params_set(const char *name, const char *value);

size_t params_count(void);
const struct param_desc *params_get(size_t i);
const struct param_desc *params_find(const char *name);

/* Text form of a stored-representation value ("0.800", "1.700", "60"). */
void params_format(const struct param_desc *d, int32_t v, char *buf, size_t len);

/* Bumped by every successful params_set(), so observers can republish. */
uint32_t params_generation(void);

/* Store q̂ and the counters. Blocks on flash: never from the control thread
 * (persist.c runs it on the storage work queue). */
int params_save_state(const struct app_state *s);

#endif /* PUMP_PARAMS_H_ */
