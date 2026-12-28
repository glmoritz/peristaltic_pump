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
	CTL_BLIND,        /* AC cools but both sensors stay dry: pump gently anyway */
	CTL_STATE_COUNT,
};

/* What is wrong with the sensors (ctl.fault). sensor_fault = any but NONE. */
enum ctl_fault {
	CTL_FAULT_NONE = 0,
	CTL_FAULT_MISMATCH,     /* L dry + H wet: one of them lies, not known which */
	CTL_FAULT_L_STUCK_DRY,  /* H dried while L never got wet: H is trusted */
	CTL_FAULT_L_STUCK_WET,  /* L wet after more than a full reservoir was pumped */
	CTL_FAULT_H_STUCK_DRY,  /* H stayed dry in four H checks: L is trusted */
	CTL_FAULT_H_STUCK_WET,  /* H wet after pumping it empty, L dry: H is ignored */
	CTL_FAULT_FLOAT,        /* float says full after pumping it empty: ignored */
	CTL_FAULT_COUNT,
};

/* The AC as told by Home Assistant. Only a hint: it expires, and it never
 * stops the pump while a sensor sees water. */
enum ctl_ac {
	CTL_AC_UNKNOWN = 0,
	CTL_AC_OFF,             /* makes no condensate: off, heating, fan */
	CTL_AC_COOLING,         /* may make condensate */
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
	int32_t q_in_max_mlh;     /* guard: largest inflow assumed possible, 0 = guard off */
	fix16_t k_guard;          /* guard: real / believed displacement, worst case (< 1) */
	int32_t v_above_h_ml;     /* reservoir volume between H and the lid */
	int32_t v_fill_max_ml;    /* guard: highest possible level above L that ends FILL */
	int32_t t_h_check_s;      /* H not seen wet this long -> check it, 0 = never */
	int32_t q_blind_mlh;      /* BLIND flow, 0 = only warn */
	int32_t t_ac_dry_s;       /* AC cooling with L dry this long -> warning, BLIND */
	int32_t t_dry_ac_off_s;   /* replaces t_dry_delay_s when the AC is known to be off */
};

/* What the controller needs from the world, once per cycle. */
struct ctl_in {
	int64_t now_ms;      /* cycle time: advances by exactly one period per cycle */
	bool low_is_wet;     /* debounced L sensor */
	bool high_is_wet;    /* debounced H sensor */
	int64_t pumped_ul;   /* volume moved by the motor since boot (monotonic) */
	bool night_active;   /* the night window: night cap, and no dry-out */
	bool float_is_wet;   /* overflow float lifted, debounced; false when not fitted */
	enum ctl_ac ac;      /* the AC, UNKNOWN when nobody told us lately */
};

/* What the controller asks for. */
struct ctl_out {
	int32_t flow_cmd_mlh; /* pump flow to run at */
	bool fast_ramp;       /* reach it with the fast (emergency) ramp */
	bool must_pump;       /* safety: overrides manual runs and calibration */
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
	bool sensor_fault;          /* fault != CTL_FAULT_NONE (latched) */
	enum ctl_fault fault;       /* which one */
	bool overflow;              /* the float says the water is near the lid */
	bool ac_dry;                /* warning: the AC cools, but no water is seen */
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
	int64_t t_low_wet_ms;       /* L last became wet */
	int32_t n_l_chatter;        /* short L cycles, minus long ones: L is unreliable */
	int64_t t_low_dry_ms;       /* L became dry (valid while L is dry) */
	int64_t pumped_low_dry_ul;  /* pumped volume when L became dry */
	int64_t t_implausible_ms;   /* L dry + H wet since; -1 = sensors agree */
	bool dried;                 /* dry-out done since L was last wet */
	int64_t pumped_dry_ul;      /* pumped volume when DRY started */
	int64_t pumped_now_ul;      /* pumped volume at the current step (for enter()) */
	int64_t last_ms;            /* previous step */
	int64_t last_pumped_ul;     /* pumped volume at the previous step */
	int64_t v_max_ul;           /* guard: highest possible level above L (L wet) */
	int64_t guard_rem;          /* remainder of its inflow division */
	bool guard_full;            /* the water may be near the lid: v_max at its limit */
	int64_t v_empty_ul;         /* highest possible volume above empty, for the H-wet and float checks */
	int64_t pumped_h_dry_ul;    /* pumped volume when H became dry */
	int64_t t_high_seen_ms;     /* H last seen wet, or last checked */
	bool h_checked;             /* H was checked or seen since boot */
	bool h_checking;            /* H check running: FILL with the pump stopped */
	int64_t t_h_check_ms;       /* it started */
	int32_t n_h_missed;         /* H checks failed in a row */
	int32_t n_l_cycles;         /* whole-cycle measurements in a row that agree */
	fix16_t q_cycle_mlh;        /* the last of them */
	int64_t t_ac_cooling_ms;    /* AC cooling and L dry since; -1 = not */
	bool float_ignored;         /* the float is stuck wet */
	bool float_saw_high;        /* H was wet while the float was */
	int64_t pumped_float_ul;    /* pumped volume when the float last read wet */
	struct ctl_ref cycle;       /* L wet edge: a whole cycle needs no H and no V_LH */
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

/* H was repaired, or is in doubt: forget "H stuck dry" and check H again soon. */
void ctl_sensor_check(struct ctl *c);

/* q̂ rounded to whole mL/h (status, persistence). */
int32_t ctl_q_hat_mlh(const struct ctl *c);

const char *ctl_state_name(enum ctl_state s);
const char *ctl_fault_name(enum ctl_fault f);

#endif /* PUMP_CONTROL_H_ */
