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
#define V_FLOAT_UL   (V_LID_UL - (int64_t)52 * 1000) /* cad/overflow.py: 52..61 mL left */
#define V_AIR_UL     ((int64_t)5 * 1000)
#define HYST_UL      ((int64_t)3 * 1000)

#define EFFICIENCY_PCT   85   /* real / believed displacement, unless a test changes eff_pct */
#define RAMP_MLH_S       CONFIG_PUMP_DEF_RAMP_MLH_S
#define RAMP_FAST_MLH_S  CONFIG_PUMP_DEF_RAMP_FAST_MLH_S

enum stuck { WORKS = 0, STUCK_DRY, STUCK_WET, FLICKER };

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
	enum stuck low_stuck, high_stuck, float_stuck; /* broken sensors */
	bool float_fitted;
	enum ctl_ac ac;         /* AC state told to the controller */
	struct sensor low, high, flt;
};

struct stats {
	int64_t v_min_ul, v_max_ul;
	int64_t spilled_ul;     /* ran over the lid */
	bool overflow, air;     /* air: drawn outside a dry-out, which is the gurgle we avoid */
	int64_t t_overflow_ms, t_problem_ms, t_emergency_ms;
	int64_t t_overflow_flag_ms; /* the float was believed */
	int emergencies, problems, measurements, dry_outs, l_cycles;
	int32_t q_max_mlh;      /* fastest the motor ran */
	int64_t speed_ms[4];    /* time below 0.75, 1.5, 2 and above 2 times q̂ */
};

typedef int32_t (*inflow_fn)(int64_t t_ms);

static struct ctl_params params;
static int32_t eff_pct = EFFICIENCY_PCT;

/* xorshift32: the same "random" run every time. */
static uint32_t rng = 1u;

static uint32_t rnd(void)
{
	rng ^= rng << 13;
	rng ^= rng >> 17;
	rng ^= rng << 5;
	return rng;
}

