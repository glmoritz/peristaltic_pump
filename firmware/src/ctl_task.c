/*
 * Control thread: one cycle every CONFIG_PUMP_CYCLE_MS (100 ms).
 *
 *   0. WAIT      for the cycle timer (k_timer: drift-free, from the kernel
 *                clock; a late start is counted as an overrun)
 *   1. INPUTS    sample everything the cycle needs, once: level sensors,
 *                motor position, wall clock, button, requests from other
 *                threads
 *   2. COMPUTE   pure decisions from the inputs: level controller, mode
 *                (automatic / manual / calibration), alarm
 *   3. ACTUATE   apply them: motor flow, buzzer
 *   4. PUBLISH   short functions after the control work: status snapshot,
 *                edge events, persistence requests; then feed the watchdog
 *
 * Nothing here blocks: no flash, no network, no mutex (only a spinlock
 * around struct copies) and K_NO_WAIT queue puts. Time inside the cycle is
 * the cycle clock (cycle count x period), not a fresh uptime read, so every
 * decision of one cycle sees the same instant.
 */

#include "ctl_task.h"

#include <errno.h>

#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/util.h>
#include <zephyr/task_wdt/task_wdt.h>

#include "app.h"
#include "control.h"
#include "level.h"
#include "params.h"
#include "persist.h"
#include "pump.h"
#include "timesync.h"

LOG_MODULE_REGISTER(ctl_task, LOG_LEVEL_INF);

/* The control thread must preempt every other application thread. */
BUILD_ASSERT(CONFIG_PUMP_CONTROL_PRIO < CONFIG_PUMP_NET_PRIO,
	     "the control thread must have a higher priority than the network");
BUILD_ASSERT(CONFIG_PUMP_NET_PRIO < CONFIG_PUMP_STORE_PRIO,
	     "flash writes must run below the network thread");

#define CYCLE_MS CONFIG_PUMP_CYCLE_MS

/* ---- Hardware owned by this thread ------------------------------------- */

#define USER_NODE DT_PATH(zephyr_user)
#if DT_NODE_HAS_PROP(USER_NODE, buzzer_gpios)
#define HAVE_BUZZER 1
static const struct gpio_dt_spec buzzer = GPIO_DT_SPEC_GET(USER_NODE, buzzer_gpios);
#endif
#if DT_NODE_HAS_PROP(USER_NODE, button_gpios)
#define HAVE_BUTTON 1
static const struct gpio_dt_spec button = GPIO_DT_SPEC_GET(USER_NODE, button_gpios);
#endif

/* ---- Requests from other threads ---------------------------------------- */

/* Written by app_*() under `req_lock`, taken (and cleared) once per cycle. */
struct requests {
	bool manual_set;            /* start a manual run ... */
	int32_t manual_q_mlh;       /* ... at this flow ... */
	uint32_t manual_s;          /* ... for this long */
	bool to_auto;               /* stop a manual run or a calibration */
	int32_t calib_revs;         /* > 0: start a calibration run of this many revs */
	uint32_t test_alarm_s;      /* > 0: beep for this long */
	bool hose_reset;            /* the hose was replaced */
	bool save;                  /* store q̂ and the counters now */
	bool sensor_check;          /* check the H sensor again */
	bool ac_set;                /* news about the AC ... */
	enum ctl_ac ac;             /* ... which is in this state */
};

static struct k_spinlock req_lock;
static struct requests pending;

/* ---- Cycle data ------------------------------------------------------------ */

/* 1. INPUTS: everything sampled at the start of a cycle. */
struct cycle_in {
	int64_t now_ms;             /* cycle clock */
	bool low_raw;               /* L sensor as read */
	bool high_raw;              /* H sensor as read */
	bool low_is_wet;            /* L sensor, debounced */
	bool high_is_wet;           /* H sensor, debounced */
	bool float_is_wet;          /* overflow float, debounced; false when not fitted */
	enum ctl_ac ac;             /* AC state, UNKNOWN when expired */
	int64_t pumped_ul;          /* volume moved since boot */
	int64_t usteps;             /* motor microsteps since boot */
	bool night_active;          /* night cap window (schedule or "quiet") */
	bool button_down;           /* the button is pressed */
	struct requests req;        /* taken from the other threads */
};

