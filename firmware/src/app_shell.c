/*
 * Shell (lowest priority; USB and telnet):
 *   pump status | params | set   human-readable views
 *   cmnd <Command> [payload]     the MQTT command set (cmnd.h) for actions
 *   tmc status | write-test | scan   TMC2209 registers over UART (device)
 *   sim ...                      the simulated reservoir (native_sim)
 * Integers only.
 */

#include <errno.h>
#include <stdlib.h>
#include <string.h>

#include <zephyr/app_version.h>
#include <zephyr/kernel.h>
#include <zephyr/shell/shell.h>

#include "app.h"
#include "cmnd.h"
#include "ota.h"
#include "params.h"
#include "pump.h"
#include "pumpnet.h"
#include "timesync.h"
#include "wifi_prov.h"
#ifdef CONFIG_PUMP_SIM
#include "sim.h"
#else
#include "tmc2209.h"
#endif

static const char *wet(bool w)
{
	return w ? "wet" : "dry";
}

static int cmd_status(const struct shell *sh, size_t argc, char **argv)
{
	struct app_status st;
	struct pumpnet_stats ns;
	struct ota_status o;
	char t[24];

	ARG_UNUSED(argc);
	ARG_UNUSED(argv);
	app_get_status(&st);
	pumpnet_get_stats(&ns);
	timesync_format(g_par.tz_ch, t, sizeof(t));

	shell_print(sh, "state      %s%s", ctl_state_name(st.state),
		    st.manual ? " (MANUAL override)" : "");
	if (st.manual_left_s > 0u) {
		shell_print(sh, "manual     %u s left", st.manual_left_s);
	}
	shell_print(sh, "level      L %s (raw %s)  H %s (raw %s)", wet(st.low_wet),
		    wet(st.low_raw), wet(st.high_wet), wet(st.high_raw));
	shell_print(sh, "inflow     q_hat %d mL/h, last measured %d mL/h (%u meas.)",
		    st.q_hat_mlh, st.last_meas_mlh, st.n_measurements);
	shell_print(sh, "pump       target %d mL/h, now %d mL/h, %d.%02d RPM", st.flow_target_mlh,
		    st.flow_mlh, st.rpm_centi / 100, st.rpm_centi % 100);
	shell_print(sh, "totals     %lld mL pumped, hose %lld rev%s", st.total_ul / 1000,
		    st.hose_usteps / PUMP_USTEPS_PER_REV, st.hose_worn ? " (REPLACE HOSE)" : "");
	shell_print(sh, "problem    %s%s%s", st.problem ? "PUMP FAILURE" : "no",
		    st.sensor_fault ? ", SENSOR FAULT" : "", st.muted ? " (buzzer muted)" : "");
	shell_print(sh, "night cap  %s", st.night ? "active" : "off");
	if (st.calibrating || (st.calib_usteps > 0)) {
		shell_print(sh, "calibrate  %s, last run %lld microsteps",
			    st.calibrating ? "RUNNING" : "idle", st.calib_usteps);
	}
	shell_print(sh, "cycle      %d ms, %u overruns, %u events dropped", CONFIG_PUMP_CYCLE_MS,
		    st.cycle_overruns, st.events_dropped);
	shell_print(sh, "network    Wi-Fi %s %s, MQTT %s (%u connects), time %s",
		    wifi_prov_get_ssid(), wifi_prov_get_ip(), ns.mqtt_up ? "up" : "down",
		    ns.mqtt_connects, (t[0] != '\0') ? t : "not set");
	ota_get_status(&o);
	shell_print(sh, "firmware   %s%s, latest %s, update %s", APP_VERSION_STRING,
		    o.confirmed ? "" : " (TEST BOOT)", o.latest, ota_phase_name(o.phase));
	return 0;
}

static int cmd_params(const struct shell *sh, size_t argc, char **argv)
{
	char v[24], lo[24], hi[24];

	ARG_UNUSED(argc);
	ARG_UNUSED(argv);
	for (size_t i = 0u; i < params_count(); i++) {
		const struct param_desc *d = params_get(i);

		params_format(d, *d->ptr, v, sizeof(v));
		params_format(d, d->min, lo, sizeof(lo));
		params_format(d, d->max, hi, sizeof(hi));
		shell_print(sh, "%-18s %10s %-7s [%s .. %s]", d->name, v, d->unit, lo, hi);
	}
	return 0;
}

static int cmd_set(const struct shell *sh, size_t argc, char **argv)
{
	const int err = params_set(argv[1], argv[2]);

	ARG_UNUSED(argc);
	if (err == -ENOENT) {
		shell_error(sh, "unknown parameter %s (see `pump params`)", argv[1]);
	} else if (err == -EINVAL) {
		shell_error(sh, "bad value or out of range");
	} else if (err != 0) {
		shell_error(sh, "applied, but saving failed (%d)", err);
	} else {
		/* done */
	}
	return err;
}

