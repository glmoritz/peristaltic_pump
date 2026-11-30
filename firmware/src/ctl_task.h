/* Control thread (ctl_task.c): the 100 ms read -> compute -> actuate cycle. */

#ifndef PUMP_CTL_TASK_H_
#define PUMP_CTL_TASK_H_

/* Hardware (sensors, motor, buzzer, button), controller and watchdog.
 * Call once from main, after params_init(). */
int ctl_task_init(void);

/* Start the control thread (defined with K_THREAD_DEFINE, not started). */
void ctl_task_start(void);

#endif /* PUMP_CTL_TASK_H_ */