/* Operating mode, decided in COMPUTE. */
enum mode {
	MODE_AUTO,        /* the level controller drives the pump */
	MODE_MANUAL,      /* fixed flow for a while (purge, test) */
	MODE_CALIB_RUN,   /* calibration: turn N revolutions */
	MODE_CALIB_STOP,  /* calibration: hold at 0 until the motor stopped */
};

/* 2. COMPUTE: the decisions of a cycle. */
struct cycle_out {
	struct ctl_out ctl;         /* what the level controller asks for */
	uint32_t ctl_events;        /* CTL_EV_* raised this cycle */
	enum mode mode;             /* who drives the pump this cycle */
	int32_t flow_target_mlh;    /* flow to ramp towards */
	bool fast_ramp;             /* use the fast ramp */
	bool alarm;                 /* problem or sensor fault */
	bool muted;                 /* alarm silenced by the button */
	bool buzzer_on;             /* buzzer output this cycle */
	bool hose_worn;             /* hose past its life */
	bool open_portal;           /* long press: reboot into the Wi-Fi portal */
};

/* ---- State kept from one cycle to the next ------------------------------------ */

static struct ctl ctl;                    /* the level controller */
static int64_t cycle_clock_ms;            /* cycle count x period */
static uint32_t cycle_overruns;           /* cycles that started late */
static int wdt_channel = -1;              /* task watchdog channel, -1 = none */

static int32_t manual_q_mlh;              /* MODE_MANUAL flow */
static int64_t manual_until_ms;           /* MODE_MANUAL end, cycle clock */
static enum mode mode = MODE_AUTO;        /* mode of the previous cycle */

static int32_t calib_target_revs;         /* revolutions to turn */
static int64_t calib_start_usteps;        /* motor position at the start */
static int64_t calib_started_ms;          /* cycle clock at the start */
static int64_t calib_done_usteps;         /* microsteps of the last finished run */

static int64_t test_alarm_until_ms;       /* alarm test end, cycle clock */
static int64_t mute_until_ms;             /* alarm muted until, cycle clock */
static int64_t button_down_since_ms = -1; /* -1 = released */

static int64_t total_at_boot_ul;          /* lifetime volume stored at boot */
static int64_t hose_offset_usteps;        /* hose microsteps = offset + since boot */
static enum ctl_ac ac_state;              /* last AC state told by HA */
static int64_t ac_told_ms;                /* when, cycle clock */

static uint32_t n_boosts;                 /* since boot */
static uint32_t n_emergencies;            /* since boot */

static bool qhat_dirty;                   /* q̂ changed since the last save */
static int64_t last_qhat_save_ms;         /* cycle clock */
static int64_t last_totals_save_ms;       /* cycle clock */

/* Last values published as events: only edges are posted. */
struct published {
	bool valid;
	bool low, high, problem, sensor_fault, hose_worn, manual, night, overflow, ac_dry;
	enum ctl_state state;
};
static struct published last_pub;

/* Snapshot and event queue for the observers (app.h). */
static struct k_spinlock status_lock;
static struct app_status status;
K_MSGQ_DEFINE(event_q, sizeof(struct app_event), CONFIG_PUMP_EVENT_QUEUE_LEN, 1);
static uint32_t events_dropped;

K_TIMER_DEFINE(cycle_timer, NULL, NULL);

/* =========================================================================
 * 0. WAIT
 * ========================================================================= */

/* Block until the next period; advance the cycle clock by the periods that
 * actually elapsed (more than one = this cycle started late). */
