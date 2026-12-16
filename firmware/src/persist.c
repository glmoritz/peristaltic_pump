#include "persist.h"

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/reboot.h>

#include "app.h"
#include "params.h"
#include "pumpnet.h"
#include "wifi_prov.h"

LOG_MODULE_REGISTER(persist, LOG_LEVEL_INF);

static K_THREAD_STACK_DEFINE(store_stack, CONFIG_PUMP_STORE_STACK_SIZE);
static struct k_work_q store_q;
static atomic_t restart_portal;

static void save_now(void)
{
	struct app_status st;

	app_get_status(&st);
	const struct app_state s = {
		.q_hat_mlh = st.q_hat_mlh,
		.total_ul = st.total_ul,
		.hose_usteps = st.hose_usteps,
	};
	const int err = params_save_state(&s);

	if (err != 0) {
		LOG_ERR("saving state failed (%d)", err);
	}
}

static void save_handler(struct k_work *w)
{
	ARG_UNUSED(w);
	save_now();
}
static K_WORK_DEFINE(save_work, save_handler);

static void restart_handler(struct k_work *w)
{
	const bool portal = atomic_get(&restart_portal) != 0;

	ARG_UNUSED(w);
	save_now();
	if (portal) {
		(void)wifi_prov_request_portal();
	}
	LOG_WRN("restarting%s", portal ? " into the Wi-Fi portal" : "");
	pumpnet_shutdown();
	k_msleep(CONFIG_PUMP_RESTART_GRACE_MS);
	sys_reboot(SYS_REBOOT_COLD);
}
static K_WORK_DELAYABLE_DEFINE(restart_work, restart_handler);

void persist_init(void)
{
	const struct k_work_queue_config cfg = {.name = "store"};

	k_work_queue_start(&store_q, store_stack, K_THREAD_STACK_SIZEOF(store_stack),
			   CONFIG_PUMP_STORE_PRIO, &cfg);
}

void persist_schedule(struct k_work_delayable *work, int32_t delay_ms)
{
	(void)k_work_reschedule_for_queue(&store_q, work, K_MSEC(delay_ms));
}

void persist_request_save(void)
{
	(void)k_work_submit_to_queue(&store_q, &save_work);
}

void persist_request_restart(bool portal)
{
	atomic_set(&restart_portal, portal ? 1 : 0);
	(void)k_work_reschedule_for_queue(&store_q, &restart_work, K_MSEC(CONFIG_PUMP_RESTART_DELAY_MS));
}
