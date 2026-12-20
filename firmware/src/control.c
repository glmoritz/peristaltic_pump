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
 *      max_boosts times.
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
	};

	return ((uint32_t)s < (uint32_t)CTL_STATE_COUNT) ? names[s] : "?";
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
	};
	c->q_hat_mlh = fix16_from_int(CLAMP(q_hat_mlh, p->q_min_mlh, p->q_hat_max_mlh));
}

void ctl_invalidate(struct ctl *c)
{
	c->rise.valid = false;
	c->fall.valid = false;
}

static void set_problem(struct ctl *c, bool on)
{
	if (on != c->problem) {
		c->problem = on;
		c->events |= on ? CTL_EV_PROBLEM_ON : CTL_EV_PROBLEM_OFF;
	}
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

void ctl_step(struct ctl *c, const struct ctl_in *in, struct ctl_out *out)
{
	const struct ctl_params *p = c->p;
	const int64_t now = in->now_ms;
	fix16_t q_meas_mlh = 0;

	if (!c->started) {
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
	if (low_got_dry) {
		c->t_low_dry_ms = now;
		c->pumped_low_dry_ul = in->pumped_ul;
	}
	if (in->low_is_wet) {
		c->dried = false; /* water again: the next dry spell gets a dry-out */
	}
	c->pumped_now_ul = in->pumped_ul;

	/*
	 * ---- Sensor plausibility ---------------------------------------------
	 * H wet with L dry cannot happen physically. The fault latches until L
	 * is seen wet again (a stuck-dry L would otherwise clear it every time
	 * H dries).
	 */
	if (!in->low_is_wet && in->high_is_wet) {
		if (c->t_implausible_ms < 0) {
			c->t_implausible_ms = now;
		}
		if ((c->state != CTL_SENSOR_FAULT) &&
		    (now - c->t_implausible_ms >= seconds_ms(p->t_sensor_fault_s))) {
			c->sensor_fault = true;
			c->events |= CTL_EV_PROBLEM_ON;
			enter(c, CTL_SENSOR_FAULT, now);
		}
	} else {
		c->t_implausible_ms = -1;
		if ((c->state == CTL_SENSOR_FAULT) && in->low_is_wet) {
			c->sensor_fault = false;
			c->events |= CTL_EV_PROBLEM_OFF;
			ctl_invalidate(c);
			enter(c, in->high_is_wet ? CTL_DRAIN : CTL_FILL, now);
		}
	}

	/* ---- State transitions ------------------------------------------------ */
	switch (c->state) {
	case CTL_IDLE:
		if (in->high_is_wet && in->low_is_wet) {
			enter(c, CTL_DRAIN, now);
		} else if (in->low_is_wet) {
			enter(c, CTL_FILL, now);
		} else if (!c->dried && (p->v_dry_ml > 0) && !in->night_active &&
			   (now - c->t_state_ms >= seconds_ms(p->t_dry_delay_s))) {
			/* The AC has been off a while, and it is daytime: dry out. */
			enter(c, CTL_DRY, now);
		} else {
			/* still no water */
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
		} else {
			/* draining with H dry */
		}
		break;

	case CTL_EMERGENCY:
		if (!in->low_is_wet) {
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
	default:
		break;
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
		out->flow_cmd_mlh = night_capped(c, in, qhat_times(c, p->k_lo), false);
		break;
	case CTL_DRAIN:
		/* Never capped while H is wet: only ~81 mL left above H. */
		out->flow_cmd_mlh = in->high_is_wet
					    ? qhat_times(c, p->k_hwet)
					    : night_capped(c, in, qhat_times(c, p->k_hi), true);
		break;
	case CTL_EMERGENCY:
		out->flow_cmd_mlh = p->q_emerg_mlh;
		out->fast_ramp = true;
		break;
	case CTL_SENSOR_FAULT:
		/* Only H is trusted: safe speed while it is wet, else about q̂. */
		out->flow_cmd_mlh = in->high_is_wet ? p->q_safe_mlh : ctl_q_hat_mlh(c);
		break;
	case CTL_DRY:
		out->flow_cmd_mlh = p->q_dry_mlh;
		break;
	case CTL_IDLE:
	default:
		out->flow_cmd_mlh = 0;
		break;
	}
}