SHELL_STATIC_SUBCMD_SET_CREATE(pump_cmds,
	SHELL_CMD(status, NULL, "Controller, sensors and pump state", cmd_status),
	SHELL_CMD(params, NULL, "List tunables", cmd_params),
	SHELL_CMD_ARG(set, NULL, "<name> <value>  Set and store a tunable", cmd_set, 3, 0),
	SHELL_SUBCMD_SET_END);
SHELL_CMD_REGISTER(pump, &pump_cmds, "Condensate pump (actions: cmnd)", NULL);

/* ---- cmnd ------------------------------------------------------------------- */

static void list_one(void *ctx, const char *name, const char *help)
{
	shell_print((const struct shell *)ctx, "  %-16s %s", name, help);
}

/* The buffers are static (shell stacks are small) and shared by the serial
 * and telnet shells, hence the mutex. */
static K_MUTEX_DEFINE(cmnd_lock);

static int cmd_cmnd(const struct shell *sh, size_t argc, char **argv)
{
	static char pl[128];
	static char out[CONFIG_PUMP_MQTT_PAYLOAD_SIZE + 512];
	int rc = 0;

	if (argc < 2u) {
		shell_print(sh, "cmnd <Command> [payload]   (case-insensitive; no payload = query)");
		cmnd_list(list_one, (void *)sh);
	} else {
		(void)k_mutex_lock(&cmnd_lock, K_FOREVER);
		pl[0] = '\0';
		for (size_t i = 2u; i < argc; i++) {
			if (i > 2u) {
				(void)strncat(pl, " ", sizeof(pl) - strlen(pl) - 1u);
			}
			(void)strncat(pl, argv[i], sizeof(pl) - strlen(pl) - 1u);
		}
		const int err = cmnd_exec(argv[1], pl, out, sizeof(out));

		shell_print(sh, "%s", out);
		(void)k_mutex_unlock(&cmnd_lock);
		rc = (err == -ENOENT) ? -ENOEXEC : 0;
	}
	return rc;
}
SHELL_CMD_ARG_REGISTER(cmnd, NULL, "Tasmota-style command, as over MQTT: cmnd <Command> [payload]",
		       cmd_cmnd, 1, 30);

/* ---- tmc (device) ------------------------------------------------------------ */

#ifndef CONFIG_PUMP_SIM
/* Parsed by scripts/board_check.py: keep the key=value format. */
static int tmc_result(const struct shell *sh, int err)
{
	const char *why = "ok";

	switch (err) {
	case 0:
		break;
	case -EAGAIN:
		why = "echo ok, but no answer (VM on? driver seated?)";
		break;
	case -EBADMSG:
		why = "the driver answers but does not take writes";
		break;
	case -EIO:
		why = "no clean echo or answer (R1, PDN link; see the log line)";
		break;
	default:
		why = "UART not ready";
		break;
	}
	shell_print(sh, "tmc result=%d %s", err, why);
	return 0;
}

static int cmd_tmc_status(const struct shell *sh, size_t argc, char **argv)
{
	struct tmc2209_status st;
	struct app_status app;
	const int err = tmc2209_read_status(&st);

	ARG_UNUSED(argc);
	ARG_UNUSED(argv);
	if (err == 0) {
		app_get_status(&app);
		shell_print(sh, "tmc version=0x%02x ifcnt=%u gconf=0x%03x gstat=0x%x "
			    "drv_status=0x%08x", st.version, st.ifcnt, st.gconf, st.gstat,
			    st.drv_status);
		shell_print(sh, "tmc enn=%d step=%d dir=%d ms1=%d ms2=%d", st.enn, st.step, st.dir,
			    st.ms1, st.ms2);
		shell_print(sh, "tmc mscnt=%u usteps=%lld flow=%d", st.mscnt, app.hose_usteps,
			    app.flow_mlh);
	}
	return tmc_result(sh, err);
}

static int cmd_tmc_write_test(const struct shell *sh, size_t argc, char **argv)
{
	ARG_UNUSED(argc);
	ARG_UNUSED(argv);
	return tmc_result(sh, tmc2209_write_test());
}

static int cmd_tmc_scan(const struct shell *sh, size_t argc, char **argv)
{
	ARG_UNUSED(argc);
	ARG_UNUSED(argv);
	for (uint8_t addr = 0u; addr < 4u; addr++) {
		uint32_t ioin = 0u;
		const int err = tmc2209_probe(addr, &ioin);

		shell_print(sh, "tmc addr=%u err=%d ioin=0x%08x", addr, err, ioin);
	}
	return 0;
}

