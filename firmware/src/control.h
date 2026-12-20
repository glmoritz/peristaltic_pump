/*
 * Level controller for the condensate pump (design.md §6).
 *
 * A pure function of its inputs: no I/O, no time source, no threads. The
 * control thread (ctl_task.c) calls ctl_step() once per cycle; the ztest in
 * tests/control drives it against a simulated reservoir.
 *
 * How it works (q̂, the FILL/DRAIN saw-tooth, the inflow measurements, the
 * escalation) is explained at the top of control.c and in firmware/README.md.
 *
 * Numbers (workspace/docs/firmware-guidelines.md): no float. The suffix of
 * every name is its unit, the type says its representation:
 *
 *   fix16_t ..._mlh   flow in mL/h, Q16.16 (libfixmath): q̂ and its math
 *   int32_t ..._mlh   flow in mL/h, integer: tunables and the pump command
 *   fix16_t k_...     dimensionless gain, Q16.16
 *   int64_t ..._ul    volume in microlitres (accumulators)
 *   int32_t ..._ml    volume in millilitres (tunables)
 *   int64_t ..._ms    time in milliseconds;  int32_t ..._s  seconds
 */

#ifndef PUMP_CONTROL_H_
#define PUMP_CONTROL_H_

#include <stdbool.h>
#include <stdint.h>

#include <fix16.h>

enum ctl_state {
	CTL_IDLE = 0,     /* L dry long enough: no water, motor stopped */
	CTL_FILL,         /* q = k_lo * q̂, the level rises towards H */
	CTL_DRAIN,        /* q = k_hi * q̂, the level falls towards L */
	CTL_EMERGENCY,    /* full speed until L is dry */
	CTL_SENSOR_FAULT, /* L dry + H wet: latched until L is seen wet again */
	CTL_DRY,          /* AC off for a while, daytime: pump the reservoir empty */
	CTL_STATE_COUNT,
};

/* Event bits, accumulated in ctl.events until the caller clears them. */
#define CTL_EV_STATE        (1u << 0) /* state changed */
#define CTL_EV_MEASURED     (1u << 1) /* new inflow measurement, q̂ updated */
#define CTL_EV_BOOST        (1u << 2) /* H stuck in DRAIN: q̂ raised */
#define CTL_EV_EMERGENCY    (1u << 3) /* entered EMERGENCY */
#define CTL_EV_PROBLEM_ON   (1u << 4) /* problem flag raised */
#define CTL_EV_PROBLEM_OFF  (1u << 5) /* problem flag cleared */
#define CTL_EV_QHAT_CHANGED (1u << 6) /* q̂ changed (persist it) */

/* Tunables (params.c). One aligned 32-bit word each, so another thread can
 * change one while the controller runs: it reads the old or the new value. */
struct ctl_params {
	int32_t v_lh_ml;          /* reservoir volume between the L and H trip lines */
	fix16_t k_lo;             /* FILL flow = k_lo * q̂ (< 1) */
	fix16_t k_hi;             /* DRAIN flow = k_hi * q̂ once H is dry (> 1) */
	fix16_t k_hwet;           /* DRAIN flow = k_hwet * q̂ while H is still wet */
	int32_t q_min_mlh;        /* floor of q̂ */
	int32_t q_hat_max_mlh;    /* ceiling of q̂ (design max inflow + pump slip) */
	int32_t q_emerg_mlh;      /* EMERGENCY flow */
	int32_t q_safe_mlh;       /* SENSOR_FAULT flow while H is wet */
	fix16_t ema_alpha;        /* weight of a new measurement in q̂, (0, 1] */
	fix16_t boost_factor;     /* q̂ multiplier when H stays wet in DRAIN */
	fix16_t idle_factor;      /* q̂ multiplier when FILL runs dry into IDLE */
	int32_t night_cap_mlh;    /* night cap on FILL and H-dry DRAIN, 0 = none */
	int32_t max_boosts;       /* boosts in one DRAIN before EMERGENCY */
	int32_t t_drain_s;        /* H wet this long in DRAIN -> boost */
	int32_t t_fail_s;         /* H wet this long in EMERGENCY -> problem */
	int32_t v_below_l_ml;     /* pumped with L dry in FILL -> IDLE (60 mL below L) */
	int32_t t_idle_s;         /* L dry this long in FILL -> IDLE */
	int32_t v_dry_ml;         /* DRY pumps this much (air included), 0 = no dry-out */
	int32_t q_dry_mlh;        /* DRY flow */
	int32_t t_dry_delay_s;    /* IDLE this long (outside the night window) -> DRY */
	int32_t t_sensor_fault_s; /* L dry + H wet this long -> SENSOR_FAULT */
};