static void cycle_wait(void)
{
	const uint32_t periods = k_timer_status_sync(&cycle_timer);

	if (periods > 1u) {
		cycle_overruns += periods - 1u;
	}
	cycle_clock_ms += (int64_t)periods * CYCLE_MS;
}

/* =========================================================================
 * 1. INPUTS
 * ========================================================================= */

static bool night_window_now(void)
{
	int32_t now_ch = 0;
	bool night = (g_par.quiet != 0);

	if (!night && (g_par.night_sched != 0) && timesync_local_ch(g_par.tz_ch, &now_ch)) {
		night = timesync_in_window(now_ch, g_par.night_start_ch, g_par.night_end_ch);
	}
	return night;
}

static void read_inputs(struct cycle_in *in)
{
	in->now_ms = cycle_clock_ms;

	/* Level sensors: raw sample, then the debounce. */
	level_sample(in->now_ms);
	in->low_raw = level_low_raw();
	in->high_raw = level_high_raw();
	in->low_is_wet = level_low_wet();
	in->high_is_wet = level_high_wet();

	in->float_is_wet = (g_par.float_fitted != 0) && level_float_wet();

	/* Motor: microsteps made -> pumped volume. */
	pump_read();
	in->pumped_ul = pump_pumped_ul();
	in->usteps = pump_usteps();

	/* Wall clock (set by NTP from the network thread; never blocks). */
	in->night_active = night_window_now();

#ifdef HAVE_BUTTON
	in->button_down = (gpio_pin_get_dt(&button) > 0);
#else
	in->button_down = false;
#endif

	/* Requests from the shell / MQTT, taken in one copy. */
	K_SPINLOCK(&req_lock) {
		in->req = pending;
		pending = (struct requests){0};
	}

	/* The AC hint: forgotten when HA stops repeating it. */
	if (in->req.ac_set) {
		ac_state = in->req.ac;
		ac_told_ms = in->now_ms;
	} else if (in->now_ms - ac_told_ms >= (int64_t)CONFIG_PUMP_AC_HINT_EXPIRE_S * MSEC_PER_SEC) {
		ac_state = CTL_AC_UNKNOWN;
	} else {
		/* still fresh */
	}
	in->ac = ac_state;
}

/* =========================================================================
 * 2. COMPUTE
 * ========================================================================= */

/* Apply the requests to the mode state (manual, calibration, tests). */
static void take_requests(const struct cycle_in *in)
{
	const struct requests *r = &in->req;

	if (r->to_auto && (mode != MODE_AUTO)) {
		LOG_INF("automatic control%s",
			(mode == MODE_CALIB_RUN) || (mode == MODE_CALIB_STOP)
				? " (calibration aborted)" : "");
		mode = MODE_AUTO;
	}
	if (r->sensor_check) {
		ctl_sensor_check(&ctl);
	}
	if (r->manual_set) {
		manual_q_mlh = r->manual_q_mlh;
		manual_until_ms = in->now_ms + ((int64_t)r->manual_s * MSEC_PER_SEC);
		mode = MODE_MANUAL;
	}
	if (r->calib_revs > 0) {
		calib_target_revs = r->calib_revs;
		calib_start_usteps = in->usteps;
		calib_started_ms = in->now_ms;
		mode = MODE_CALIB_RUN;
		LOG_INF("calibration: %d revolutions at %d mL/h", calib_target_revs,
			CONFIG_PUMP_CALIB_FLOW_MLH);
	}
	if (r->test_alarm_s > 0u) {
		test_alarm_until_ms = in->now_ms + ((int64_t)r->test_alarm_s * MSEC_PER_SEC);
	}
}

/*
 * Who drives the pump this cycle. The level controller always runs (it keeps
 * watching the sensors); an emergency, the overflow float or a level that may
 * be near the lid overrides manual runs and calibration.
 */