SHELL_STATIC_SUBCMD_SET_CREATE(tmc_cmds,
	SHELL_CMD(scan, NULL, "Look for the driver at all four addresses", cmd_tmc_scan),
	SHELL_CMD(status, NULL, "Driver registers and pin levels", cmd_tmc_status),
	SHELL_CMD(write-test, NULL, "One harmless register write, checked", cmd_tmc_write_test),
	SHELL_SUBCMD_SET_END);
SHELL_CMD_REGISTER(tmc, &tmc_cmds, "TMC2209 over UART", NULL);
#endif

/* ---- sim (native_sim) -------------------------------------------------------- */

#ifdef CONFIG_PUMP_SIM
static int cmd_sim_status(const struct shell *sh, size_t argc, char **argv)
{
	struct sim_status st;

	ARG_UNUSED(argc);
	ARG_UNUSED(argv);
	sim_get_status(&st);
	shell_print(sh, "reservoir  %lld mL (L trip %d, H trip %d, lid %d)%s%s",
		    st.volume_ul / 1000, CONFIG_PUMP_SIM_V_BELOW_L_ML,
		    CONFIG_PUMP_SIM_V_BELOW_L_ML + CONFIG_PUMP_SIM_V_LH_ML,
		    CONFIG_PUMP_SIM_V_BELOW_L_ML + CONFIG_PUMP_SIM_V_LH_ML +
			    CONFIG_PUMP_SIM_V_ABOVE_H_ML,
		    st.overflowed ? " OVERFLOW" : "", st.air ? " AIR" : "");
	shell_print(sh, "stuck      L %d, H %d, float %d (0 no, 1 dry, 2 wet)", st.stuck[0],
		    st.stuck[1], st.stuck[2]);
	shell_print(sh, "inflow     %d mL/h, real outflow %d mL/h%s", st.inflow_mlh,
		    st.real_outflow_mlh, st.dead ? " (pump DEAD)" : "");
	return 0;
}

/* Whole number argument, or an error message. */
static bool arg_int(const struct shell *sh, const char *s, int32_t *v)
{
	char *end = NULL;
	const long n = strtol(s, &end, 10);
	const bool ok = (end != s) && (*end == '\0') && (n >= 0) && (n <= 100000);

	if (ok) {
		*v = (int32_t)n;
	} else {
		shell_error(sh, "expected a whole number 0..100000");
	}
	return ok;
}

static int cmd_sim_inflow(const struct shell *sh, size_t argc, char **argv)
{
	int32_t v = 0;

	ARG_UNUSED(argc);
	if (arg_int(sh, argv[1], &v)) {
		sim_set_inflow(v);
	}
	return cmd_sim_status(sh, 0, NULL);
}

static int cmd_sim_dead(const struct shell *sh, size_t argc, char **argv)
{
	int32_t v = 0;

	ARG_UNUSED(argc);
	if (arg_int(sh, argv[1], &v)) {
		sim_set_dead(v != 0);
	}
	return cmd_sim_status(sh, 0, NULL);
}

static int cmd_sim_volume(const struct shell *sh, size_t argc, char **argv)
{
	int32_t v = 0;

	ARG_UNUSED(argc);
	if (arg_int(sh, argv[1], &v)) {
		sim_set_volume(v);
	}
	return cmd_sim_status(sh, 0, NULL);
}

static int cmd_sim_stuck(const struct shell *sh, size_t argc, char **argv)
{
	int32_t v[3] = {0, 0, 0};
	bool ok = true;

	for (size_t i = 1u; (i < argc) && ok; i++) {
		ok = arg_int(sh, argv[i], &v[i - 1u]);
	}
	if (ok) {
		sim_set_stuck(v[0], v[1], v[2]);
	}
	return cmd_sim_status(sh, 0, NULL);
}

SHELL_STATIC_SUBCMD_SET_CREATE(sim_cmds,
	SHELL_CMD(status, NULL, "Simulated reservoir", cmd_sim_status),
	SHELL_CMD_ARG(inflow, NULL, "<mL/h>  Condensate inflow", cmd_sim_inflow, 2, 0),
	SHELL_CMD_ARG(dead, NULL, "<0|1>  Hose slipped: motor turns, no water", cmd_sim_dead,
		      2, 0),
	SHELL_CMD_ARG(stuck, NULL, "<L> <H> [float]  0 works, 1 stuck dry, 2 stuck wet",
		      cmd_sim_stuck, 3, 1),
	SHELL_CMD_ARG(volume, NULL, "<mL>  Set the water volume", cmd_sim_volume, 2, 0),
	SHELL_SUBCMD_SET_END);
SHELL_CMD_REGISTER(sim, &sim_cmds, "Simulated reservoir (native_sim)", NULL);
#endif