/* What the controller needs from the world, once per cycle. */
struct ctl_in {
	int64_t now_ms;      /* cycle time: advances by exactly one period per cycle */
	bool low_is_wet;     /* debounced L sensor */
	bool high_is_wet;    /* debounced H sensor */
	int64_t pumped_ul;   /* volume moved by the motor since boot (monotonic) */
	bool night_active;   /* the night window: night cap, and no dry-out */
};

/* What the controller asks for. */
struct ctl_out {
	int32_t flow_cmd_mlh; /* pump flow to run at */
	bool fast_ramp;       /* reach it with the fast (emergency) ramp */
};

/* Start point of an inflow measurement. */
struct ctl_ref {
	bool valid;
	int64_t t_ms;        /* when the crossing started */
	int64_t pumped_ul;   /* pumped volume at that moment */
};

struct ctl {
	const struct ctl_params *p;
	enum ctl_state state;
	fix16_t q_hat_mlh;          /* estimated condensate inflow, q̂ */
	fix16_t last_meas_mlh;      /* last raw inflow measurement (diagnostic) */
	uint32_t n_measurements;    /* measurements since boot */
	bool problem;               /* pump cannot clear H: HA "Problem" */
	bool sensor_fault;          /* L dry + H wet (latched) */
	uint32_t events;            /* CTL_EV_* since the caller last cleared them */

	/* Internal. */
	bool started;               /* first ctl_step() done */
	bool low_was_wet;           /* sensors at the previous step, for edges */
	bool high_was_wet;
	int64_t t_state_ms;         /* entered the current state */
	int64_t t_boost_ms;         /* last boost (or DRAIN entry) */
	int32_t n_boosts;           /* boosts in the current DRAIN */
	int64_t fast_until_ms;      /* keep the fast ramp until then (after EMERGENCY) */
	int64_t t_high_wet_ms;      /* H became wet (valid while H is wet) */
	int64_t t_low_dry_ms;       /* L became dry (valid while L is dry) */
	int64_t pumped_low_dry_ul;  /* pumped volume when L became dry */
	int64_t t_implausible_ms;   /* L dry + H wet since; -1 = sensors agree */
	bool dried;                 /* dry-out done since L was last wet */
	int64_t pumped_dry_ul;      /* pumped volume when DRY started */
	int64_t pumped_now_ul;      /* pumped volume at the current step (for enter()) */
	struct ctl_ref rise;        /* set on the L wet edge in FILL */
	struct ctl_ref fall;        /* set on the H dry edge in DRAIN/EMERGENCY */
};

/* Defaults of the tunables, from Kconfig (menuconfig: "Defaults of the
 * runtime tunables"). */
void ctl_params_default(struct ctl_params *p);

void ctl_init(struct ctl *c, const struct ctl_params *p, int32_t q_hat_mlh);

/* One control step; call it every cycle. */
void ctl_step(struct ctl *c, const struct ctl_in *in, struct ctl_out *out);

/* Forget running measurements (e.g. a manual run moved water). */
void ctl_invalidate(struct ctl *c);

/* q̂ rounded to whole mL/h (status, persistence). */
int32_t ctl_q_hat_mlh(const struct ctl *c);

const char *ctl_state_name(enum ctl_state s);

#endif /* PUMP_CONTROL_H_ */