static void select_mode(const struct cycle_in *in, struct cycle_out *out)
{
	const int64_t calib_usteps = in->usteps - calib_start_usteps;
	const int64_t calib_goal_usteps = (int64_t)calib_target_revs * PUMP_USTEPS_PER_REV;

	if ((mode != MODE_AUTO) && out->ctl.must_pump) {
		LOG_WRN("high water: manual run / calibration cancelled");
		mode = MODE_AUTO;
	}
	switch (mode) {
	case MODE_MANUAL:
		if (in->now_ms >= manual_until_ms) {
			mode = MODE_AUTO;
		}
		break;
	case MODE_CALIB_RUN:
		if (in->now_ms - calib_started_ms > (int64_t)CONFIG_PUMP_CALIB_MAX_S * MSEC_PER_SEC) {
			LOG_WRN("calibration aborted (timeout)");
			mode = MODE_AUTO;
		} else if (calib_usteps >= calib_goal_usteps) {
			mode = MODE_CALIB_STOP;
		} else {
			/* still turning */
		}
		break;
	case MODE_CALIB_STOP:
		if (pump_flow_mlh() == 0) {
			calib_done_usteps = calib_usteps;
			mode = MODE_AUTO;
			LOG_INF("calibration done: %lld microsteps (%lld.%02lld rev). Measure the "
				"water and send CalibrateMl <mL>", calib_done_usteps,
				calib_done_usteps / PUMP_USTEPS_PER_REV,
				(calib_done_usteps % PUMP_USTEPS_PER_REV) * 100 / PUMP_USTEPS_PER_REV);
		}
		break;
	case MODE_AUTO:
	default:
		break;
	}

	out->mode = mode;
	switch (mode) {
	case MODE_MANUAL:
		out->flow_target_mlh = manual_q_mlh;
		out->fast_ramp = false;
		break;
	case MODE_CALIB_RUN:
		out->flow_target_mlh = CONFIG_PUMP_CALIB_FLOW_MLH;
		out->fast_ramp = false;
		break;
	case MODE_CALIB_STOP:
		out->flow_target_mlh = 0;
		out->fast_ramp = true; /* stop quickly: the cup is under the outlet */
		break;
	case MODE_AUTO:
	default:
		out->flow_target_mlh = out->ctl.flow_cmd_mlh;
		out->fast_ramp = out->ctl.fast_ramp;
		break;
	}
}

/*
 * Alarm and button. A short press silences the alarm for CONFIG_PUMP_MUTE_S;
 * holding it CONFIG_PUMP_PORTAL_PRESS_MS asks for the Wi-Fi portal. The
 * buzzer beeps CONFIG_PUMP_ALARM_BEEP_MS every CONFIG_PUMP_ALARM_PERIOD_MS
 * while alarmed and not muted, chirps once when a long press is armed, and
 * beeps 200/200 ms during an alarm test.
 */
static void compute_alarm(const struct cycle_in *in, struct cycle_out *out)
{
	bool chirp = false;

	out->alarm = ctl.problem || ctl.sensor_fault || ctl.overflow;
	if (!out->alarm) {
		mute_until_ms = 0;
	}

	if (in->button_down && (button_down_since_ms < 0)) {
		button_down_since_ms = in->now_ms;
	} else if (!in->button_down && (button_down_since_ms >= 0)) {
		const int64_t held_ms = in->now_ms - button_down_since_ms;

		button_down_since_ms = -1;
		if (held_ms >= CONFIG_PUMP_PORTAL_PRESS_MS) {
			out->open_portal = true;
		} else if (out->alarm) {
			mute_until_ms = in->now_ms + ((int64_t)CONFIG_PUMP_MUTE_S * MSEC_PER_SEC);
			LOG_WRN("alarm silenced (button)");
		} else {
			/* a press with nothing to silence */
		}
	} else {
		/* no change */
	}
	if (button_down_since_ms >= 0) {
		const int64_t held_ms = in->now_ms - button_down_since_ms;

		chirp = (held_ms >= CONFIG_PUMP_PORTAL_PRESS_MS) &&
			(held_ms < CONFIG_PUMP_PORTAL_PRESS_MS + CONFIG_PUMP_ALARM_BEEP_MS);
	}

	out->muted = out->alarm && (in->now_ms < mute_until_ms);

	const bool alarm_beep = out->alarm && !out->muted &&
				((in->now_ms % CONFIG_PUMP_ALARM_PERIOD_MS) < CONFIG_PUMP_ALARM_BEEP_MS);
	const bool test_beep = (in->now_ms < test_alarm_until_ms) &&
			       ((in->now_ms % (2 * CONFIG_PUMP_ALARM_BEEP_MS)) <
				CONFIG_PUMP_ALARM_BEEP_MS);

	out->buzzer_on = chirp || alarm_beep || test_beep;
}

