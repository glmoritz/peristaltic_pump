/*
 * Closed-loop test of the level controller against a simulated reservoir.
 *
 * The plant model uses the reservoir volumes of cad/reservoir.py (design.md
 * §4.7), sensor hysteresis, the firmware debounce, the motor speed ramp and a
 * pump that really moves 85 % of what the firmware believes (uncalibrated
 * V_rev). Integers throughout, like the firmware: volumes in uL, flows in
 * mL/h, time in ms; the wavy inflow uses libfixmath's fix16_sin.
 *
 * Time is simulated, so 48 h of control cycles run in seconds.
 */

#include <zephyr/kernel.h>
#include <zephyr/sys/util.h>
#include <zephyr/ztest.h>

#include <fix16.h>

#include "control.h"

#define CYCLE_MS     CONFIG_PUMP_CYCLE_MS
#define HOUR_MS      ((int64_t)3600 * 1000)

/* Reservoir, uL above the floor (conical floor, 2026-12-20). */
#define V_L_TRIP_UL  ((int64_t)60 * 1000)
#define V_H_TRIP_UL  ((int64_t)(60 + 65) * 1000)
#define V_LID_UL     ((int64_t)(60 + 65 + 81) * 1000)
#define V_AIR_UL     ((int64_t)5 * 1000)
#define HYST_UL      ((int64_t)3 * 1000)

#define EFFICIENCY_PCT   85   /* real / believed displacement */
#define RAMP_MLH_S       CONFIG_PUMP_DEF_RAMP_MLH_S
#define RAMP_FAST_MLH_S  CONFIG_PUMP_DEF_RAMP_FAST_MLH_S

struct sensor {
	bool raw;          /* with hysteresis, before the debounce */
	bool stable;       /* debounced, what the controller sees */
	int64_t since_ms;  /* raw state held since */
};

struct plant {
	int64_t volume_ul;      /* water in the reservoir */
	int32_t motor_mlh;      /* ramped motor flow, firmware units */
	int64_t pumped_ul;      /* firmware's count of the volume moved */
	int64_t pumped_rem;     /* remainder of that division */
	int64_t real_rem;       /* remainder of the real outflow division */
	int64_t in_rem;         /* remainder of the inflow division */
	bool dead;              /* hose slipped: motor turns, no water moves */
	int64_t drying_until_ms; /* DRY (and its ramp-down) may pump air until then */
	struct ctl_out out;     /* last command: kept across run() calls */
	bool low_stuck_dry;     /* L sensor broken */
	struct sensor low, high;
};

struct stats {
	int64_t v_min_ul, v_max_ul;
	bool overflow, air;     /* air: drawn outside a dry-out, which is the gurgle we avoid */
	int64_t t_overflow_ms, t_problem_ms, t_emergency_ms;
	int emergencies, problems, measurements, dry_outs;
};

typedef int32_t (*inflow_fn)(int64_t t_ms);

static struct ctl_params params;

static void sensor_update(struct sensor *s, int64_t v_ul, int64_t trip_ul, int64_t now)
{
	if (!s->raw && (v_ul > trip_ul + HYST_UL)) {
		s->raw = true;
		s->since_ms = now;
	} else if (s->raw && (v_ul < trip_ul - HYST_UL)) {
		s->raw = false;
		s->since_ms = now;
	} else {
		/* no change */
	}
	if ((s->raw != s->stable) && (now - s->since_ms >= CONFIG_PUMP_DEBOUNCE_MS)) {
		s->stable = s->raw;
	}
}

