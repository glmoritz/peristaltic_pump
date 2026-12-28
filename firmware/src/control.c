/*
 * Level controller: how the pump decides its speed.
 * (design.md §6.2-6.3; the same text, with a worked example, is in
 * firmware/README.md "How the controller works".)
 *
 * ==== The problem ===========================================================
 *
 * We want the pump to run continuously and quietly at the same flow as the
 * condensate coming in. But that inflow (q_in) is unknown and changes with
 * the AC load (roughly 0.2 to 2 L/h), and the reservoir only has two on/off
 * sensors, L (low) and H (high). There is no level reading in between.
 *
 * ==== The idea: q̂, and a slow saw-tooth ====================================
 *
 * q̂ (c->q_hat_mlh) is our estimate of q_in, in mL/h. It is the controller's
 * only real memory and is saved to flash. The pump flow is ALWAYS a multiple
 * of q̂:
 *
 *   FILL  : pump at k_lo * q̂  (0.80)  -> slightly too slow, the level rises
 *   DRAIN : pump at k_hi * q̂  (1.25)  -> slightly too fast, the level falls
 *
 * If q̂ is right, the level drifts slowly up from L to H, then slowly down
 * from H to L, forever. The motor only switches between two close speeds,
 * so it never starts or stops (the noise of the old pump).
 *
 *            FILL k_lo*q̂            DRAIN k_hi*q̂             FILL
 *   H . . . . . . . . . . . /\ . . . . . . . . . . . . . . . . . . .
 *                         /    \      slope of the level:
 *                       /         \       q_in - q_pump
 *                     /              \     (+ in FILL, - in DRAIN)
 *   L . . . . . . . / . . . . . . . . . \ . . . . . . . . . . . . . .
 *                 ^ L wet      ^ H wet ^ H dry    ^ L dry
 *                 |<-- rise -->|       |<-- fall ->|
 *
 * ==== Every crossing measures the inflow (measure()) ========================
 *
 * The water in the reservoir changes by what comes in minus what we pump:
 *
 *   dV/dt = q_in - q_pump
 *
 * Between the two sensors there is a known volume V_LH (65 mL, from the
 * CAD). Integrating over one crossing of duration t, with q_in taken as
 * constant during it:
 *
 *   rise (L wet -> H wet):  +V_LH = q_in * t - V_pumped
 *                           q_in  = (V_pumped + V_LH) / t
 *
 *   fall (H dry -> L dry):  -V_LH = q_in * t - V_pumped
 *                           q_in  = (V_pumped - V_LH) / t
 *
 * Details that make this exact enough:
 *  - V_pumped is the volume the motor really moved (microsteps -> µL, in
 *    pump.c), not "speed * t", so speed ramps and night caps during the
 *    crossing do not matter.
 *  - A rise is timed between two WET edges and a fall between two DRY
 *    edges. The sensor hysteresis and the debounce delay then shift both
 *    ends of the interval the same way and cancel out.
 *  - Crossings shorter than CONFIG_PUMP_MIN_MEAS_S are chatter, not data.
 *
 * ==== Measurements are averaged into q̂ (update_ema()) =====================
 *
 *   q̂ := q̂ + alpha * (q_meas - q̂)          alpha = ema_alpha = 0.3
 *
 * Each measurement removes 30 % of the error, so q̂ is within ~12 % of a new
 * inflow after 6 crossings, and one odd crossing only moves it by 30 % of
 * its error. q̂ stays within [q_min_mlh, q_hat_max_mlh] (set_qhat()).
 *
 * ==== When a crossing fails, we still learn something =======================
 *
 * If the inflow changed a lot, the level turns around before reaching the
 * other sensor. That gives no measurement, but it gives an inequality, and
 * q̂ is corrected at once (scale_qhat()):
 *
 *   FILL, L dries again after it had been wet:
 *       we pumped k_lo*q̂ and the level still fell, so q_in < k_lo*q̂
 *       -> q̂ := k_lo * q̂, keep filling at the new, lower speed.
 *   DRAIN, H gets wet again after it had dried:
 *       we pumped k_hi*q̂ and the level still rose, so q_in > k_hi*q̂
 *       -> q̂ := k_hi * q̂, keep draining at the new, higher speed.
 *
 * ==== When there is too much water: escalation ==============================
 *
 * Above H there are only ~81 mL before the overflow (about 3 min at
 * 1.5 L/h), so a wet H is handled quickly:
 *   1. While H is wet, DRAIN pumps k_hwet * q̂ (2x) instead of k_hi * q̂.
 *   2. H still wet after t_drain_s (60 s): q̂ *= boost_factor (1.5), at most
 *      max_boosts (0) times.
 *   3. Still wet t_drain_s after that: EMERGENCY, full speed (q_emerg_mlh)
 *      until L is dry. The fall measured there is blended into q̂ as usual.
 *   4. Still wet t_fail_s (45 s) at full speed: the pump cannot move water
 *      (hose, motor, clog): the problem flag goes to Home Assistant.
 *
 * ==== When there is no water: IDLE ===========================================
 *
 * In FILL with L dry, the motor is stopped (IDLE) after v_below_l_ml (35 of
 * the 60 mL below L) has been pumped, or after t_idle_s, whichever first.
 * That is "the AC is off": we stop before the pickup draws air, which
 * gurgles. q̂ is multiplied by idle_factor (0.7), and the pump restarts in
 * FILL at k_lo * q̂ when L is wet again.
 *
 * ==== ...and then dry it out: DRY ============================================
 *
 * Water left standing in the dark grows algae. So once IDLE has lasted
 * t_dry_delay_s (1 h) outside the night window, DRY pumps v_dry_ml (60 mL,
 * more than is left: the end is air) at q_dry_mlh. The conical floor sends
 * everything to the sump under the pickup, and the box dries out until the
 * AC runs again. The gurgle of the last millilitres happens in daytime only:
 * DRY waits for the night window to end and gives up if it starts. Once is
 * enough per dry spell (dried, cleared when L is wet again). If L gets wet
 * during DRY, the AC is back: FILL as usual. q̂ is not touched.
 *
 * ==== Any one sensor may be stuck: the guard ================================
 *
 * Waiting for H is only safe while H works. So while L is wet the controller
 * also tracks the highest level the water could possibly have (v_max_ul, above
 * L), whatever H says:
 *
 *   v_max += (q_in_max - k_guard * q_pump) * dt        v_max = 0 while L is dry
 *
 * with the largest inflow (2 L/h) and a pump that moves only k_guard (0.8) of
 * what we believe.
 *   - FILL ends when v_max reaches v_fill_max_ml (15), even with H dry.
 *   - In DRAIN the flow rises smoothly with v_max, from k_hi * q̂ up to a flow
 *     that beats q_in_max, reached GUARD_RESERVE below the lid. So v_max, and
 *     with it the water, cannot reach the lid if L and the pump work.
 *   - v_max assumes a steady inflow; water may come in gulps. So DRAIN also
 *     speeds up when it lasts longer than 2 min (impatient()).
 *   - L still wet after 15 min of DRAIN: EMERGENCY, until v_max says that even a
 *     full reservoir is empty. L still wet then: L is stuck wet.
 *
 * H is therefore seldom reached, and q̂ is mostly measured on whole cycles, L
 * wet edge to L wet edge: the volume is the same at both ends, so
 * q_in = V_pumped / t. No H and no V_LH in it.
 *
 * H check: once per t_h_check_s (24 h) by day, with a settled q̂, one FILL runs
 * with the pump stopped until H should be well under water. It obeys the guard
 * too, so it needs a good inflow to finish (q̂ above ~1.5 L/h). H dry four times
 * in a row: H is stuck dry (warning; the guard already covers it). Fewer tries
 * gave false alarms when the water came in gulps.
 *
 * L dry + H wet (SENSOR_FAULT): pump at q_safe, and at full speed if H stays
 * wet. H dries: L is stuck dry, and the pump runs on H alone. H still wet after
 * a full reservoir was pumped: H is stuck wet and is ignored, the pump runs on
 * L alone. Not if L flickers, though: then its "dry" proves nothing.
 *
 * Both stuck dry looks exactly like "AC off". Only the AC hint (BLIND) or the
 * optional float see that. The float forces EMERGENCY, whatever L and H say.
 *
 * ==== Numbers ===============================================================
 *
 * No float (the C3 has no FPU). q̂ and the gains are fix16_t (Q16.16,
 * libfixmath, saturating operations); flows sent to the pump are whole mL/h.
 * q̂ keeps a fraction of a mL/h on purpose: in whole mL/h,
 * alpha * (q_meas - q̂) rounds to 0 once the error is below ~2 mL/h, and
 * the average stops short of the measurement. measure() goes from µL and ms
 * straight to Q16.16 with a 64-bit intermediate, which cannot overflow below
 * ~39 000 L pumped in one crossing.
 *
 * This file is a pure function of struct ctl_in: no I/O, no clock, no
 * threads. ctl_task.c calls ctl_step() every 100 ms cycle, and
 * tests/control runs it against a simulated reservoir.
 */

