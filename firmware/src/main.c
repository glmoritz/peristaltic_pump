/*
 * Peristaltic condensate pump: start-up only.
 *
 * main() initialises in dependency order and starts the threads; it holds
 * no logic and returns. The work is done by:
 *
 *   control  (ctl_task.c)   CONFIG_PUMP_CONTROL_PRIO  100 ms control cycle
 *   net      (pumpnet.c)    CONFIG_PUMP_NET_PRIO      Wi-Fi, NTP, MQTT, HA
 *   store    (persist.c)    CONFIG_PUMP_STORE_PRIO    flash writes, reboots, updates (ota.c)
 *   fota_http (Zephyr)      CONFIG_FOTA_HTTP_THREAD_PRIORITY  image download
 *   shell                   lowest                    USB and telnet
 */

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/app_version.h>

#include "ctl_task.h"
#include "netcfg.h"
#include "ota.h"
#include "params.h"
#include "persist.h"
#include "pumpnet.h"

LOG_MODULE_REGISTER(main, LOG_LEVEL_INF);

int main(void)
{
	LOG_INF("peristaltic pump firmware %s, %s", APP_VERSION_STRING,
		IS_ENABLED(CONFIG_PUMP_SIM) ? "SIMULATED reservoir and motor" : CONFIG_BOARD);

	/* 1. Stored configuration: tunables, saved state, network settings.
	 *    The defaults are usable if storage fails. */
	(void)params_init();
	(void)netcfg_init();

	/* 2. The storage work queue, before anything can ask it for work. */
	persist_init();
	ota_init();

	/* 3. Control hardware and controller, then its thread. */
	(void)ctl_task_init();
	ctl_task_start();

	/* 4. The network, below the control loop's priority. */
	pumpnet_start();

	return 0;
}
