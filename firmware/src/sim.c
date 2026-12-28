/*
 * Simulated hardware for native_sim: the reservoir of design.md §4.7 and a
 * motor whose real displacement is CONFIG_PUMP_SIM_EFFICIENCY_PCT of what
 * the firmware believes (V_rev not yet calibrated). Integers only: volumes
 * in uL, every division carries its remainder so nothing drifts.
 *
 * Implements the hw.h backends, so the rest of the firmware is unchanged.
 */

#include "sim.h"

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/util.h>

#include "hw.h"
#include "params.h"
#include "pump.h"

LOG_MODULE_REGISTER(sim, LOG_LEVEL_INF);

/* Reservoir levels, uL above the inside floor (Kconfig "Simulated reservoir"). */
#define V_L_TRIP_UL ((int64_t)CONFIG_PUMP_SIM_V_BELOW_L_ML * 1000)
#define V_H_TRIP_UL (V_L_TRIP_UL + ((int64_t)CONFIG_PUMP_SIM_V_LH_ML * 1000))
#define V_LID_UL    (V_H_TRIP_UL + ((int64_t)CONFIG_PUMP_SIM_V_ABOVE_H_ML * 1000))
#define V_FLOAT_UL  (V_LID_UL - ((int64_t)CONFIG_PUMP_SIM_V_ABOVE_FLOAT_ML * 1000))
#define V_AIR_UL    ((int64_t)CONFIG_PUMP_SIM_V_AIR_ML * 1000)
#define HYST_UL     ((int64_t)CONFIG_PUMP_SIM_SENSOR_HYST_ML * 1000)

#define NS_PER_MS   1000000LL /* unit fact */

static struct k_spinlock lock;
static int64_t volume_ul = (int64_t)CONFIG_PUMP_SIM_V_START_ML * 1000; /* water now */
static int32_t inflow_mlh = CONFIG_PUMP_SIM_INFLOW_START_MLH; /* condensate inflow */
static bool dead;
static uint64_t interval_ns;        /* 0 = motor stopped */
static int64_t position_usteps;
static int64_t step_rem_ns;         /* time not yet turned into a whole step */
static int64_t in_rem;              /* inflow remainder (mL/h x ms, /3600) */
static int64_t out_rem;             /* outflow remainder */
static int64_t last_ms = -1;
static bool l_raw, h_raw, f_raw;
static int32_t stuck[3];             /* L, H, float: 0 works, 1 stuck dry, 2 stuck wet */
static bool overflowed, air;

/* Advance the model to now. Caller holds the lock. */
static void advance(void)
{
	const int64_t now = k_uptime_get();

	if (last_ms < 0) {
		last_ms = now;
	}
	const int64_t dt_ms = now - last_ms;

	last_ms = now;

	/* Motor steps in dt. */
	int64_t d_usteps = 0;

	if (interval_ns > 0u) {
		step_rem_ns += dt_ms * NS_PER_MS;
		d_usteps = step_rem_ns / (int64_t)interval_ns;
		step_rem_ns %= (int64_t)interval_ns;
	}
	position_usteps += d_usteps;

	/* Water really moved: steps * v_rev * efficiency. */
	int64_t out_ul = 0;

	if (!dead && (volume_ul > 0)) {
		out_rem += d_usteps * g_par.v_rev_ul * CONFIG_PUMP_SIM_EFFICIENCY_PCT;
		out_ul = out_rem / (PUMP_USTEPS_PER_REV * 100);
		out_rem %= (PUMP_USTEPS_PER_REV * 100);
	}

	/* Inflow: mL/h * ms / 3600 = uL. */
	in_rem += (int64_t)inflow_mlh * dt_ms;
	const int64_t in_ul = in_rem / 3600;

	in_rem %= 3600;

	volume_ul = MAX(volume_ul + in_ul - out_ul, 0);

	const bool now_air = (volume_ul < V_AIR_UL) && (interval_ns > 0u);
	const bool now_over = volume_ul > V_LID_UL;

	if (now_air && !air) {
		LOG_WRN("SIM: pickup drawing air (%lld mL)", volume_ul / 1000);
	}
	if (now_over && !overflowed) {
		LOG_ERR("SIM: OVERFLOW (%lld mL)", volume_ul / 1000);
	}
	air = now_air;
	overflowed = now_over;

	/* Sensors with hysteresis around their trip line. */
	if (!l_raw && (volume_ul > V_L_TRIP_UL + HYST_UL)) {
		l_raw = true;
	} else if (l_raw && (volume_ul < V_L_TRIP_UL - HYST_UL)) {
		l_raw = false;
	} else {
		/* no change */
	}
	if (!h_raw && (volume_ul > V_H_TRIP_UL + HYST_UL)) {
		h_raw = true;
	} else if (h_raw && (volume_ul < V_H_TRIP_UL - HYST_UL)) {
		h_raw = false;
	} else {
		/* no change */
	}
	if (!f_raw && (volume_ul > V_FLOAT_UL + HYST_UL)) {
		f_raw = true;
	} else if (f_raw && (volume_ul < V_FLOAT_UL - HYST_UL)) {
		f_raw = false;
	} else {
		/* no change */
	}
}