#include "control.h"

#include <stddef.h>

/* Zephyr's headers are not -Wconversion clean (the test builds this file
 * with it); the code below is. */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wconversion"
#pragma GCC diagnostic ignored "-Wsign-conversion"
#include <zephyr/sys/clock.h>
#include <zephyr/sys/util.h>
#pragma GCC diagnostic pop

#include "fxutil.h"

/* Crossings shorter than this are sensor chatter, not a fill or a drain. */
#define MIN_MEAS_MS ((int64_t)CONFIG_PUMP_MIN_MEAS_S * MSEC_PER_SEC)

/* Fast ramp kept this long after EMERGENCY, so the speed drops at once. */
#define FAST_RAMP_HOLD_MS ((int64_t)CONFIG_PUMP_FAST_RAMP_HOLD_S * MSEC_PER_SEC)

/* Unit fact, not configuration (SEC_PER_HOUR, MSEC_PER_SEC: zephyr/sys/clock.h). */
#define UL_PER_ML 1000

/* Guard: its flow limit is reached this far below the lid. */
#define GUARD_RESERVE_UL ((int64_t)CONFIG_PUMP_GUARD_RESERVE_ML * UL_PER_ML)
/* DRAIN this long with H dry -> EMERGENCY, to find out if L is stuck. */
#define DRAIN_MAX_MS ((int64_t)CONFIG_PUMP_DRAIN_MAX_S * MSEC_PER_SEC)
/* DRAIN speeds up after the first, by its own flow every second. */
#define DRAIN_GRACE_MS ((int64_t)CONFIG_PUMP_DRAIN_GRACE_S * MSEC_PER_SEC)
#define DRAIN_SPEEDUP_MS ((int64_t)CONFIG_PUMP_DRAIN_SPEEDUP_S * MSEC_PER_SEC)
/* L cycles shorter than this, this many times: L flickers. */
#define L_CHATTER_MS ((int64_t)CONFIG_PUMP_L_CHATTER_S * MSEC_PER_SEC)
#define L_CHATTER_N CONFIG_PUMP_L_CHATTER_N
/* A reservoir is "surely empty" when the bound is this far below empty. */
#define EMPTY_MARGIN_UL ((int64_t)CONFIG_PUMP_EMPTY_MARGIN_ML * UL_PER_ML)
/* H checks failed in a row -> H stuck dry. */
#define H_CHECK_TRIES CONFIG_PUMP_H_CHECK_TRIES
/* Measurements in a row that must agree with q̂ before an H check. */
#define H_CHECK_CYCLES CONFIG_PUMP_H_CHECK_CYCLES

