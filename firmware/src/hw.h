/*
 * Hardware backends. Implemented by motor_stepper.c + level_gpio.c on the
 * device, and by sim.c on native_sim (CONFIG_PUMP_SIM). Integers only.
 */

#ifndef PUMP_HW_H_
#define PUMP_HW_H_

#include <stdbool.h>
#include <stdint.h>

int motor_hw_init(void);

/* Run forward with this time between microsteps (ns); 0 stops the motor
 * and de-energises it. */
int motor_hw_set_interval_ns(uint64_t interval_ns);

/* Microsteps made since boot. */
int64_t motor_hw_position(void);

int level_hw_init(void);

/* Raw (undebounced) sensor states, true = wet. The float reads wet when it is
 * not fitted (open input): params.h float_fitted says if it counts. */
void level_hw_read(bool *low_wet, bool *high_wet, bool *float_wet);

#endif /* PUMP_HW_H_ */