static void compute(const struct cycle_in *in, struct cycle_out *out)
{
	*out = (struct cycle_out){0};

	/* Level controller: always runs, so it never loses track of the level. */
	const struct ctl_in ci = {
		.now_ms = in->now_ms,
		.low_is_wet = in->low_is_wet,
		.high_is_wet = in->high_is_wet,
		.pumped_ul = in->pumped_ul,
		.night_active = in->night_active,
		.float_is_wet = in->float_is_wet,
		.ac = in->ac,
	};

	ctl_step(&ctl, &ci, &out->ctl);
	out->ctl_events = ctl.events;
	ctl.events = 0u;

	/* Mode: requests, then who drives the pump. */
	take_requests(in);
	select_mode(in, out);
	if (out->mode != MODE_AUTO) {
		ctl_invalidate(&ctl); /* water moved by hand is not inflow */
	}

	/* Hose wear. */
	const int64_t hose_usteps = hose_offset_usteps + in->usteps;

	out->hose_worn = (g_par.hose_life_revs > 0) &&
			 (hose_usteps >= (int64_t)g_par.hose_life_revs * PUMP_USTEPS_PER_REV);

	compute_alarm(in, out);
}

/* =========================================================================
 * 3. ACTUATE
 * ========================================================================= */

static void actuate(const struct cycle_out *out)
{
	pump_actuate(out->flow_target_mlh, out->fast_ramp);

#ifdef HAVE_BUZZER
	(void)gpio_pin_set_dt(&buzzer, out->buzzer_on ? 1 : 0);
#endif
}

/* =========================================================================
 * 4. PUBLISH (after the control work; short, non-blocking)
 * ========================================================================= */

static void log_ctl_events(uint32_t ev, const struct cycle_out *out)
{
	if ((ev & CTL_EV_MEASURED) != 0u) {
		LOG_INF("inflow measured %d mL/h -> q_hat %d mL/h (#%u)",
			(int)fix16_to_int(ctl.last_meas_mlh), ctl_q_hat_mlh(&ctl),
			ctl.n_measurements);
	}
	if ((ev & CTL_EV_BOOST) != 0u) {
		LOG_WRN("level high for long: q_hat raised to %d mL/h", ctl_q_hat_mlh(&ctl));
	}
	if ((ev & CTL_EV_STATE) != 0u) {
		LOG_INF("state %s, flow %d mL/h (q_hat %d)", ctl_state_name(ctl.state),
			out->ctl.flow_cmd_mlh, ctl_q_hat_mlh(&ctl));
	}
	if ((ev & CTL_EV_EMERGENCY) != 0u) {
		LOG_WRN("EMERGENCY: full speed until the low sensor is dry");
	}
	if ((ev & CTL_EV_PROBLEM_ON) != 0u) {
		LOG_ERR("PROBLEM: %s, sensor fault: %s",
			ctl.overflow ? "overflow float up"
				     : (ctl.problem ? "pump cannot clear the high level" : "none"),
			ctl_fault_name(ctl.fault));
	}
	if ((ev & CTL_EV_PROBLEM_OFF) != 0u) {
		LOG_INF("problem cleared");
	}
}