void ctl_params_default(struct ctl_params *p)
{
	*p = (struct ctl_params){
		.v_lh_ml = CONFIG_PUMP_DEF_V_LH_ML,
		.k_lo = fix16_from_permille(CONFIG_PUMP_DEF_K_LO_PERMILLE),
		.k_hi = fix16_from_permille(CONFIG_PUMP_DEF_K_HI_PERMILLE),
		.k_hwet = fix16_from_permille(CONFIG_PUMP_DEF_K_HWET_PERMILLE),
		.q_min_mlh = CONFIG_PUMP_DEF_Q_MIN_MLH,
		.q_hat_max_mlh = CONFIG_PUMP_DEF_Q_HAT_MAX_MLH,
		.q_emerg_mlh = CONFIG_PUMP_DEF_Q_EMERG_MLH,
		.q_safe_mlh = CONFIG_PUMP_DEF_Q_SAFE_MLH,
		.ema_alpha = fix16_from_permille(CONFIG_PUMP_DEF_EMA_ALPHA_PERMILLE),
		.boost_factor = fix16_from_permille(CONFIG_PUMP_DEF_BOOST_PERMILLE),
		.idle_factor = fix16_from_permille(CONFIG_PUMP_DEF_IDLE_PERMILLE),
		.night_cap_mlh = CONFIG_PUMP_DEF_NIGHT_CAP_MLH,
		.max_boosts = CONFIG_PUMP_DEF_MAX_BOOSTS,
		.t_drain_s = CONFIG_PUMP_DEF_T_DRAIN_S,
		.t_fail_s = CONFIG_PUMP_DEF_T_FAIL_S,
		.v_below_l_ml = CONFIG_PUMP_DEF_V_BELOW_L_ML,
		.t_idle_s = CONFIG_PUMP_DEF_T_IDLE_S,
		.v_dry_ml = CONFIG_PUMP_DEF_V_DRY_ML,
		.q_dry_mlh = CONFIG_PUMP_DEF_Q_DRY_MLH,
		.t_dry_delay_s = CONFIG_PUMP_DEF_T_DRY_DELAY_S,
		.t_sensor_fault_s = CONFIG_PUMP_DEF_T_SENSOR_FAULT_S,
		.q_in_max_mlh = CONFIG_PUMP_DEF_Q_IN_MAX_MLH,
		.k_guard = fix16_from_permille(CONFIG_PUMP_DEF_K_GUARD_PERMILLE),
		.v_above_h_ml = CONFIG_PUMP_DEF_V_ABOVE_H_ML,
		.v_fill_max_ml = CONFIG_PUMP_DEF_V_FILL_MAX_ML,
		.t_h_check_s = CONFIG_PUMP_DEF_T_H_CHECK_S,
		.q_blind_mlh = CONFIG_PUMP_DEF_Q_BLIND_MLH,
		.t_ac_dry_s = CONFIG_PUMP_DEF_T_AC_DRY_S,
		.t_dry_ac_off_s = CONFIG_PUMP_DEF_T_DRY_AC_OFF_S,
	};
}

const char *ctl_state_name(enum ctl_state s)
{
	static const char *const names[CTL_STATE_COUNT] = {
		[CTL_IDLE] = "idle",
		[CTL_FILL] = "fill",
		[CTL_DRAIN] = "drain",
		[CTL_EMERGENCY] = "emergency",
		[CTL_SENSOR_FAULT] = "sensor_fault",
		[CTL_DRY] = "dry",
		[CTL_BLIND] = "blind",
	};

	return ((uint32_t)s < (uint32_t)CTL_STATE_COUNT) ? names[s] : "?";
}

const char *ctl_fault_name(enum ctl_fault f)
{
	static const char *const names[CTL_FAULT_COUNT] = {
		[CTL_FAULT_NONE] = "none",
		[CTL_FAULT_MISMATCH] = "mismatch",
		[CTL_FAULT_L_STUCK_DRY] = "low_stuck_dry",
		[CTL_FAULT_L_STUCK_WET] = "low_stuck_wet",
		[CTL_FAULT_H_STUCK_DRY] = "high_stuck_dry",
		[CTL_FAULT_H_STUCK_WET] = "high_stuck_wet",
		[CTL_FAULT_FLOAT] = "float_stuck_wet",
	};

	return ((uint32_t)f < (uint32_t)CTL_FAULT_COUNT) ? names[f] : "?";
}

int32_t ctl_q_hat_mlh(const struct ctl *c)
{
	return (int32_t)fix16_to_int(c->q_hat_mlh);
}

static int64_t seconds_ms(int32_t s)
{
	return (int64_t)s * MSEC_PER_SEC;
}

/* q̂ := q, kept within [q_min, q_hat_max]. */
static void set_qhat(struct ctl *c, fix16_t q_mlh)
{
	const fix16_t q = fix16_clamp(q_mlh, fix16_from_int(c->p->q_min_mlh),
				      fix16_from_int(c->p->q_hat_max_mlh));

	if (q != c->q_hat_mlh) {
		c->q_hat_mlh = q;
		c->events |= CTL_EV_QHAT_CHANGED;
	}
}

/* q̂ := q̂ * k. */
static void scale_qhat(struct ctl *c, fix16_t k)
{
	set_qhat(c, fix16_smul(c->q_hat_mlh, k));
}

/* Flow command k * q̂, as whole mL/h. */
static int32_t qhat_times(const struct ctl *c, fix16_t k)
{
	return (int32_t)fix16_to_int(fix16_smul(c->q_hat_mlh, k));
}

static int64_t v_above_l_ul(const struct ctl_params *p)
{
	return ((int64_t)p->v_lh_ml + p->v_above_h_ml) * UL_PER_ML;
}

static void enter(struct ctl *c, enum ctl_state s, int64_t now_ms)
{
	if (c->state != s) {
		c->state = s;
		c->events |= CTL_EV_STATE;
	}
	c->t_state_ms = now_ms;

	switch (s) {
	case CTL_FILL:
		c->rise.valid = false;
		break;
	case CTL_DRAIN:
		c->t_boost_ms = now_ms;
		c->n_boosts = 0;
		c->fall.valid = false;
		break;
	case CTL_EMERGENCY:
		c->fall.valid = false;
		/* It may end with a verdict on L: count from a full box. */
		c->v_max_ul = v_above_l_ul(c->p);
		c->events |= CTL_EV_EMERGENCY;
		break;
	case CTL_DRY:
		c->pumped_dry_ul = c->pumped_now_ul;
		break;
	default:
		/* IDLE, SENSOR_FAULT: nothing to reset */
		break;
	}
}