static void sensor_update(struct sensor *s, int64_t v_true_ul, enum stuck how, int64_t trip_ul,
			  int64_t now)
{
	if (how == FLICKER) {
		/* A loose wire: a new random reading every 5 s on average. */
		if ((rnd() % (5000u / CYCLE_MS)) == 0u) {
			s->raw = (rnd() & 0x100u) != 0u;
			s->since_ms = now;
		}
		if ((s->raw != s->stable) && (now - s->since_ms >= CONFIG_PUMP_DEBOUNCE_MS)) {
			s->stable = s->raw;
		}
		return;
	}

	const int64_t v_ul = (how == WORKS) ? v_true_ul : ((how == STUCK_DRY) ? 0 : INT32_MAX);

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
			pl->real_rem += (int64_t)pl->motor_mlh * CYCLE_MS * eff_pct;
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
		if (pl->volume_ul > V_LID_UL) {
			if (!st->overflow) {
				st->overflow = true;
				st->t_overflow_ms = t;
			}
			st->spilled_ul += pl->volume_ul - V_LID_UL;
			pl->volume_ul = V_LID_UL;
		}
		st->v_min_ul = MIN(st->v_min_ul, pl->volume_ul);
		st->v_max_ul = MAX(st->v_max_ul, pl->volume_ul);

		const bool l_was = pl->low.stable;

		sensor_update(&pl->low, pl->volume_ul, pl->low_stuck, V_L_TRIP_UL, t);
		sensor_update(&pl->high, pl->volume_ul, pl->high_stuck, V_H_TRIP_UL, t);
		sensor_update(&pl->flt, pl->volume_ul, pl->float_stuck, V_FLOAT_UL, t);
		st->l_cycles += (pl->low.stable && !l_was) ? 1 : 0;
		const int32_t rel = (pl->motor_mlh * 100) / MAX(ctl_q_hat_mlh(c), 1);

		st->speed_ms[(rel < 75) ? 0 : ((rel < 150) ? 1 : ((rel < 200) ? 2 : 3))] += CYCLE_MS;
		st->q_max_mlh = MAX(st->q_max_mlh, pl->motor_mlh);

		const struct ctl_in in = {
			.now_ms = t,
			.low_is_wet = pl->low.stable,
			.high_is_wet = pl->high.stable,
			.pumped_ul = pl->pumped_ul,
			.night_active = night,
			.float_is_wet = pl->float_fitted && pl->flt.stable,
			.ac = pl->ac,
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
		if (c->overflow && (st->t_overflow_flag_ms < 0)) {
			st->t_overflow_flag_ms = t;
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
		.t_overflow_flag_ms = -1,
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
	TC_PRINT("  %d L cycles in 24 h, fastest %d mL/h\n", st.l_cycles, st.q_max_mlh);
	TC_PRINT("  time at <0.75, 0.75..1.5, 1.5..2, >2 times q_hat: %lld %lld %lld %lld min\n",
		 st.speed_ms[0] / 60000, st.speed_ms[1] / 60000, st.speed_ms[2] / 60000,
		 st.speed_ms[3] / 60000);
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
	zassert_true((st.t_overflow_ms < 0) || (st.t_problem_ms + 60000 < st.t_overflow_ms),
		     "the alarm leaves less than a minute before the overflow");
}

ZTEST(control, test_sensor_fault)
{
	struct plant pl;
	struct ctl c;
	struct stats st;

	setup(&pl, &c, &st, 100, 1000);
	pl.low_stuck = STUCK_DRY;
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

/* ---- Any one sensor stuck, in either state (design.md §6.3) -------------------- */

static int32_t jump_from_mlh, jump_to_mlh;
static int64_t t_jump_ms;

static int32_t in_jump(int64_t t)
{
	return (t < t_jump_ms) ? jump_from_mlh : jump_to_mlh;
}

/* Break sensors at t0 under every load and onset; the water must stay in the box. */
static void stuck_case(const char *name, enum stuck low, enum stuck high, bool float_fitted,
		       enum stuck flt, enum ctl_fault expect)
{
	static const int32_t jumps[][2] = {{300, 300},  {300, 2000},   {600, 2000}, {1000, 1000},
					   {1000, 2000}, {1500, 1500}, {2000, 2000}, {0, 2000}};
	int64_t worst_ul = 0;
	int64_t slowest_ms = 0;

	for (size_t k = 0; k <= ARRAY_SIZE(jumps); k++) {
		for (int onset = 0; onset < 8; onset++) {
			const int64_t t0 = (6 * HOUR_MS) + (onset * 7 * HOUR_MS) / 60 +
					   ((k == ARRAY_SIZE(jumps)) ? (onset * HOUR_MS) / 3 : 0);
			const inflow_fn inflow = (k == ARRAY_SIZE(jumps)) ? in_wavy : in_jump;
			struct plant pl;
			struct ctl c;
			struct stats st;

			if (k < ARRAY_SIZE(jumps)) {
				jump_from_mlh = jumps[k][0];
				jump_to_mlh = jumps[k][1];
				t_jump_ms = t0; /* the worst moment: together with the fault */
			}
			setup(&pl, &c, &st, 100, 1000);
			pl.float_fitted = float_fitted;
			run(&pl, &c, &st, inflow, 0, t0, false);
			zassert_false(st.overflow || c.sensor_fault, "%s: fault before it broke",
				      name);
			pl.low_stuck = low;
			pl.high_stuck = high;
			pl.float_stuck = flt;

			/* When is it noticed? */
			int64_t t = t0;

			while (!c.sensor_fault && !c.problem && (t < t0 + 30 * HOUR_MS)) {
				run(&pl, &c, &st, inflow, t, t + 60000, false);
				t += 60000;
			}
			run(&pl, &c, &st, inflow, t, t + 6 * HOUR_MS, false);

			worst_ul = MAX(worst_ul, st.v_max_ul);
			slowest_ms = MAX(slowest_ms, t - t0);
			zassert_false(st.overflow, "%s: overflow, load %d onset %d, %lld s after", name,
				      (int)k, onset, (st.t_overflow_ms - t0) / 1000);
			/* an H check needs > ~1.4 L/h; load 7 starts from a dry box */
			if ((expect != CTL_FAULT_NONE) && (k < 7) &&
			    ((jumps[k][1] >= 1500) || (expect != CTL_FAULT_H_STUCK_DRY))) {
				zassert_equal(c.fault, expect, "%s: fault %s, load %d onset %d", name,
					      ctl_fault_name(c.fault), (int)k, onset);
			}
			/* Repaired: the fault clears and the normal loop returns. */
			pl.low_stuck = WORKS;
			pl.high_stuck = WORKS;
			pl.float_stuck = WORKS;
			t += 6 * HOUR_MS;
			run(&pl, &c, &st, in_1500, t, t + HOUR_MS, false);
			t += HOUR_MS;
			ctl_sensor_check(&c); /* the SensorCheck command */
			run(&pl, &c, &st, in_1500, t, t + 30 * HOUR_MS, false);
			zassert_false(st.overflow, "%s: overflow after the repair", name);
			zassert_false(c.sensor_fault, "%s: fault %s stays after the repair", name,
				      ctl_fault_name(c.fault));
		}
	}
	TC_PRINT("%s: highest level %lld of %lld mL, noticed after at most %lld min\n", name,
		 worst_ul / 1000, V_LID_UL / 1000, slowest_ms / 60000);
}

ZTEST(control, test_stuck_high_dry)
{
	stuck_case("H stuck dry", WORKS, STUCK_DRY, false, WORKS, CTL_FAULT_H_STUCK_DRY);
}

ZTEST(control, test_stuck_high_wet)
{
	stuck_case("H stuck wet", WORKS, STUCK_WET, false, WORKS, CTL_FAULT_H_STUCK_WET);
}

ZTEST(control, test_stuck_low_dry)
{
	stuck_case("L stuck dry", STUCK_DRY, WORKS, false, WORKS, CTL_FAULT_L_STUCK_DRY);
}

ZTEST(control, test_stuck_low_wet)
{
	stuck_case("L stuck wet", STUCK_WET, WORKS, false, WORKS, CTL_FAULT_L_STUCK_WET);
}

ZTEST(control, test_stuck_float_wet)
{
	stuck_case("float stuck wet", WORKS, WORKS, true, STUCK_WET, CTL_FAULT_FLOAT);
}

/* Two sensors dead at once: only the float can save the day. */
ZTEST(control, test_both_dry_with_float)
{
	stuck_case("L and H stuck dry, float", STUCK_DRY, STUCK_DRY, true, WORKS, CTL_FAULT_NONE);
}

/* Not fitted: an open float input must change nothing. */
ZTEST(control, test_float_not_fitted)
{
	struct plant pl;
	struct ctl c;
	struct stats st;

	setup(&pl, &c, &st, 100, 1000);
	pl.float_stuck = STUCK_WET;
	run(&pl, &c, &st, in_1000, 0, 6 * HOUR_MS, false);
	zassert_false(c.overflow || c.sensor_fault || st.overflow, "an unfitted float counted");
}

/* The H check finds a healthy H healthy: no false alarm in 10 days of any load. */
ZTEST(control, test_no_false_alarm)
{
	static const inflow_fn loads[] = {in_1000, in_1500, in_steps, in_wavy, in_on_off};

	for (size_t k = 0; k < ARRAY_SIZE(loads); k++) {
		struct plant pl;
		struct ctl c;
		struct stats st;

		setup(&pl, &c, &st, 100, 1000);
		run(&pl, &c, &st, loads[k], 0, 240 * HOUR_MS, false);
		zassert_false(st.overflow, "load %d: overflow", (int)k);
		zassert_equal(st.problems, 0, "load %d: %d false alarms, last fault %s", (int)k,
			      st.problems, ctl_fault_name(c.fault));
		zassert_true((k != 1) || c.h_checked, "load %d: H never checked", (int)k);
	}
}

/* AC hint: cooling with both sensors dry warns and pumps; off dries sooner; it never stops the pump. */
ZTEST(control, test_ac_hint)
{
	struct plant pl;
	struct ctl c;
	struct stats st;

	setup(&pl, &c, &st, 0, 500);
	pl.low_stuck = STUCK_DRY;
	pl.high_stuck = STUCK_DRY;
	pl.ac = CTL_AC_COOLING;
	run(&pl, &c, &st, in_on_off, 0, HOUR_MS, false);
	zassert_true(c.ac_dry, "no warning");
	zassert_equal(c.state, CTL_BLIND, "state %s", ctl_state_name(c.state));
	pl.ac = CTL_AC_UNKNOWN; /* the hint expired */
	run(&pl, &c, &st, in_on_off, HOUR_MS, HOUR_MS + 1000, false);
	zassert_false(c.ac_dry, "the warning outlived the hint");

	/* "Off" while water still comes in: the sensors win. */
	setup(&pl, &c, &st, 100, 1000);
	pl.ac = CTL_AC_OFF;
	run(&pl, &c, &st, in_1000, 0, 6 * HOUR_MS, false);
	zassert_false(st.overflow || (st.dry_outs > 0), "the hint beat the sensors");
	/* Really off: dried out within the hour. */
	run(&pl, &c, &st, in_back, 6 * HOUR_MS, 6 * HOUR_MS, false);
	ac_back = false;
	run(&pl, &c, &st, in_back, 6 * HOUR_MS, 7 * HOUR_MS, false);
	zassert_equal(st.dry_outs, 1, "%d dry-outs", st.dry_outs);
}

/* ---- Slugs: water that arrives in gulps ------------------------------------- */

#define SLUG_S 5 /* a slug runs in with this time constant (a sag in the drain hose emptying) */

static int32_t slug_ml, slug_mean_mlh;
static bool slug_poisson;       /* random arrivals; false = evenly spaced */
static int64_t slug_backlog_ul; /* arrived, still running in */
static int64_t slug_acc;        /* evenly spaced: water collected since the last slug */

/* Call once per cycle. Overlapping slugs add up. */
static int32_t in_slugs(int64_t t)
{
	const int64_t one_ul = (int64_t)slug_ml * 1000;
	bool arrives;

	ARG_UNUSED(t);
	if (slug_poisson) {
		/* Chance per cycle = mean slugs per cycle: a Poisson process. */
		arrives = rnd() < (uint32_t)((((int64_t)slug_mean_mlh * CYCLE_MS) << 32) /
					     (one_ul * 3600));
	} else {
		slug_acc += (int64_t)slug_mean_mlh * CYCLE_MS;
		arrives = slug_acc >= one_ul * 3600;
		slug_acc -= arrives ? one_ul * 3600 : 0;
	}
	slug_backlog_ul += arrives ? one_ul : 0;

	const int64_t now_ul = DIV_ROUND_UP(slug_backlog_ul * CYCLE_MS, SLUG_S * 1000);

	slug_backlog_ul -= now_ul;
	return (int32_t)((now_ul * 3600) / CYCLE_MS);
}

static void slugs(int32_t ml, int32_t mean_mlh, bool poisson, uint32_t seed)
{
	slug_ml = ml;
	slug_mean_mlh = mean_mlh;
	slug_poisson = poisson;
	slug_backlog_ul = 0;
	slug_acc = 0;
	rng = seed * 2654435761u;
}

static const struct {
	const char *name;
	enum stuck low, high;
} one_broken[] = {
	{"healthy", WORKS, WORKS},       {"H stuck dry", WORKS, STUCK_DRY},
	{"H stuck wet", WORKS, STUCK_WET}, {"L stuck dry", STUCK_DRY, WORKS},
	{"L stuck wet", STUCK_WET, WORKS}, {"H flickers", WORKS, FLICKER},
	{"L flickers", FLICKER, WORKS},
};

/* Largest Poisson slug (mL) that must not overflow, per one_broken[], up to 1.5 L/h. */
static const int32_t slug_limit_ml[] = {10, 5, 5, 10, 10, 10, 5};

/*
 * One day of slugs per size, load and seed, the sensor breaking on the way.
 * Evenly spaced slugs of any size must stay in the box; random ones up to
 * slug_limit_ml. Beyond that, water may spill, but the pump must recover.
 */
static void slugs_case(size_t b)
{
	static const int32_t sizes[] = {1, 5, 10, 20, 40};
	static const int32_t means[] = {300, 1000, 1500, 2000};

	for (int poisson = 0; poisson < 2; poisson++) {
		for (size_t m = 0; m < ARRAY_SIZE(means); m++) {
			TC_PRINT("%-11s %-7s %4d mL/h:", one_broken[b].name,
				 (poisson != 0) ? "Poisson" : "even", means[m]);
			for (size_t s = 0; s < ARRAY_SIZE(sizes); s++) {
				const bool must_hold =
					(poisson == 0) ||
					((sizes[s] <= slug_limit_ml[b]) && (means[m] <= 1500));
				int64_t worst_ul = 0;
				int over = 0;

				for (uint32_t seed = 1; seed <= 8; seed++) {
					struct plant pl;
					struct ctl c;
					struct stats st;
					const int64_t t0 = 3 * HOUR_MS + seed * 411000;
					const int64_t t1 = 24 * HOUR_MS;

					setup(&pl, &c, &st, 60, 1000);
					slugs(sizes[s], means[m], poisson != 0, seed);
					run(&pl, &c, &st, in_slugs, 0, t0, false);
					pl.low_stuck = one_broken[b].low;
					pl.high_stuck = one_broken[b].high;
					run(&pl, &c, &st, in_slugs, t0, t1, false);
					worst_ul = MAX(worst_ul, st.v_max_ul);
					over += st.overflow ? 1 : 0;
					zassert_false(must_hold && st.overflow,
						      "overflow: %d mL slugs, %d mL/h, seed %u",
						      sizes[s], means[m], seed);
					zassert_false((b == 0) && must_hold &&
							      ((st.problems > 0) || st.air),
						      "false alarm or air: %d mL, %d mL/h, seed %u",
						      sizes[s], means[m], seed);

					/* Calm again: whatever happened, it must pump. */
					run(&pl, &c, &st, in_1000, t1, t1 + HOUR_MS, false);
					const int64_t spilled_ul = st.spilled_ul;

					run(&pl, &c, &st, in_1000, t1 + HOUR_MS, t1 + 4 * HOUR_MS,
					    false);
					zassert_equal(st.spilled_ul, spilled_ul,
						      "still spilling: %d mL, %d mL/h, seed %u, %s, %s",
						      sizes[s], means[m], seed,
						      ctl_state_name(c.state),
						      ctl_fault_name(c.fault));
				}
				TC_PRINT(" %d:%lld", sizes[s], worst_ul / 1000);
				if (over > 0) {
					TC_PRINT("(%d/8 spill)", over);
				}
			}
			TC_PRINT("\n");
		}
	}
}

ZTEST(control, test_slugs_healthy)
{
	slugs_case(0);
}

ZTEST(control, test_slugs_h_dry)
{
	slugs_case(1);
}

ZTEST(control, test_slugs_h_wet)
{
	slugs_case(2);
}

ZTEST(control, test_slugs_l_dry)
{
	slugs_case(3);
}

ZTEST(control, test_slugs_l_wet)
{
	slugs_case(4);
}

ZTEST(control, test_slugs_h_flicker)
{
	slugs_case(5);
}

ZTEST(control, test_slugs_l_flicker)
{
	slugs_case(6);
}

/* ---- A fault in each state ---------------------------------------------------- */

static int32_t flow_now_mlh;

static int32_t in_var(int64_t t)
{
	ARG_UNUSED(t);
	return flow_now_mlh;
}

enum stage { AT_BOOT, AT_IDLE, AT_FILL, AT_DRAIN, AT_EMERGENCY, AT_DRY, AT_H_CHECK, STAGES };

static const char *const stage_names[STAGES] = {"boot", "idle", "fill", "drain", "emergency",
						"dry", "H check"};

static bool stage_reached(const struct ctl *c, const struct plant *pl, enum stage g)
{
	static const enum ctl_state want[STAGES] = {CTL_IDLE, CTL_IDLE, CTL_FILL, CTL_DRAIN,
						    CTL_EMERGENCY, CTL_DRY, CTL_FILL};

	return (c->state == want[g]) && ((g != AT_FILL) || pl->low.stable) &&
	       (c->h_checking == (g == AT_H_CHECK));
}

/* Bring a healthy pump to the stage. Returns the time. */
static int64_t reach(struct plant *pl, struct ctl *c, struct stats *st, enum stage g, bool night)
{
	int64_t t = 0;

	setup(pl, c, st, 40, 1000);
	if (g == AT_BOOT) {
		return 0;
	}
	flow_now_mlh = (g == AT_H_CHECK) ? 1800 : 1000;
	if (g != AT_H_CHECK) {
		run(pl, c, st, in_var, 0, 2 * HOUR_MS, night);
		t = 2 * HOUR_MS;
	}
	if ((g == AT_IDLE) || (g == AT_DRY)) {
		flow_now_mlh = 0;
	}
	pl->dead = (g == AT_EMERGENCY); /* a clog that clears by itself */
	while (!stage_reached(c, pl, g) && (t < 30 * HOUR_MS)) {
		run(pl, c, st, in_var, t, t + CYCLE_MS, night);
		t += CYCLE_MS;
	}
	pl->dead = false;
	zassert_true(stage_reached(c, pl, g), "never reached %s", stage_names[g]);
	return t;
}

static void stages_case(bool night, int32_t eff)
{
	static const int32_t after[] = {200, 1000, 2000};

	eff_pct = eff;
	for (size_t b = 1; b < ARRAY_SIZE(one_broken); b++) {
		TC_PRINT("%-12s %s %d%%:", one_broken[b].name, night ? "night" : "day", eff);
		for (int g = 0; g < STAGES; g++) {
			int64_t worst_ul = 0;

			if (night && ((g == AT_DRY) || (g == AT_H_CHECK))) {
				continue; /* never at night */
			}
			for (size_t k = 0; k < ARRAY_SIZE(after); k++) {
				struct plant pl;
				struct ctl c;
				struct stats st;
				const int64_t t = reach(&pl, &c, &st, g, night);

				rng = 77u + k;
				flow_now_mlh = after[k];
				pl.low_stuck = one_broken[b].low;
				pl.high_stuck = one_broken[b].high;
				run(&pl, &c, &st, in_var, t, t + 12 * HOUR_MS, night);
				zassert_false(st.overflow, "%s at %s, then %d mL/h: overflow",
					      one_broken[b].name, stage_names[g], after[k]);
				worst_ul = MAX(worst_ul, st.v_max_ul);
			}
			TC_PRINT(" %s %lld", stage_names[g], worst_ul / 1000);
		}
		TC_PRINT("\n");
	}
	eff_pct = EFFICIENCY_PCT;
}

ZTEST(control, test_fault_in_each_state)
{
	stages_case(false, 85);
}

ZTEST(control, test_fault_weak_pump)
{
	stages_case(false, 80);
}

ZTEST(control, test_fault_strong_pump)
{
	stages_case(false, 100);
}


ZTEST(control, test_fault_at_night)
{
	params.night_cap_mlh = 800;
	stages_case(true, 85);
}

ZTEST(control, test_fault_night_weak)
{
	params.night_cap_mlh = 800;
	stages_case(true, 80);
}

/*
 * Two broken at once is outside the requirement: record what happens. With the
 * float it must hold, and it does without when the pair still says "water".
 */
ZTEST(control, test_two_broken)
{
	static const struct {
		const char *name;
		enum stuck low, high;
		bool holds;
	} two[] = {{"both wet", STUCK_WET, STUCK_WET, true},
		   {"L dry, H wet", STUCK_DRY, STUCK_WET, false},
		   {"L wet, H dry", STUCK_WET, STUCK_DRY, false},
		   {"both dry", STUCK_DRY, STUCK_DRY, false},
		   {"both flicker", FLICKER, FLICKER, true}};

	for (size_t b = 0; b < ARRAY_SIZE(two); b++) {
		for (int flt = 0; flt < 2; flt++) {
			int64_t worst_ul = 0;
			int64_t over_ms = INT64_MAX; /* earliest overflow */
			bool told = true;

			for (int g = 0; g < STAGES; g++) {
				struct plant pl;
				struct ctl c;
				struct stats st;
				const int64_t t = reach(&pl, &c, &st, g, false);

				rng = 5u;
				pl.float_fitted = (flt == 1);
				flow_now_mlh = 1500;
				pl.low_stuck = two[b].low;
				pl.high_stuck = two[b].high;
				run(&pl, &c, &st, in_var, t, t + 12 * HOUR_MS, false);
				worst_ul = MAX(worst_ul, st.v_max_ul);
				over_ms = st.overflow ? MIN(over_ms, st.t_overflow_ms - t) : over_ms;
				told = told && (st.problems > 0);
			}
			TC_PRINT("%s%s: highest %lld mL, alarm %s", two[b].name,
				 (flt != 0) ? " + float" : "", worst_ul / 1000, told ? "yes" : "NO");
			if (over_ms < INT64_MAX) {
				TC_PRINT(", overflow after %lld min", over_ms / 60000);
			}
			TC_PRINT("\n");
			zassert_true((over_ms == INT64_MAX) || ((flt == 0) && !two[b].holds),
				     "%s: overflow", two[b].name);
		}
	}
}

/* A failed test must not leave its settings to the next one. */
static void before_each(void *fixture)
{
	ARG_UNUSED(fixture);
	ctl_params_default(&params);
	eff_pct = EFFICIENCY_PCT;
	rng = 1u;
}

ZTEST_SUITE(control, NULL, suite_setup, before_each, NULL, NULL);