static void post_event(enum app_event_type type, bool changed, uint8_t value)
{
	if (changed || !last_pub.valid) {
		const struct app_event ev = {.type = (uint8_t)type, .value = value};

		if (k_msgq_put(&event_q, &ev, K_NO_WAIT) != 0) {
			events_dropped++; /* nobody drains it: the network is down */
		}
	}
}

/* Edges for the observers, in the order they happened. */
static void publish_events(const struct cycle_in *in, const struct cycle_out *out)
{
	const bool manual = (out->mode != MODE_AUTO);

	post_event(APP_EV_LOW, in->low_is_wet != last_pub.low, in->low_is_wet);
	post_event(APP_EV_HIGH, in->high_is_wet != last_pub.high, in->high_is_wet);
	post_event(APP_EV_STATE, ctl.state != last_pub.state, (uint8_t)ctl.state);
	post_event(APP_EV_PROBLEM, ctl.problem != last_pub.problem, ctl.problem);
	post_event(APP_EV_SENSOR_FAULT, ctl.sensor_fault != last_pub.sensor_fault,
		   ctl.sensor_fault);
	post_event(APP_EV_HOSE_WORN, out->hose_worn != last_pub.hose_worn, out->hose_worn);
	post_event(APP_EV_MANUAL, manual != last_pub.manual, manual);
	post_event(APP_EV_NIGHT, in->night_active != last_pub.night, in->night_active);
	post_event(APP_EV_OVERFLOW, ctl.overflow != last_pub.overflow, ctl.overflow);
	post_event(APP_EV_AC_DRY, ctl.ac_dry != last_pub.ac_dry, ctl.ac_dry);

	last_pub = (struct published){
		.valid = true,
		.low = in->low_is_wet,
		.high = in->high_is_wet,
		.problem = ctl.problem,
		.sensor_fault = ctl.sensor_fault,
		.hose_worn = out->hose_worn,
		.manual = manual,
		.night = in->night_active,
		.overflow = ctl.overflow,
		.ac_dry = ctl.ac_dry,
		.state = ctl.state,
	};
}

static void publish_status(const struct cycle_in *in, const struct cycle_out *out)
{
	const bool manual = (out->mode != MODE_AUTO);
	const struct app_status s = {
		.state = ctl.state,
		.low_wet = in->low_is_wet,
		.high_wet = in->high_is_wet,
		.low_raw = in->low_raw,
		.high_raw = in->high_raw,
		.q_hat_mlh = ctl_q_hat_mlh(&ctl),
		.last_meas_mlh = (int32_t)fix16_to_int(ctl.last_meas_mlh),
		.n_measurements = ctl.n_measurements,
		.flow_target_mlh = pump_target_mlh(),
		.flow_mlh = pump_flow_mlh(),
		.rpm_centi = pump_rpm_centi(),
		.total_ul = total_at_boot_ul + in->pumped_ul,
		.hose_usteps = hose_offset_usteps + in->usteps,
		.problem = ctl.problem,
		.sensor_fault = ctl.sensor_fault,
		.fault = ctl.fault,
		.overflow = ctl.overflow,
		.float_wet = in->float_is_wet,
		.ac_dry = ctl.ac_dry,
		.ac = in->ac,
		.hose_worn = out->hose_worn,
		.manual = manual,
		.manual_q_mlh = manual ? out->flow_target_mlh : 0,
		.manual_left_s = (out->mode == MODE_MANUAL)
					 ? (uint32_t)((manual_until_ms - in->now_ms) / MSEC_PER_SEC)
					 : 0u,
		.night = in->night_active,
		.muted = out->muted,
		.calibrating = (out->mode == MODE_CALIB_RUN) || (out->mode == MODE_CALIB_STOP),
		.calib_usteps = calib_done_usteps,
		.n_boosts = n_boosts,
		.n_emergencies = n_emergencies,
		.events_dropped = events_dropped,
		.cycle_overruns = cycle_overruns,
	};

	K_SPINLOCK(&status_lock) {
		status = s;
	}
}