/*
 * Inflow from a crossing started at `ref`. rising: the water came in faster
 * than we pumped (+V_LH); falling: slower (-V_LH). Returns false when there
 * is no reference or the interval is too short to mean anything.
 *
 *   q_in [mL/h] = (V_pumped [uL] +- V_LH [uL]) * 3600 / dt [ms]
 *
 * computed straight into Q16.16 (x 65536) with a 64-bit intermediate, so the
 * measurement keeps its fraction of a mL/h.
 */
static bool measure(struct ctl *c, const struct ctl_ref *ref, const struct ctl_in *in,
		    bool rising, fix16_t *q_out_mlh)
{
	bool ok = false;

	if (ref->valid) {
		const int64_t dt_ms = in->now_ms - ref->t_ms;

		if (dt_ms >= MIN_MEAS_MS) {
			const int64_t v_lh_ul = (int64_t)c->p->v_lh_ml * UL_PER_ML;
			const int64_t v_pumped_ul = in->pumped_ul - ref->pumped_ul;
			const int64_t v_in_ul = rising ? (v_pumped_ul + v_lh_ul)
						       : (v_pumped_ul - v_lh_ul);
			const int64_t q_q16 = DIV_ROUND_CLOSEST(
				v_in_ul * SEC_PER_HOUR * (int64_t)fix16_one, dt_ms);
			const fix16_t q_mlh = (fix16_t)CLAMP(q_q16, (int64_t)fix16_minimum,
							     (int64_t)fix16_maximum);

			c->last_meas_mlh = q_mlh;
			c->n_measurements++;
			c->events |= CTL_EV_MEASURED;
			*q_out_mlh = q_mlh;
			ok = true;
		}
	}
	return ok;
}

/* Inflow over a whole cycle: same level at both ends, so q_in = V_pumped / t. */
static bool measure_cycle(struct ctl *c, const struct ctl_in *in, fix16_t *q_out_mlh)
{
	struct ctl_ref ref = c->cycle;

	ref.pumped_ul += (int64_t)c->p->v_lh_ml * UL_PER_ML; /* cancels measure()'s +V_LH */
	return measure(c, &ref, in, true, q_out_mlh);
}

/* Blend a measurement into q̂: q̂ += alpha * (q_meas - q̂). */
static void update_ema(struct ctl *c, fix16_t q_meas_mlh)
{
	const fix16_t error_mlh = fix16_ssub(q_meas_mlh, c->q_hat_mlh);

	set_qhat(c, fix16_sadd(c->q_hat_mlh, fix16_smul(c->p->ema_alpha, error_mlh)));
}

void ctl_init(struct ctl *c, const struct ctl_params *p, int32_t q_hat_mlh)
{
	*c = (struct ctl){
		.p = p,
		.state = CTL_IDLE,
		.t_implausible_ms = -1,
		.t_ac_cooling_ms = -1,
	};
	c->q_hat_mlh = fix16_from_int(CLAMP(q_hat_mlh, p->q_min_mlh, p->q_hat_max_mlh));
}

void ctl_invalidate(struct ctl *c)
{
	c->rise.valid = false;
	c->fall.valid = false;
	c->cycle.valid = false;
	c->n_l_cycles = 0;
	c->h_checking = false;
}

void ctl_sensor_check(struct ctl *c)
{
	if (c->fault == CTL_FAULT_H_STUCK_DRY) {
		c->fault = CTL_FAULT_NONE;
		c->sensor_fault = false;
		c->events |= CTL_EV_PROBLEM_OFF;
	}
	c->h_checked = false;
	c->n_h_missed = 0;
}

static void set_problem(struct ctl *c, bool on)
{
	if (on != c->problem) {
		c->problem = on;
		c->events |= on ? CTL_EV_PROBLEM_ON : CTL_EV_PROBLEM_OFF;
	}
}

/* Latch a sensor fault, or clear it (CTL_FAULT_NONE). */
static void set_fault(struct ctl *c, enum ctl_fault f)
{
	if (f != c->fault) {
		c->fault = f;
		c->sensor_fault = (f != CTL_FAULT_NONE);
		c->events |= c->sensor_fault ? CTL_EV_PROBLEM_ON : CTL_EV_PROBLEM_OFF;
	}
}

/* Back to the state the sensors ask for, after the float. */
static void resume(struct ctl *c, const struct ctl_in *in)
{
	if ((c->fault == CTL_FAULT_MISMATCH) || (c->fault == CTL_FAULT_L_STUCK_DRY) ||
	    (c->fault == CTL_FAULT_L_STUCK_WET)) {
		enter(c, CTL_SENSOR_FAULT, in->now_ms);
	} else {
		enter(c, in->low_is_wet ? CTL_DRAIN : CTL_FILL, in->now_ms);
	}
}

/* Guard: v_max at which its flow is reached. */
static int64_t guard_limit_ul(const struct ctl_params *p)
{
	return MAX(v_above_l_ul(p) - GUARD_RESERVE_UL, ((int64_t)p->v_fill_max_ml + 1) * UL_PER_ML);
}

/* Guard: believed flow that beats q_in_max, 5 % to spare. */
static int32_t guard_flow_mlh(const struct ctl_params *p)
{
	return (int32_t)(((int64_t)p->q_in_max_mlh * fix16_one * 105) /
			 ((int64_t)MAX(p->k_guard, 1) * 100));
}