static void run(struct plant *pl, struct ctl *c, struct stats *st, inflow_fn inflow,
		int64_t t0, int64_t t1, bool night)
{
	struct ctl_out out = pl->out;

	for (int64_t t = t0; t < t1; t += CYCLE_MS) {
		/* Motor ramp towards the command, as pump.c does. */
		const int32_t rate = out.fast_ramp ? RAMP_FAST_MLH_S : RAMP_MLH_S;
		const int32_t step = MAX(1, (rate * CYCLE_MS) / 1000);

		if (pl->motor_mlh < out.flow_cmd_mlh) {
			pl->motor_mlh = MIN(pl->motor_mlh + step, out.flow_cmd_mlh);
		} else {
			pl->motor_mlh = MAX(pl->motor_mlh - step, out.flow_cmd_mlh);
		}

		/* Volumes over one cycle: mL/h * ms / 3600 = uL, remainders kept. */
		pl->pumped_rem += (int64_t)pl->motor_mlh * CYCLE_MS;
		pl->pumped_ul += pl->pumped_rem / 3600;
		pl->pumped_rem %= 3600;

		int64_t real_ul = 0;

		if (!pl->dead && (pl->volume_ul > 0)) {
			pl->real_rem += (int64_t)pl->motor_mlh * CYCLE_MS * EFFICIENCY_PCT;
			real_ul = pl->real_rem / (3600 * 100);
			pl->real_rem %= (3600 * 100);
		}
		pl->in_rem += (int64_t)inflow(t) * CYCLE_MS;
		const int64_t in_ul = pl->in_rem / 3600;

		pl->in_rem %= 3600;
		pl->volume_ul = MAX(pl->volume_ul + in_ul - real_ul, 0);

		if (c->state == CTL_DRY) {
			pl->drying_until_ms = t + 60000; /* ramp-down after DRY ends */
		}
		if ((pl->volume_ul < V_AIR_UL) && (real_ul > 0) && (t > pl->drying_until_ms)) {
			st->air = true;
		}
		if ((pl->volume_ul > V_LID_UL) && !st->overflow) {
			st->overflow = true;
			st->t_overflow_ms = t;
		}
		st->v_min_ul = MIN(st->v_min_ul, pl->volume_ul);
		st->v_max_ul = MAX(st->v_max_ul, pl->volume_ul);

		sensor_update(&pl->low, pl->low_stuck_dry ? 0 : pl->volume_ul, V_L_TRIP_UL, t);
		sensor_update(&pl->high, pl->volume_ul, V_H_TRIP_UL, t);

		const struct ctl_in in = {
			.now_ms = t,
			.low_is_wet = pl->low.stable,
			.high_is_wet = pl->high.stable,
			.pumped_ul = pl->pumped_ul,
			.night_active = night,
		};

		ctl_step(c, &in, &out);

		if ((c->events & CTL_EV_MEASURED) != 0u) {
			st->measurements++;
		}
		if (((c->events & CTL_EV_STATE) != 0u) && (c->state == CTL_DRY)) {
			st->dry_outs++;
		}
		if ((c->events & CTL_EV_EMERGENCY) != 0u) {
			st->emergencies++;
			if (st->t_emergency_ms < 0) {
				st->t_emergency_ms = t;
			}
		}
		if ((c->events & CTL_EV_PROBLEM_ON) != 0u) {
			st->problems++;
			if (st->t_problem_ms < 0) {
				st->t_problem_ms = t;
			}
		}
		c->events = 0u;
	}
	pl->out = out;
}

static void setup(struct plant *pl, struct ctl *c, struct stats *st, int32_t v0_ml,
		  int32_t q_hat0_mlh)
{
	*pl = (struct plant){.volume_ul = (int64_t)v0_ml * 1000};
	*st = (struct stats){
		.v_min_ul = INT64_MAX,
		.v_max_ul = 0,
		.t_overflow_ms = -1,
		.t_problem_ms = -1,
		.t_emergency_ms = -1,
	};
	ctl_init(c, &params, q_hat0_mlh);
}

/* ---- Inflow profiles (mL/h) --------------------------------------------- */

static int32_t in_1000(int64_t t)
{
	ARG_UNUSED(t);
	return 1000;
}

static int32_t in_1500(int64_t t)
{
	ARG_UNUSED(t);
	return 1500;
}

static int32_t in_steps(int64_t t)
{
	int32_t q = 800;

	if (t < 6 * HOUR_MS) {
		q = 500;
	} else if (t < 12 * HOUR_MS) {
		q = 1500;
	} else if (t < 14 * HOUR_MS) {
		q = 0; /* AC off */
	} else {
		/* 800 */
	}
	return q;
}

/* Inverter AC: 1000 +- 600 mL/h, 3 h period (fix16_sin). */
static int32_t in_wavy(int64_t t)
{
	const int64_t period_ms = 3 * HOUR_MS;
	const fix16_t phase = (fix16_t)(((t % period_ms) * fix16_one) / period_ms); /* [0, 1) */
	const fix16_t angle = fix16_mul(fix16_mul(fix16_pi, fix16_from_int(2)), phase);

	return 1000 + (int32_t)fix16_to_int(fix16_mul(fix16_from_int(600), fix16_sin(angle)));
}

/* AC on 6 h at 1 L/h, then off. */
static int32_t in_on_off(int64_t t)
{
	return (t < 6 * HOUR_MS) ? 1000 : 0;
}

/* q̂ settles on q_in / efficiency: the firmware counts what it believes it pumps. */
static int32_t expected_qhat(int32_t q_in_mlh)
{
	return (q_in_mlh * 100) / EFFICIENCY_PCT;
}

/* ---- Scenarios ------------------------------------------------------------ */

static void *suite_setup(void)
{
	ctl_params_default(&params);
	return NULL;
}