/* Hand storage and reboots to the storage queue (never blocks here). */
static void publish_persistence(const struct cycle_in *in, const struct cycle_out *out)
{
	const int64_t now = in->now_ms;
	bool save = in->req.save;

	if (in->req.hose_reset) {
		hose_offset_usteps = -in->usteps;
		save = true;
		LOG_INF("hose replaced: revolution counter reset");
	}
	if ((out->ctl_events & CTL_EV_QHAT_CHANGED) != 0u) {
		qhat_dirty = true;
	}
	if (save ||
	    (qhat_dirty && (now - last_qhat_save_ms >=
			    (int64_t)CONFIG_PUMP_QHAT_SAVE_MIN_S * MSEC_PER_SEC)) ||
	    (now - last_totals_save_ms >= (int64_t)CONFIG_PUMP_TOTALS_SAVE_S * MSEC_PER_SEC)) {
		persist_request_save(); /* reads the snapshot just published */
		qhat_dirty = false;
		last_qhat_save_ms = now;
		last_totals_save_ms = now;
	}
	if (out->open_portal) {
		persist_request_restart(true);
	}
}

static void publish(const struct cycle_in *in, const struct cycle_out *out)
{
	if ((out->ctl_events & CTL_EV_BOOST) != 0u) {
		n_boosts++;
	}
	if ((out->ctl_events & CTL_EV_EMERGENCY) != 0u) {
		n_emergencies++;
	}
	log_ctl_events(out->ctl_events, out);
	publish_status(in, out);       /* first: persistence reads it */
	publish_events(in, out);
	publish_persistence(in, out);
}

/* =========================================================================
 * The thread
 * ========================================================================= */

static void control_thread(void *a, void *b, void *c)
{
	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);

	struct cycle_in in;   /* 1. this cycle's inputs */
	struct cycle_out out; /* 2. this cycle's decisions */

	k_timer_start(&cycle_timer, K_MSEC(CYCLE_MS), K_MSEC(CYCLE_MS));

	for (;;) {
		cycle_wait();           /* 0. */
		read_inputs(&in);       /* 1. */
		compute(&in, &out);     /* 2. */
		actuate(&out);          /* 3. */
		publish(&in, &out);     /* 4. */

		if (wdt_channel >= 0) {
			(void)task_wdt_feed(wdt_channel);
		}
	}
}

K_THREAD_DEFINE(ctl_tid, CONFIG_PUMP_CONTROL_STACK_SIZE, control_thread, NULL, NULL, NULL,
		CONFIG_PUMP_CONTROL_PRIO, 0, SYS_FOREVER_MS);

/* =========================================================================
 * Initialisation (called by main) and the observers' API
 * ========================================================================= */

static void watchdog_init(void)
{
	const struct device *hw = DEVICE_DT_GET_OR_NULL(DT_ALIAS(watchdog0));

	if ((hw != NULL) && !device_is_ready(hw)) {
		hw = NULL;
	}
	if (task_wdt_init(hw) != 0) {
		LOG_ERR("task watchdog init failed");
	} else {
		/* No callback: a stuck control loop resets the chip. */
		wdt_channel = task_wdt_add(CONFIG_PUMP_WDT_TIMEOUT_MS, NULL, NULL);
		LOG_INF("control watchdog %d ms%s", CONFIG_PUMP_WDT_TIMEOUT_MS,
			(hw != NULL) ? ", hardware fallback" : "");
	}
}