/* Advance the worst-case bounds: largest inflow in, k_guard of the pumped volume out. */
static void guard_step(struct ctl *c, const struct ctl_in *in)
{
	const struct ctl_params *p = c->p;

	c->guard_rem += (int64_t)p->q_in_max_mlh * (in->now_ms - c->last_ms);
	const int64_t in_ul = c->guard_rem / SEC_PER_HOUR; /* mL/h * ms / 3600 = uL */
	const int64_t out_ul = ((in->pumped_ul - c->last_pumped_ul) * p->k_guard) / fix16_one;

	c->guard_rem %= SEC_PER_HOUR;
	c->last_ms = in->now_ms;
	c->last_pumped_ul = in->pumped_ul;

	const int64_t lid_ul = v_above_l_ul(p);

	c->v_max_ul = in->low_is_wet ? MIN(c->v_max_ul + in_ul - out_ul, lid_ul) : 0;
	if (c->state != CTL_EMERGENCY) {
		c->v_max_ul = MAX(c->v_max_ul, 0); /* L is wet: not below L */
	}
	c->v_empty_ul = MIN(c->v_empty_ul + in_ul - out_ul, lid_ul);

	c->guard_full = in->low_is_wet && (c->v_max_ul >= (guard_limit_ul(p) * 9) / 10);
}

/* DRAIN flow with the guard: from q at half the limit to guard_flow at the limit. */
static int32_t guarded(const struct ctl *c, int32_t q_mlh)
{
	const struct ctl_params *p = c->p;
	const int64_t span_ul = guard_limit_ul(p) / 2;
	const int64_t lo_ul = guard_limit_ul(p) - span_ul;
	const int64_t over_ul = CLAMP(c->v_max_ul - lo_ul, 0, span_ul);
	const int64_t more_mlh = MAX(guard_flow_mlh(p) - q_mlh, 0);

	return (p->q_in_max_mlh > 0) ? (q_mlh + (int32_t)((more_mlh * over_ul) / span_ul)) : q_mlh;
}

/*
 * DRAIN gets faster the longer it lasts: after DRAIN_GRACE, by one more q every
 * DRAIN_SPEEDUP. Whatever hides the real level (gulps, a wrong q̂), L gets dry.
 */
static int32_t impatient(const struct ctl *c, int32_t q_mlh, int64_t now_ms)
{
	const int64_t late_ms = MAX(now_ms - c->t_state_ms - DRAIN_GRACE_MS, 0);

	return (int32_t)MIN(q_mlh + (((int64_t)q_mlh * late_ms) / DRAIN_SPEEDUP_MS),
			    (int64_t)c->p->q_emerg_mlh);
}

/* Inflow that must come in, from the L wet edge, for H to be surely under water. */
static int64_t h_check_volume_ul(const struct ctl_params *p)
{
	return ((int64_t)p->v_lh_ml * UL_PER_ML * CONFIG_PUMP_H_CHECK_PERMILLE) / 1000;
}

/* Does H still work? Decide at the L wet edge whether this FILL checks it. */
static bool h_check_due(const struct ctl *c, const struct ctl_in *in)
{
	const struct ctl_params *p = c->p;

	return (p->t_h_check_s > 0) && !in->night_active && (c->fault == CTL_FAULT_NONE) &&
	       (c->n_l_cycles >= H_CHECK_CYCLES) &&
	       /* H must be reached before the guard's limit: needs a good inflow */
	       ((int64_t)fix16_to_int(c->q_cycle_mlh) * guard_limit_ul(p) >=
		h_check_volume_ul(p) * p->q_in_max_mlh) &&
	       (!c->h_checked || (c->n_h_missed > 0) ||
		(in->now_ms - c->t_high_seen_ms >= seconds_ms(p->t_h_check_s)));
}

static bool h_check_over(const struct ctl *c, int64_t now)
{
	const int64_t in_ul = ((int64_t)fix16_to_int(c->q_cycle_mlh) * (now - c->t_h_check_ms)) / SEC_PER_HOUR;

	return in_ul >= h_check_volume_ul(c->p);
}

/*
 * Night mode caps the speed for quiet, but DRAIN must still out-pump the
 * inflow, so there the cap never goes below NIGHT_DRAIN_MIN * q̂. A cap set
 * below the real inflow then shrinks the saw-tooth instead of causing
 * emergencies.
 */
static int32_t night_capped(const struct ctl *c, const struct ctl_in *in, int32_t q_mlh,
			    bool draining)
{
	int32_t cap_mlh = c->p->night_cap_mlh;
	int32_t q = q_mlh;

	if (in->night_active && (cap_mlh > 0)) {
		const int32_t drain_min_mlh = qhat_times(
			c, fix16_from_permille(CONFIG_PUMP_NIGHT_DRAIN_MIN_PERMILLE));

		if (draining && (cap_mlh < drain_min_mlh)) {
			cap_mlh = drain_min_mlh;
		}
		q = MIN(q, cap_mlh);
	}
	return q;
}

