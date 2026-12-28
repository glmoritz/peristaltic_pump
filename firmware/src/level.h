/* Level sensors with the debounce of design.md §5.3. */

#ifndef PUMP_LEVEL_H_
#define PUMP_LEVEL_H_

#include <stdbool.h>
#include <stdint.h>

int level_init(void);

/* Read the sensors and advance their debounce (control input stage). */
void level_sample(int64_t now_ms);

bool level_low_wet(void);  /* debounced */
bool level_high_wet(void);
bool level_float_wet(void); /* overflow float, debounced; open input = wet */
bool level_low_raw(void);  /* as read by the last level_sample() */
bool level_high_raw(void);

#endif /* PUMP_LEVEL_H_ */