ZTEST(control, test_steady)
{
	struct plant pl;
	struct ctl c;
	struct stats st;

	setup(&pl, &c, &st, 100, 500);
	run(&pl, &c, &st, in_1000, 0, 24 * HOUR_MS, false);

	const int32_t q = ctl_q_hat_mlh(&c);
	const int32_t expect = expected_qhat(1000);

	TC_PRINT("steady 1 L/h: q_hat %d (expect ~%d), %d measurements, level %lld..%lld mL\n",
		 q, expect, st.measurements, st.v_min_ul / 1000, st.v_max_ul / 1000);
	zassert_false(st.overflow || st.air, "overflow or air");
	zassert_within(q, expect, expect / 10, "q_hat %d not ~%d", q, expect);
	zassert_true(st.measurements > 20, "only %d measurements", st.measurements);
	zassert_true(st.v_min_ul > V_L_TRIP_UL - 25000, "level fell to %lld uL", st.v_min_ul);
	zassert_equal(st.problems, 0, "problem raised");
}

ZTEST(control, test_steps)
{
	struct plant pl;
	struct ctl c;
	struct stats st;

	setup(&pl, &c, &st, 100, 800);
	run(&pl, &c, &st, in_steps, 0, 20 * HOUR_MS, false);

	const int32_t q = ctl_q_hat_mlh(&c);
	const int32_t expect = expected_qhat(800);

	TC_PRINT("steps 0.5/1.5/off/0.8 L/h: q_hat %d (expect ~%d), %d emergencies\n", q, expect,
		 st.emergencies);
	zassert_false(st.overflow || st.air, "overflow or air");
	zassert_equal(st.problems, 0, "problem raised");
	zassert_within(q, expect, (expect * 15) / 100, "q_hat %d after the last step", q);
}

ZTEST(control, test_wavy)
{
	struct plant pl;
	struct ctl c;
	struct stats st;

	setup(&pl, &c, &st, 100, 1000);
	run(&pl, &c, &st, in_wavy, 0, 48 * HOUR_MS, false);

	TC_PRINT("inverter AC 0.4..1.6 L/h: level %lld..%lld mL, %d emergencies, %d meas.\n",
		 st.v_min_ul / 1000, st.v_max_ul / 1000, st.emergencies, st.measurements);
	zassert_false(st.overflow || st.air, "overflow or air");
	zassert_equal(st.problems, 0, "problem raised");
	zassert_equal(st.emergencies, 0, "%d emergencies on a smooth inflow", st.emergencies);
}

ZTEST(control, test_dead_pump)
{
	struct plant pl;
	struct ctl c;
	struct stats st;
	const int64_t t_dead = HOUR_MS;

	setup(&pl, &c, &st, 100, expected_qhat(1500));
	run(&pl, &c, &st, in_1500, 0, t_dead, false);
	pl.dead = true;
	run(&pl, &c, &st, in_1500, t_dead, t_dead + HOUR_MS, false);

	TC_PRINT("dead pump at 1.5 L/h: problem at +%lld s, overflow at +%lld s\n",
		 (st.t_problem_ms - t_dead) / 1000, (st.t_overflow_ms - t_dead) / 1000);
	zassert_true(st.t_problem_ms >= 0, "no problem raised");
	zassert_true((st.t_overflow_ms < 0) || (st.t_problem_ms < st.t_overflow_ms),
		     "the problem came after the overflow");
}

ZTEST(control, test_sensor_fault)
{
	struct plant pl;
	struct ctl c;
	struct stats st;

	setup(&pl, &c, &st, 100, 1000);
	pl.low_stuck_dry = true;
	run(&pl, &c, &st, in_1000, 0, 4 * HOUR_MS, false);

	zassert_true(c.sensor_fault, "sensor fault not detected");
	zassert_false(st.overflow, "overflow");
}

ZTEST(control, test_night_cap)
{
	struct plant pl;
	struct ctl c;
	struct stats st;

	/* Cap below the inflow: the saw-tooth shrinks, no emergency storm. */
	setup(&pl, &c, &st, 100, 1000);
	params.night_cap_mlh = 800;
	run(&pl, &c, &st, in_1000, 0, 12 * HOUR_MS, true);
	params.night_cap_mlh = 0;

	TC_PRINT("night cap 0.8 L/h, inflow 1 L/h: level %lld..%lld mL, %d emergencies\n",
		 st.v_min_ul / 1000, st.v_max_ul / 1000, st.emergencies);
	zassert_false(st.overflow || st.air, "overflow or air");
	zassert_equal(st.problems, 0, "problem raised");
	zassert_true(st.emergencies <= 1, "%d emergencies: the cap fights the inflow",
		     st.emergencies);
}

