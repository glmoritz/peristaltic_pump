/*
 * Storage work queue: everything that blocks on flash or reboots, run at
 * CONFIG_PUMP_STORE_PRIO, below the control and network threads.
 * The request functions never block: they only queue work.
 */

#ifndef PUMP_PERSIST_H_
#define PUMP_PERSIST_H_

#include <stdbool.h>

/* Start the queue (main, at boot). */
void persist_init(void);

/* Store q̂ and the counters from the latest control snapshot. */
void persist_request_save(void);

/* Store, say goodbye to the broker, reboot (into the Wi-Fi portal if asked). */
void persist_request_restart(bool portal);

#endif /* PUMP_PERSIST_H_ */
