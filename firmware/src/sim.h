/* Simulated reservoir + motor for native_sim (CONFIG_PUMP_SIM). Integers. */

#ifndef PUMP_SIM_H_
#define PUMP_SIM_H_

#include <stdbool.h>
#include <stdint.h>

struct sim_status {
	int64_t volume_ul;         /* water in the reservoir */
	int32_t inflow_mlh;        /* condensate inflow */
	int32_t real_outflow_mlh;  /* what the pump really moves */
	bool dead;                 /* hose slipped: motor turns, no water */
	bool overflowed;           /* above the lid */
	bool air;                  /* pickup drawing air */
};

void sim_set_inflow(int32_t mlh);
void sim_set_dead(bool dead);
void sim_set_volume(int32_t ml);
void sim_get_status(struct sim_status *st);

#endif /* PUMP_SIM_H_ */