static bool reading(bool works, int32_t how)
{
	return (how == 0) ? works : (how == 2);
}

int motor_hw_init(void)
{
	return 0;
}

int motor_hw_set_interval_ns(uint64_t ns)
{
	K_SPINLOCK(&lock) {
		advance();
		interval_ns = ns;
	}
	return 0;
}

int64_t motor_hw_position(void)
{
	int64_t pos = 0;

	K_SPINLOCK(&lock) {
		advance();
		pos = position_usteps;
	}
	return pos;
}

int level_hw_init(void)
{
	K_SPINLOCK(&lock) {
		l_raw = volume_ul > V_L_TRIP_UL;
		h_raw = volume_ul > V_H_TRIP_UL;
		f_raw = volume_ul > V_FLOAT_UL;
	}
	LOG_INF("SIM: reservoir %lld mL, inflow %d mL/h, pump efficiency %d %%",
		volume_ul / 1000, inflow_mlh, CONFIG_PUMP_SIM_EFFICIENCY_PCT);
	return 0;
}

void level_hw_read(bool *low_wet, bool *high_wet, bool *float_wet)
{
	K_SPINLOCK(&lock) {
		advance();
		*low_wet = reading(l_raw, stuck[0]);
		*high_wet = reading(h_raw, stuck[1]);
		*float_wet = reading(f_raw, stuck[2]);
	}
}

void sim_set_inflow(int32_t mlh)
{
	K_SPINLOCK(&lock) {
		advance();
		inflow_mlh = MAX(mlh, 0);
	}
}

void sim_set_dead(bool d)
{
	K_SPINLOCK(&lock) {
		advance();
		dead = d;
	}
}

void sim_set_volume(int32_t ml)
{
	K_SPINLOCK(&lock) {
		advance();
		volume_ul = (int64_t)MAX(ml, 0) * 1000;
	}
}

void sim_set_stuck(int32_t low, int32_t high, int32_t flt)
{
	K_SPINLOCK(&lock) {
		stuck[0] = low;
		stuck[1] = high;
		stuck[2] = flt;
	}
}

void sim_get_status(struct sim_status *st)
{
	K_SPINLOCK(&lock) {
		advance();
		int32_t real_mlh = 0;

		if (!dead && (interval_ns > 0u)) {
			/* q = 3.6e9 * v_rev / (interval * U), times efficiency. */
			real_mlh = (int32_t)((3600000000LL * g_par.v_rev_ul *
					      CONFIG_PUMP_SIM_EFFICIENCY_PCT) /
					     ((int64_t)interval_ns * PUMP_USTEPS_PER_REV * 100));
		}
		*st = (struct sim_status){
			.volume_ul = volume_ul,
			.inflow_mlh = inflow_mlh,
			.real_outflow_mlh = real_mlh,
			.dead = dead,
			.overflowed = overflowed,
			.air = air,
			.stuck = {stuck[0], stuck[1], stuck[2]},
		};
	}
}
