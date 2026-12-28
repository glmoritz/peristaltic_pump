/*
 * Interface between the control thread (ctl_task.c) and its observers: the
 * shell, the command processor, the network thread and the storage queue.
 *
 * Isolation rule: the control thread never waits on any of them.
 *  - It publishes a snapshot (struct app_status) under a spinlock: a struct
 *    copy, nothing else is done while holding it.
 *  - It posts edges to a message queue with K_NO_WAIT (dropped and counted
 *    when full).
 *  - Requests coming the other way (app_manual() ...) are written under the
 *    same spinlock and taken by the control thread at its next input stage.
 *  - Anything that can block (flash, reboot) goes to the storage queue
 *    (persist.h).
 */

#ifndef PUMP_APP_H_
#define PUMP_APP_H_

#include <stdbool.h>
#include <stdint.h>

#include "control.h"

/* Snapshot of the last control cycle. Integers only. */
struct app_status {
	enum ctl_state state;       /* controller state */
	bool low_wet;               /* L sensor, debounced */
	bool high_wet;              /* H sensor, debounced */
	bool low_raw;               /* L sensor as read this cycle */
	bool high_raw;              /* H sensor as read this cycle */
	int32_t q_hat_mlh;          /* inflow estimate */
	int32_t last_meas_mlh;      /* last inflow measurement */
	uint32_t n_measurements;    /* inflow measurements since boot */
	int32_t flow_target_mlh;    /* flow the pump is told to reach */
	int32_t flow_mlh;           /* flow running now (ramped) */
	int32_t rpm_centi;          /* rotor speed, 1/100 RPM */
	int64_t total_ul;           /* water pumped, lifetime */
	int64_t hose_usteps;        /* microsteps on the current hose */
	bool problem;               /* pump cannot clear H */
	bool sensor_fault;          /* a level sensor is stuck: `fault` says which */
	enum ctl_fault fault;
	bool overflow;              /* the optional float says high water */
	bool float_wet;             /* the float input, false when not fitted */
	bool ac_dry;                /* the AC cools, but no water is seen */
	enum ctl_ac ac;             /* AC state told by HA, UNKNOWN when expired */
	bool hose_worn;             /* hose_usteps past hose_life_revs */
	bool manual;                /* manual run or calibration in control */
	int32_t manual_q_mlh;       /* its flow; 0 when automatic */
	uint32_t manual_left_s;     /* time left of a manual run */
	bool night;                 /* night cap active */
	bool muted;                 /* buzzer silenced by the button */
	bool calibrating;           /* calibration run in progress */
	int64_t calib_usteps;       /* microsteps of the last calibration run */
	uint32_t n_boosts;          /* boosts since boot */
	uint32_t n_emergencies;     /* emergencies since boot */
	uint32_t events_dropped;    /* event queue overflows since boot */
	uint32_t cycle_overruns;    /* control cycles that started late */
};

void app_get_status(struct app_status *st);

/* Discrete changes, in order, for the network thread (edges of the HA
 * binary sensors and the controller state). */
enum app_event_type {
	APP_EV_LOW,      /* value: wet */
	APP_EV_HIGH,
	APP_EV_STATE,    /* value: enum ctl_state */
	APP_EV_PROBLEM,
	APP_EV_SENSOR_FAULT,
	APP_EV_HOSE_WORN,
	APP_EV_MANUAL,
	APP_EV_NIGHT,
	APP_EV_OVERFLOW,
	APP_EV_AC_DRY,
	APP_EV_COUNT,
};

struct app_event {
	uint8_t type;   /* enum app_event_type */
	uint8_t value;
};

/* Next event, without waiting: 0 or -ENOMSG. */
int app_event_get(struct app_event *ev);
/* Forget queued events (before republishing everything from a snapshot). */
void app_events_purge(void);

/* Requests, taken at the next control cycle. */
void app_manual(int32_t q_mlh, uint32_t seconds); /* fixed flow; EMERGENCY still wins */
void app_auto(void);                              /* back to automatic, aborts a calibration */
int app_calibrate(int32_t revs);                  /* turn `revs` revolutions into a cup */
/* After a calibration run: v_rev = collected / revolutions turned. */
int app_calibrate_collected(int32_t collected_ul, int32_t *v_rev_ul_out);
void app_ac_state(enum ctl_ac ac);                 /* the AC, from HA; expires */
void app_sensor_check(void);                      /* check the H sensor again */
void app_test_alarm(uint32_t seconds);
void app_hose_replaced(void);
void app_save(void);
void app_restart(bool portal);                    /* save, then reboot (into the portal) */

#endif /* PUMP_APP_H_ */
