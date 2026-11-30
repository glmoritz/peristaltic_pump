/*
 * Pump layer: flow (mL/h) <-> motor microsteps. Integers only.
 *
 * Split along the control cycle:
 *   pump_read()     input stage:  motor position -> pumped volume
 *   pump_actuate()  output stage: ramp the flow, program the motor
 */

#ifndef PUMP_PUMP_H_
#define PUMP_PUMP_H_

#include <stdbool.h>
#include <stdint.h>

/* Microsteps per rotor revolution. */
#define PUMP_USTEPS_PER_REV (CONFIG_PUMP_STEPS_PER_REV * CONFIG_PUMP_MICROSTEPS)

int pump_init(void);

/* Input stage: read the motor position, accumulate the pumped volume. */
void pump_read(void);

/* Output stage: move the running flow one cycle's ramp towards target_mlh
 * (fast = emergency ramp) and program the motor if the speed changed. */
void pump_actuate(int32_t target_mlh, bool fast);

int32_t pump_flow_mlh(void);   /* flow being run now (ramped) */
int32_t pump_target_mlh(void); /* flow asked for */
int64_t pump_pumped_ul(void);  /* volume moved since boot, at the current v_rev */
int64_t pump_usteps(void);     /* microsteps since boot */
int32_t pump_rpm_centi(void);  /* rotor speed, hundredths of RPM (telemetry) */

#endif /* PUMP_PUMP_H_ */