void ctl_step(struct ctl *c, const struct ctl_in *in_raw, struct ctl_out *out)
{
	const struct ctl_params *p = c->p;
	const int64_t now = in_raw->now_ms;
	struct ctl_in seen = *in_raw; /* what the logic below believes */
	const struct ctl_in *const in = &seen;
	fix16_t q_meas_mlh = 0;

	/* A sensor known to be stuck wet is ignored until it reads dry again. */
	if (c->fault == CTL_FAULT_H_STUCK_WET) {
		if (in_raw->high_is_wet) {
			seen.high_is_wet = false;
		} else {
			set_fault(c, CTL_FAULT_NONE);
		}
	}
	if (c->float_ignored) {
		if (in_raw->float_is_wet) {
			seen.float_is_wet = false;
		} else {
			c->float_ignored = false;
			if (c->fault == CTL_FAULT_FLOAT) {
				set_fault(c, CTL_FAULT_NONE);
			}
		}
	}

	if (!c->started) {
		/* The level is unknown: assume the worst. */
		c->last_ms = now;
		c->last_pumped_ul = in->pumped_ul;
		c->v_max_ul = guard_limit_ul(p);
		c->v_empty_ul = v_above_l_ul(p);
		c->pumped_h_dry_ul = in->pumped_ul;
		c->t_high_seen_ms = now;
		c->started = true;
		c->low_was_wet = in->low_is_wet;
		c->high_was_wet = in->high_is_wet;
		c->t_high_wet_ms = now;
		c->t_low_dry_ms = now;
		c->pumped_low_dry_ul = in->pumped_ul;
		enter(c, in->high_is_wet ? CTL_DRAIN : (in->low_is_wet ? CTL_FILL : CTL_IDLE), now);
	}

	/* ---- Sensor edges ---------------------------------------------------- */
	const bool low_got_wet = in->low_is_wet && !c->low_was_wet;
	const bool low_got_dry = !in->low_is_wet && c->low_was_wet;
	const bool high_got_wet = in->high_is_wet && !c->high_was_wet;
	const bool high_got_dry = !in->high_is_wet && c->high_was_wet;

	c->low_was_wet = in->low_is_wet;
	c->high_was_wet = in->high_is_wet;
	if (high_got_wet) {
		c->t_high_wet_ms = now;
	}
	if (low_got_wet) {
		const int32_t step = (now - c->t_low_wet_ms < L_CHATTER_MS) ? 1 : -1;

		c->n_l_chatter = CLAMP(c->n_l_chatter + step, 0, L_CHATTER_N);
		c->t_low_wet_ms = now;
		if ((c->fault == CTL_FAULT_H_STUCK_WET) && (c->n_l_chatter >= L_CHATTER_N)) {
			set_fault(c, CTL_FAULT_NONE); /* L flickers: believe H again */
		}
	}
	if (low_got_dry) {
		c->t_low_dry_ms = now;
		c->pumped_low_dry_ul = in->pumped_ul;
	}
	if (in->low_is_wet) {
		c->dried = false; /* water again: the next dry spell gets a dry-out */
	}
	c->pumped_now_ul = in->pumped_ul;
	guard_step(c, in);
	if (in->high_is_wet) {
		c->pumped_h_dry_ul = in->pumped_ul;
		c->t_high_seen_ms = now;
		c->h_checked = true;
		c->n_h_missed = 0;
		c->v_max_ul = in->low_is_wet ? MAX(c->v_max_ul, (int64_t)p->v_lh_ml * UL_PER_ML) : 0;
		if (c->fault == CTL_FAULT_H_STUCK_DRY) {
			set_fault(c, CTL_FAULT_NONE);
		}
	}
	if (high_got_wet || (in->float_is_wet && !c->overflow)) {
		c->v_empty_ul = v_above_l_ul(p); /* the check starts from a full box */
	}

	/* The AC cools, but no water is seen for long. */
	if ((in->ac != CTL_AC_COOLING) || in->low_is_wet || in->high_is_wet) {
		c->t_ac_cooling_ms = -1;
	} else if (c->t_ac_cooling_ms < 0) {
		c->t_ac_cooling_ms = now;
	} else {
		/* still dry */
	}
	c->ac_dry = (c->t_ac_cooling_ms >= 0) &&
		    (now - c->t_ac_cooling_ms >= seconds_ms(p->t_ac_dry_s));

	/*
	 * ---- Sensor plausibility ---------------------------------------------
	 * H wet with L dry cannot happen physically. The fault latches until L
	 * is seen wet again (a stuck-dry L would otherwise clear it every time
	 * H dries). L stuck wet latches until L is seen dry.
	 */
	if (!in->low_is_wet && in->high_is_wet) {
		if (c->t_implausible_ms < 0) {
			c->t_implausible_ms = now;
		}
		if ((c->state != CTL_SENSOR_FAULT) &&
		    ((now - c->t_implausible_ms >= seconds_ms(p->t_sensor_fault_s)) ||
		     /* pumped from H down to L, and H never dried */
		     (low_got_dry && ((c->state == CTL_DRAIN) || (c->state == CTL_EMERGENCY))))) {
			set_fault(c, CTL_FAULT_MISMATCH);
			enter(c, CTL_SENSOR_FAULT, now);
		}
	} else {
		c->t_implausible_ms = -1;
		if ((c->state == CTL_SENSOR_FAULT) &&
		    ((c->fault == CTL_FAULT_L_STUCK_WET) ? !in->low_is_wet : in->low_is_wet)) {
			set_fault(c, CTL_FAULT_NONE);
			ctl_invalidate(c);
			enter(c, in->high_is_wet ? CTL_DRAIN : CTL_FILL, now);
		}
	}

	/*
	 * L still wet although EMERGENCY pumped a full box out at full speed: L is
	 * stuck wet (or the pump is dead: then H gets wet and tells). Only then:
	 * a wrong verdict stops the pump, and at normal speed water that comes in
	 * gulps can fool the bound.
	 */
	if ((p->q_in_max_mlh > 0) && in->low_is_wet && !in->high_is_wet && !c->overflow &&
	    (c->state == CTL_EMERGENCY) && (c->v_max_ul <= -EMPTY_MARGIN_UL)) {
		set_fault(c, CTL_FAULT_L_STUCK_WET);
		ctl_invalidate(c);
		c->pumped_h_dry_ul = in->pumped_ul;
		enter(c, CTL_SENSOR_FAULT, now);
	}

	/*
	 * ---- Overflow float ----------------------------------------------------
	 * Independent of L and H: full speed at once. Still wet after a full
	 * reservoir was surely pumped: the float is stuck, or the pump is dead
	 * and L and H tell.
	 */
	c->float_saw_high = c->float_saw_high || in->high_is_wet;
	if (in->float_is_wet) {
		if (!c->overflow) {
			c->overflow = true;
			c->float_saw_high = in->high_is_wet;
			c->events |= CTL_EV_PROBLEM_ON;
			ctl_invalidate(c);
			enter(c, CTL_EMERGENCY, now);
		}
		c->pumped_float_ul = in->pumped_ul;
		if (c->v_empty_ul <= -((int64_t)p->v_below_l_ml * UL_PER_ML) - EMPTY_MARGIN_UL) {
			c->float_ignored = true;
			c->overflow = false;
			if (c->fault == CTL_FAULT_NONE) {
				set_fault(c, CTL_FAULT_FLOAT);
			}
			resume(c, in);
		}
	} else if (c->overflow &&
		   (in->pumped_ul - c->pumped_float_ul >= (int64_t)p->v_above_h_ml * UL_PER_ML)) {
		c->overflow = false;
		c->events |= CTL_EV_PROBLEM_OFF;
		if (!c->float_saw_high && (c->fault == CTL_FAULT_NONE)) {
			set_fault(c, CTL_FAULT_H_STUCK_DRY); /* the water passed H unseen */
		}
		resume(c, in);
	} else {
		/* no float, or lowering the water below H */
	}

	/* ---- State transitions ------------------------------------------------ */
	switch (c->state) {
	case CTL_IDLE:
		if (in->high_is_wet && in->low_is_wet) {
			enter(c, CTL_DRAIN, now);
		} else if (in->low_is_wet) {
			enter(c, CTL_FILL, now);
		} else if (!c->dried && (p->v_dry_ml > 0) && !in->night_active &&
			   (in->ac != CTL_AC_COOLING) &&
			   (now - c->t_state_ms >=
			    seconds_ms((in->ac == CTL_AC_OFF) ? MIN(p->t_dry_ac_off_s, p->t_dry_delay_s)
							      : p->t_dry_delay_s))) {
			/* The AC has been off a while, and it is daytime: dry out. */
			enter(c, CTL_DRY, now);
		} else if (c->ac_dry && (p->q_blind_mlh > 0)) {
			enter(c, CTL_BLIND, now);
		} else {
			/* still no water */
		}
		break;

	case CTL_BLIND:
		if (in->low_is_wet) {
			enter(c, in->high_is_wet ? CTL_DRAIN : CTL_FILL, now);
		} else if (!c->ac_dry || (p->q_blind_mlh == 0)) {
			enter(c, CTL_IDLE, now);
		} else {
			/* L dry while the AC cools: keep the box empty */
		}
		break;

	case CTL_DRY:
		if (in->low_is_wet) {
			/* The AC is back. */
			enter(c, in->high_is_wet ? CTL_DRAIN : CTL_FILL, now);
		} else if (in->night_active) {
			/* Never gurgle at night: try again when the night window ends. */
			enter(c, CTL_IDLE, now);
		} else if (in->pumped_ul - c->pumped_dry_ul >= (int64_t)p->v_dry_ml * UL_PER_ML) {
			c->dried = true;
			enter(c, CTL_IDLE, now);
		} else {
			/* emptying the bottom of the reservoir */
		}
		break;

	case CTL_FILL:
		if (low_got_dry && c->rise.valid) {
			/*
			 * L was wet in this FILL and dried again while we pumped
			 * k_lo * q̂: the inflow is below that.
			 */
			c->rise.valid = false;
			scale_qhat(c, p->k_lo);
		}
		if (in->high_is_wet && in->low_is_wet) {
			if (high_got_wet && measure(c, &c->rise, in, true, &q_meas_mlh)) {
				update_ema(c, q_meas_mlh);
			}
			c->h_checking = false;
			enter(c, CTL_DRAIN, now);
		} else if (c->h_checking) {
			if (!in->low_is_wet) {
				c->h_checking = false; /* the inflow stopped: no verdict */
			} else if (h_check_over(c, now)) {
				c->h_checking = false;
				c->h_checked = true;
				c->t_high_seen_ms = now;
				c->n_h_missed++;
				c->n_l_cycles = 0; /* a fresh q̂ before trying again */
				if (c->n_h_missed >= H_CHECK_TRIES) {
					set_fault(c, CTL_FAULT_H_STUCK_DRY);
				}
				enter(c, CTL_DRAIN, now);
			} else if ((p->q_in_max_mlh > 0) && (c->v_max_ul >= guard_limit_ul(p))) {
				c->h_checking = false; /* too risky to wait longer: no verdict */
				c->fast_until_ms = now + FAST_RAMP_HOLD_MS;
				enter(c, CTL_DRAIN, now);
			} else {
				/* H should get wet */
			}
		} else if (in->low_is_wet && (p->q_in_max_mlh > 0) &&
			   (c->v_max_ul >= (int64_t)p->v_fill_max_ml * UL_PER_ML)) {
			/* Do not wait for H: it may be stuck dry. */
			enter(c, CTL_DRAIN, now);
		} else if (!in->low_is_wet &&
			   ((in->pumped_ul - c->pumped_low_dry_ul >=
			     (int64_t)p->v_below_l_ml * UL_PER_ML) ||
			    (now - MAX(c->t_low_dry_ms, c->t_state_ms) >= seconds_ms(p->t_idle_s)))) {
			/*
			 * Inflow below k_lo * q̂, or the AC is off. Stop before the
			 * 60 mL under L is gone and the pickup draws air (DRY
			 * empties it later, in daytime).
			 */
			scale_qhat(c, p->idle_factor);
			enter(c, CTL_IDLE, now);
		} else {
			/* filling */
		}
		break;

	case CTL_DRAIN:
		if (!in->low_is_wet) {
			if (low_got_dry && measure(c, &c->fall, in, false, &q_meas_mlh)) {
				update_ema(c, q_meas_mlh);
			}
			enter(c, CTL_FILL, now);
		} else if (in->high_is_wet) {
			if (high_got_wet) {
				/*
				 * H dried and got wet again while we pumped
				 * k_hi * q̂ with H dry: the inflow is above that.
				 */
				c->fall.valid = false;
				scale_qhat(c, p->k_hi);
				c->events |= CTL_EV_BOOST;
			}
			if (now - MAX(c->t_boost_ms, c->t_high_wet_ms) >= seconds_ms(p->t_drain_s)) {
				/* Pump too slow for the inflow: raise q̂, then escalate. */
				if (c->n_boosts >= p->max_boosts) {
					enter(c, CTL_EMERGENCY, now);
				} else {
					scale_qhat(c, p->boost_factor);
					c->n_boosts++;
					c->t_boost_ms = now;
					c->events |= CTL_EV_BOOST;
				}
			}
		} else if ((p->q_in_max_mlh > 0) &&
			   (now - c->t_state_ms >= DRAIN_MAX_MS)) {
			/* L should have dried long ago: pump the box surely empty. */
			enter(c, CTL_EMERGENCY, now);
		} else {
			/* draining with H dry */
		}
		break;

	case CTL_EMERGENCY:
		if (c->overflow) {
			/* The float decides, see above. */
		} else if (!in->low_is_wet) {
			/*
			 * A full-speed fall is short and biased by the debounce
			 * delay, so it is only blended in like any other one.
			 */
			if (low_got_dry && measure(c, &c->fall, in, false, &q_meas_mlh)) {
				update_ema(c, q_meas_mlh);
			}
			/* Come down from full speed quickly, or we drain below L. */
			c->fast_until_ms = now + FAST_RAMP_HOLD_MS;
			enter(c, CTL_FILL, now);
		} else if (in->high_is_wet && !c->problem &&
			   (now - MAX(c->t_state_ms, c->t_high_wet_ms) >= seconds_ms(p->t_fail_s))) {
			/* Full speed and still not clearing H: pump failure. */
			set_problem(c, true);
		} else {
			/* emptying at full speed */
		}
		break;

	case CTL_SENSOR_FAULT:
		if (c->fault == CTL_FAULT_MISMATCH) {
			if (!in->high_is_wet) {
				set_fault(c, CTL_FAULT_L_STUCK_DRY); /* H moves: H is right */
			} else if ((p->q_in_max_mlh > 0) && (c->n_l_chatter < L_CHATTER_N) &&
				   (c->v_empty_ul <= (int64_t)p->v_lh_ml * UL_PER_ML - EMPTY_MARGIN_UL)) {
				/* Surely pumped below H, and L agrees: H lies. */
				set_fault(c, CTL_FAULT_H_STUCK_WET);
				c->high_was_wet = false;
				ctl_invalidate(c);
				enter(c, CTL_FILL, now);
			} else {
				/* not known yet */
			}
		} else if (in->low_is_wet && in->high_is_wet && !c->problem &&
			   (now - c->t_high_wet_ms >= 2 * seconds_ms(p->t_fail_s))) {
			set_problem(c, true); /* L stuck wet, and H does not clear either */
		} else {
			/* running on H alone */
		}
		break;

	default:
		break;
	}

	/* ---- Whole cycles: L wet edge to L wet edge --------------------------- */
	if ((c->state == CTL_IDLE) || (c->state == CTL_DRY) || (c->state == CTL_BLIND) ||
	    (c->state == CTL_SENSOR_FAULT)) {
		c->cycle.valid = false;
		c->n_l_cycles = 0;
	}
	if (low_got_wet && (c->state == CTL_FILL)) {
		if (measure_cycle(c, in, &q_meas_mlh)) {
			const fix16_t diff_mlh = fix16_abs(fix16_ssub(q_meas_mlh, c->q_cycle_mlh));

			c->n_l_cycles = (diff_mlh <= (q_meas_mlh / 5)) ? (c->n_l_cycles + 1) : 1;
			c->q_cycle_mlh = q_meas_mlh;
			update_ema(c, q_meas_mlh);
		}
		if (h_check_due(c, in)) {
			c->h_checking = true;
			c->t_h_check_ms = now;
		}
		c->cycle = (struct ctl_ref){ true, now, in->pumped_ul };
	}

	/* ---- Measurement references, after the transitions ------------------- */
	if (low_got_wet && (c->state == CTL_FILL) && !c->rise.valid) {
		c->rise = (struct ctl_ref){ true, now, in->pumped_ul };
	}
	if (high_got_dry && ((c->state == CTL_DRAIN) || (c->state == CTL_EMERGENCY))) {
		c->fall = (struct ctl_ref){ true, now, in->pumped_ul };
	}

	if (c->problem && !in->high_is_wet) {
		set_problem(c, false);
	}

	/* ---- Output ------------------------------------------------------------ */
	out->fast_ramp = (now < c->fast_until_ms);
	switch (c->state) {
	case CTL_FILL:
		out->flow_cmd_mlh = c->h_checking
					    ? 0
					    : night_capped(c, in, qhat_times(c, p->k_lo), false);
		break;
	case CTL_DRAIN:
		/* H is seldom reached, and only ~81 mL are left above it: no night
		 * cap, at least q_safe, and at once. */
		out->fast_ramp = out->fast_ramp || in->high_is_wet;
		out->flow_cmd_mlh = guarded(
			c, impatient(c,
				     in->high_is_wet
					     ? MAX(qhat_times(c, p->k_hwet), p->q_safe_mlh)
					     : night_capped(c, in, qhat_times(c, p->k_hi), true),
				     now));
		break;
	case CTL_EMERGENCY:
		out->flow_cmd_mlh = p->q_emerg_mlh;
		out->fast_ramp = true;
		break;
	case CTL_SENSOR_FAULT:
		/*
		 * Only H is trusted: safe speed until three times the volume between
		 * the sensors went out since H dried. That passes L, so a repaired
		 * L is noticed. Then stop: H starts the pump again.
		 */
		if (in->high_is_wet && (now - c->t_high_wet_ms >= seconds_ms(p->t_drain_s))) {
			out->flow_cmd_mlh = p->q_emerg_mlh; /* q_safe does not clear H */
			out->fast_ramp = true;
		} else if (in->pumped_ul - c->pumped_h_dry_ul <
			   3 * ((int64_t)p->v_lh_ml + p->v_below_l_ml) * UL_PER_ML) {
			out->flow_cmd_mlh = p->q_safe_mlh;
		} else {
			out->flow_cmd_mlh = 0;
		}
		break;
	case CTL_BLIND:
		out->flow_cmd_mlh = p->q_blind_mlh;
		break;
	case CTL_DRY:
		out->flow_cmd_mlh = p->q_dry_mlh;
		break;
	case CTL_IDLE:
	default:
		out->flow_cmd_mlh = 0;
		break;
	}
	if (c->overflow) {
		out->flow_cmd_mlh = p->q_emerg_mlh; /* whatever state L and H ask for */
		out->fast_ramp = true;
	}
	out->must_pump = c->overflow || (c->state == CTL_EMERGENCY) ||
			 ((c->state != CTL_SENSOR_FAULT) && (p->q_in_max_mlh > 0) &&
			  c->guard_full);
}