int ctl_task_init(void)
{
	int err = level_init();

	if (err != 0) {
		LOG_ERR("level sensors init failed (%d)", err);
	}
	err = pump_init();
	if (err != 0) {
		LOG_ERR("pump init failed (%d)", err);
	}
#ifdef HAVE_BUZZER
	if (gpio_is_ready_dt(&buzzer)) {
		(void)gpio_pin_configure_dt(&buzzer, GPIO_OUTPUT_INACTIVE);
	}
#endif
#ifdef HAVE_BUTTON
	if (gpio_is_ready_dt(&button)) {
		(void)gpio_pin_configure_dt(&button, GPIO_INPUT);
	}
#endif

	total_at_boot_ul = g_state.total_ul;
	hose_offset_usteps = g_state.hose_usteps;
	ctl_init(&ctl, &g_par.ctl, g_state.q_hat_mlh);
	watchdog_init();
	return err;
}

void ctl_task_start(void)
{
	k_thread_start(ctl_tid);
}

void app_get_status(struct app_status *st)
{
	K_SPINLOCK(&status_lock) {
		*st = status;
	}
}

int app_event_get(struct app_event *ev)
{
	return k_msgq_get(&event_q, ev, K_NO_WAIT);
}

void app_events_purge(void)
{
	k_msgq_purge(&event_q);
}

void app_manual(int32_t q_mlh, uint32_t seconds)
{
	const uint32_t s = ((seconds == 0u) || (seconds > CONFIG_PUMP_MANUAL_MAX_S))
				   ? CONFIG_PUMP_MANUAL_MAX_S : seconds;

	K_SPINLOCK(&req_lock) {
		pending.manual_set = true;
		pending.manual_q_mlh = MAX(q_mlh, 0);
		pending.manual_s = s;
		pending.calib_revs = 0;
	}
}

void app_auto(void)
{
	K_SPINLOCK(&req_lock) {
		pending.to_auto = true;
		pending.manual_set = false;
		pending.calib_revs = 0;
	}
}

int app_calibrate(int32_t revs)
{
	int rc = -EINVAL;

	if ((revs >= 1) && (revs <= 500)) {
		K_SPINLOCK(&req_lock) {
			pending.calib_revs = revs;
			pending.manual_set = false;
		}
		rc = 0;
	}
	return rc;
}

int app_calibrate_collected(int32_t collected_ul, int32_t *v_rev_ul_out)
{
	struct app_status st;
	int rc = -EAGAIN;

	app_get_status(&st);
	/* Need a finished run of at least half a revolution. */
	if (!st.calibrating && (st.calib_usteps >= PUMP_USTEPS_PER_REV / 2) &&
	    (collected_ul > 0)) {
		/* v_rev [uL] = collected [uL] * usteps_per_rev / usteps turned */
		const int64_t v = DIV_ROUND_CLOSEST((int64_t)collected_ul * PUMP_USTEPS_PER_REV,
						    st.calib_usteps);
		char text[32];

		snprintk(text, sizeof(text), "%lld.%03lld", v / 1000, v % 1000);
		rc = params_set("v_rev_ml", text);
		if (rc == 0) {
			*v_rev_ul_out = (int32_t)v;
			LOG_INF("calibrated: v_rev = %s mL", text);
		}
	}
	return rc;
}

void app_ac_state(enum ctl_ac ac)
{
	K_SPINLOCK(&req_lock) {
		pending.ac_set = true;
		pending.ac = ac;
	}
}

void app_sensor_check(void)
{
	K_SPINLOCK(&req_lock) {
		pending.sensor_check = true;
	}
}

void app_test_alarm(uint32_t seconds)
{
	K_SPINLOCK(&req_lock) {
		pending.test_alarm_s = MIN(MAX(seconds, 1u), (uint32_t)CONFIG_PUMP_TEST_ALARM_MAX_S);
	}
}

void app_hose_replaced(void)
{
	K_SPINLOCK(&req_lock) {
		pending.hose_reset = true;
	}
}

void app_save(void)
{
	K_SPINLOCK(&req_lock) {
		pending.save = true;
	}
}

void app_restart(bool portal)
{
	persist_request_restart(portal);
}