/* The AC goes off in daytime: IDLE stops before air, then DRY empties the box once. */
ZTEST(control, test_dry_out)
{
	struct plant pl;
	struct ctl c;
	struct stats st;

	setup(&pl, &c, &st, 100, 1000);
	run(&pl, &c, &st, in_on_off, 0, 6 * HOUR_MS, false);
	run(&pl, &c, &st, in_on_off, 6 * HOUR_MS, 7 * HOUR_MS, false);
	const int64_t v_idle_ul = pl.volume_ul;

	run(&pl, &c, &st, in_on_off, 7 * HOUR_MS, 12 * HOUR_MS, false);

	TC_PRINT("dry-out: %lld mL left after IDLE, %lld mL after DRY, %d dry-outs, state %s\n",
		 v_idle_ul / 1000, pl.volume_ul / 1000, st.dry_outs, ctl_state_name(c.state));
	zassert_false(st.overflow || st.air, "overflow, or air outside the dry-out");
	zassert_true(v_idle_ul > V_AIR_UL + 10000, "IDLE left only %lld uL", v_idle_ul);
	zassert_true(pl.volume_ul < V_AIR_UL, "not dried: %lld uL left", pl.volume_ul);
	zassert_equal(st.dry_outs, 1, "%d dry-outs in one dry spell", st.dry_outs);
	zassert_equal(c.state, CTL_IDLE, "state %s", ctl_state_name(c.state));
	zassert_equal(pl.motor_mlh, 0, "motor still running");
}

/* The AC goes off at night: no dry-out (no gurgle) until the night window ends. */
ZTEST(control, test_dry_out_waits_for_day)
{
	struct plant pl;
	struct ctl c;
	struct stats st;

	setup(&pl, &c, &st, 100, 1000);
	run(&pl, &c, &st, in_on_off, 0, 6 * HOUR_MS, false);
	run(&pl, &c, &st, in_on_off, 6 * HOUR_MS, 12 * HOUR_MS, true);   /* night */
	const int64_t v_night_ul = pl.volume_ul;
	const int night_dry_outs = st.dry_outs;

	run(&pl, &c, &st, in_on_off, 12 * HOUR_MS, 13 * HOUR_MS, false); /* morning */

	TC_PRINT("night: %lld mL kept, %d dry-outs; morning: %lld mL left, %d dry-outs\n",
		 v_night_ul / 1000, night_dry_outs, pl.volume_ul / 1000, st.dry_outs);
	zassert_false(st.overflow || st.air, "overflow, or air outside the dry-out");
	zassert_equal(night_dry_outs, 0, "dried out at night");
	zassert_true(v_night_ul > V_AIR_UL + 10000, "night left only %lld uL", v_night_ul);
	zassert_true(pl.volume_ul < V_AIR_UL, "not dried in the morning: %lld uL", pl.volume_ul);
}

static bool ac_back;

static int32_t in_back(int64_t t)
{
	return ((t < 6 * HOUR_MS) || ac_back) ? 1000 : 0;
}

/* The AC comes back during the dry-out: back to the normal loop, no harm. */
ZTEST(control, test_dry_out_interrupted)
{
	struct plant pl;
	struct ctl c;
	struct stats st;
	int64_t t = 0;

	ac_back = false;
	setup(&pl, &c, &st, 100, 1000);
	run(&pl, &c, &st, in_back, 0, 6 * HOUR_MS, false);
	t = 6 * HOUR_MS;
	while ((c.state != CTL_DRY) && (t < 12 * HOUR_MS)) {
		run(&pl, &c, &st, in_back, t, t + CYCLE_MS, false);
		t += CYCLE_MS;
	}
	zassert_equal(c.state, CTL_DRY, "no dry-out started");
	run(&pl, &c, &st, in_back, t, t + 30000, false);  /* 30 s into the dry-out */
	ac_back = true;
	run(&pl, &c, &st, in_back, t + 30000, t + 6 * HOUR_MS, false);

	const int32_t q = ctl_q_hat_mlh(&c);
	const int32_t expect = expected_qhat(1000);

	TC_PRINT("AC back during DRY: state %s, q_hat %d (expect ~%d), level %lld..%lld mL\n",
		 ctl_state_name(c.state), q, expect, st.v_min_ul / 1000, st.v_max_ul / 1000);
	zassert_false(st.overflow, "overflow");
	zassert_equal(st.problems, 0, "problem raised");
	zassert_true((c.state == CTL_FILL) || (c.state == CTL_DRAIN), "state %s",
		     ctl_state_name(c.state));
	zassert_within(q, expect, (expect * 15) / 100, "q_hat %d", q);
}

ZTEST_SUITE(control, NULL, suite_setup, NULL, NULL, NULL);
