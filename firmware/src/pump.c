/*
 * Pump layer: flow (mL/h) -> microstep interval, and the pumped volume
 * counted from the steps the motor really made. Integers only.
 *
 *   microstep interval [ns] = 3.6e9 * v_rev [uL] / (q [mL/h] * usteps_per_rev)
 *   pumped volume     [uL] = microsteps * v_rev [uL] / usteps_per_rev
 */

#include "pump.h"

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/util.h>

#include "hw.h"
#include "params.h"

LOG_MODULE_REGISTER(pump, LOG_LEVEL_INF);

/* ns per hour divided by uL per mL: interval = NS_H_PER_ML * v_rev_ul / (q * U). */
#define NS_PER_HOUR_PER_1000 3600000000ULL

static int32_t target_mlh;        /* flow asked for by the last pump_actuate() */
static int32_t flow_mlh;          /* ramped flow being run */
static uint64_t applied_ns;       /* microstep interval programmed; 0 = stopped */
static int64_t last_pos_usteps;   /* motor position at the previous pump_read() */
static int64_t usteps_total;      /* microsteps since boot */
static int64_t pumped_ul;         /* volume since boot */
static int64_t pumped_rem;        /* remainder of the uL division, so no volume is lost */

int pump_init(void)
{
	int err = motor_hw_init();

	if (err != 0) {
		LOG_ERR("motor init failed (%d)", err);
	} else {
		last_pos_usteps = motor_hw_position();
		err = motor_hw_set_interval_ns(0);
	}
	return err;
}

void pump_read(void)
{
	const int64_t pos = motor_hw_position();
	const int64_t d_usteps = pos - last_pos_usteps;

	last_pos_usteps = pos;
	usteps_total += d_usteps;

	/* Exact division with carry: d * v_rev / U, remainder kept for next time. */
	pumped_rem += d_usteps * (int64_t)g_par.v_rev_ul;
	pumped_ul += pumped_rem / PUMP_USTEPS_PER_REV;
	pumped_rem %= PUMP_USTEPS_PER_REV;
}

/* Microstep interval for a flow; 0 = stop. */
static uint64_t interval_for(int32_t q_mlh)
{
	uint64_t ns = 0;

	if ((q_mlh >= CONFIG_PUMP_STOP_FLOW_MLH) && (g_par.v_rev_ul > 0)) {
		ns = (NS_PER_HOUR_PER_1000 * (uint64_t)g_par.v_rev_ul) /
		     ((uint64_t)q_mlh * (uint64_t)PUMP_USTEPS_PER_REV);
	}
	return ns;
}

/* Worth reprogramming the step timer? Start/stop, or a change above
 * CONFIG_PUMP_MOTOR_UPDATE_PERMILLE. */
static bool speed_changed(uint64_t new_ns, uint64_t old_ns)
{
	bool changed;

	if ((new_ns == 0u) || (old_ns == 0u)) {
		changed = (new_ns != old_ns);
	} else {
		const uint64_t diff = (new_ns > old_ns) ? (new_ns - old_ns) : (old_ns - new_ns);

		changed = (diff * 1000u) > (old_ns * (uint64_t)CONFIG_PUMP_MOTOR_UPDATE_PERMILLE);
	}
	return changed;
}

void pump_actuate(int32_t target, bool fast)
{
	/* Ramp (design.md §6.2: no abrupt sound): mL/h per second -> per cycle,
	 * at least 1 so a slow ramp still arrives. */
	const int32_t rate_mlh_s = fast ? g_par.ramp_fast_mlh_s : g_par.ramp_mlh_s;
	const int32_t step_mlh = MAX(1, (int32_t)DIV_ROUND_CLOSEST(
					     (int64_t)rate_mlh_s * CONFIG_PUMP_CYCLE_MS,
					     MSEC_PER_SEC));

	target_mlh = MAX(target, 0);
	if (flow_mlh < target_mlh) {
		flow_mlh = MIN(flow_mlh + step_mlh, target_mlh);
	} else {
		flow_mlh = MAX(flow_mlh - step_mlh, target_mlh);
	}

	const uint64_t ns = interval_for(flow_mlh);

	if (speed_changed(ns, applied_ns)) {
		const int err = motor_hw_set_interval_ns(ns);

		if (err != 0) {
			LOG_ERR("motor interval %llu ns failed (%d)", ns, err);
		} else {
			applied_ns = ns;
		}
	}
}

int32_t pump_flow_mlh(void)
{
	return flow_mlh;
}

int32_t pump_target_mlh(void)
{
	return target_mlh;
}

int64_t pump_pumped_ul(void)
{
	return pumped_ul;
}

int64_t pump_usteps(void)
{
	return usteps_total;
}

int32_t pump_rpm_centi(void)
{
	/* rpm = q / 60 / v_rev[mL] -> centi-rpm = q * 100 * 1000 / (60 * v_rev[uL]) */
	int32_t rpm_centi = 0;

	if (g_par.v_rev_ul > 0) {
		rpm_centi = (int32_t)DIV_ROUND_CLOSEST((int64_t)flow_mlh * 100000,
						       (int64_t)60 * g_par.v_rev_ul);
	}
	return rpm_centi;
}
