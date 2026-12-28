#include "cmnd.h"

#include <ctype.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

#include <zephyr/app_version.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include <fix16.h>

#include "app.h"
#include "netcfg.h"
#include "ota.h"
#include "params.h"
#include "report.h"
#include "timesync.h"
#include "wifi_prov.h"

LOG_MODULE_REGISTER(cmnd, LOG_LEVEL_INF);

/* The shell and the MQTT thread may both call in; commands are rare. */
static K_MUTEX_DEFINE(lock);
static char tmp[CONFIG_PUMP_MQTT_PAYLOAD_SIZE];

struct cmd {
	const char *name;
	/* Fill w (inside the result object). Return 0 or -EINVAL. */
	int (*fn)(const char *name, const char *pl, struct jw *w);
	const char *help;
};

static int error(struct jw *w, const char *name, const char *hint)
{
	jw_str(w, name, "Error");
	jw_str(w, "Hint", hint);
	return -EINVAL;
}

/* Whole number in [lo, hi], followed by the end or a space. *rest points
 * after it. strtol reports errors, unlike atoi (MISRA 21.7). */
static bool parse_int(const char *s, int32_t lo, int32_t hi, int32_t *v, const char **rest)
{
	char *end = NULL;
	const long n = strtol(s, &end, 10);
	const bool ok = (end != s) && ((*end == '\0') || isspace((unsigned char)*end)) &&
			(n >= lo) && (n <= hi);

	if (ok) {
		*v = (int32_t)n;
		if (rest != NULL) {
			*rest = end;
		}
	}
	return ok;
}

static int c_status(const char *name, const char *pl, struct jw *w)
{
	struct app_status st;

	ARG_UNUSED(name);
	ARG_UNUSED(pl);
	app_get_status(&st);
	if (report_sensor(tmp, sizeof(tmp), &st) > 0) {
		jw_key(w, "Sensor");
		jw_raw(w, tmp);
	}
	if (report_state(tmp, sizeof(tmp)) > 0) {
		jw_key(w, "State");
		jw_raw(w, tmp);
	}
	return 0;
}

static int c_params(const char *name, const char *pl, struct jw *w)
{
	ARG_UNUSED(pl);
	if (report_params(tmp, sizeof(tmp)) > 0) {
		jw_key(w, name);
		jw_raw(w, tmp);
	}
	return 0;
}

static int c_manual(const char *name, const char *pl, struct jw *w)
{
	struct app_status st;
	int rc = 0;

	if (*pl != '\0') {
		const char *rest = pl;
		int32_t q_mlh = 0;
		int32_t s = CONFIG_PUMP_MANUAL_DEFAULT_S;

		if (!parse_int(pl, 0, 30000, &q_mlh, &rest) ||
		    ((*rest != '\0') && !parse_int(rest, 1, CONFIG_PUMP_MANUAL_MAX_S, &s, NULL))) {
			rc = error(w, name, "Manual <mL/h> [seconds]");
		} else {
			app_manual(q_mlh, (uint32_t)s);
			/* let the control thread take it, so the answer shows it */
			k_msleep(2 * CONFIG_PUMP_CYCLE_MS);
		}
	}
	if (rc == 0) {
		app_get_status(&st);
		jw_obj_open(w, name);
		jw_bool(w, "on", st.manual);
		jw_int(w, "q", st.manual_q_mlh);
		jw_int(w, "left", st.manual_left_s);
		jw_obj_close(w);
	}
	return rc;
}

static int c_auto(const char *name, const char *pl, struct jw *w)
{
	ARG_UNUSED(pl);
	app_auto();
	jw_str(w, name, "Done");
	return 0;
}

static int c_purge(const char *name, const char *pl, struct jw *w)
{
	int32_t s = CONFIG_PUMP_PURGE_DEFAULT_S;
	int rc = 0;

	if ((*pl != '\0') && !parse_int(pl, 1, CONFIG_PUMP_MANUAL_MAX_S, &s, NULL)) {
		rc = error(w, name, "Purge [seconds]");
	} else {
		app_manual(CONFIG_PUMP_PURGE_FLOW_MLH, (uint32_t)s);
		jw_obj_open(w, name);
		jw_int(w, "q", CONFIG_PUMP_PURGE_FLOW_MLH);
		jw_int(w, "seconds", s);
		jw_obj_close(w);
	}
	return rc;
}

static int c_calibrate(const char *name, const char *pl, struct jw *w)
{
	int32_t revs = CONFIG_PUMP_CALIB_DEFAULT_REVS;
	int rc = 0;

	if (((*pl != '\0') && !parse_int(pl, 1, 500, &revs, NULL)) || (app_calibrate(revs) != 0)) {
		rc = error(w, name, "Calibrate [revolutions, 1 to 500]");
	} else {
		jw_obj_open(w, name);
		jw_int(w, "revolutions", revs);
		jw_str(w, "next", "measure the water, then CalibrateMl <mL>");
		jw_obj_close(w);
	}
	return rc;
}

static int c_calibrate_ml(const char *name, const char *pl, struct jw *w)
{
	/* "85.5" mL -> 85500 uL, parsed by libfixmath (no float). */
	const fix16_t ml = fix16_from_str(pl);
	int32_t v_rev_ul = 0;
	int rc;

	if ((ml == fix16_overflow) || (ml <= 0)) {
		rc = error(w, name, "CalibrateMl <mL collected>");
	} else {
		const int32_t ul = (int32_t)fix16_to_int(fix16_smul(ml, fix16_from_int(1000)));

		if (app_calibrate_collected(ul, &v_rev_ul) != 0) {
			rc = error(w, name, "run Calibrate first and wait for it to finish");
		} else {
			jw_dec(w, "v_rev_ml", v_rev_ul, 3u);
			rc = 0;
		}
	}
	return rc;
}

static int c_simple(const char *name, const char *pl, struct jw *w)
{
	ARG_UNUSED(pl);
	if (!strcasecmp(name, "HoseReplaced")) {
		app_hose_replaced();
	} else if (!strcasecmp(name, "Save")) {
		app_save();
	} else if (!strcasecmp(name, "SensorCheck")) {
		app_sensor_check();
	} else {
		/* not in this group */
	}
	jw_str(w, name, "Done");
	return 0;
}

static int c_test_alarm(const char *name, const char *pl, struct jw *w)
{
	int32_t s = 3;
	int rc = 0;

	if ((*pl != '\0') && !parse_int(pl, 1, CONFIG_PUMP_TEST_ALARM_MAX_S, &s, NULL)) {
		rc = error(w, name, "TestAlarm [seconds]");
	} else {
		app_test_alarm((uint32_t)s);
		jw_str(w, name, "Done");
	}
	return rc;
}

/* The AC mode from Home Assistant (a climate entity's state). A hint only. */
static int c_ac_state(const char *name, const char *pl, struct jw *w)
{
	struct app_status st;
	int rc = 0;

	if (*pl != '\0') {
		if (!strcasecmp(pl, "cool") || !strcasecmp(pl, "dry")) {
			app_ac_state(CTL_AC_COOLING);
		} else if (!strcasecmp(pl, "off") || !strcasecmp(pl, "heat") ||
			   !strcasecmp(pl, "fan_only")) {
			app_ac_state(CTL_AC_OFF);
		} else if (!strcasecmp(pl, "auto") || !strcasecmp(pl, "heat_cool") ||
			   !strcasecmp(pl, "unknown") || !strcasecmp(pl, "unavailable")) {
			app_ac_state(CTL_AC_UNKNOWN);
		} else {
			rc = error(w, name, "cool, dry, off, heat, fan_only, auto, unknown");
		}
		k_msleep(2 * CONFIG_PUMP_CYCLE_MS); /* so the answer shows it */
	}
	if (rc == 0) {
		app_get_status(&st);
		jw_str(w, name, report_ac_name(st.ac));
	}
	return rc;
}

static int c_restart(const char *name, const char *pl, struct jw *w)
{
	if (strcmp(pl, "1") != 0) {
		return error(w, name, "Restart 1");
	}
	app_restart(false);
	jw_str(w, name, "Restarting");
	return 0;
}

static int c_upgrade(const char *name, const char *pl, struct jw *w)
{
	struct ota_status o;
	int err = 0;

	if (strcmp(pl, "1") == 0) {
		err = ota_install(false);
	} else if (strcmp(pl, "2") == 0) {
		err = ota_install(true);
	} else if (strcmp(pl, "0") == 0) {
		err = ota_cancel();
	} else if (*pl != '\0') {
		return error(w, name, "1 install, 2 install without waiting for low water, 0 cancel");
	} else {
		/* query */
	}

	switch (err) {
	case 0:
		break;
	case -ENOENT:
		return error(w, name, "no newer version on offer");
	case -EAGAIN:
		return error(w, name, "this version is still on its test boot");
	case -EALREADY:
		return error(w, name, "no update in progress");
	case -EBUSY:
	default:
		return error(w, name, "an update is in progress");
	}

	ota_get_status(&o);
	jw_obj_open(w, name);
	jw_str(w, "installed", APP_VERSION_STRING);
	jw_str(w, "latest", o.latest);
	jw_str(w, "phase", ota_phase_name(o.phase));
	if (o.percent >= 0) {
		jw_int(w, "percent", o.percent);
	}
	jw_bool(w, "confirmed", o.confirmed);
	jw_str(w, "note", o.note);
	jw_obj_close(w);
	return 0;
}

static int c_wificonfig(const char *name, const char *pl, struct jw *w)
{
	if (strcmp(pl, "2") != 0) {
		return error(w, name, "WifiConfig 2 reboots into the setup portal");
	}
	app_restart(true);
	jw_str(w, name, "Restarting into the portal");
	return 0;
}

static int c_ssid(const char *name, const char *pl, struct jw *w)
{
	if (*pl && wifi_prov_store_credentials(pl, NULL)) {
		return error(w, name, "1 to 32 characters");
	}
	jw_str(w, name, wifi_prov_get_stored_ssid());
	if (*pl) {
		jw_str(w, "Restart", "needed: Restart 1");
	}
	return 0;
}

static int c_password(const char *name, const char *pl, struct jw *w)
{
	if (*pl) {
		/* "-" clears it (open network); Tasmota uses a double quote. */
		if (wifi_prov_store_credentials(NULL, strcmp(pl, "-") ? pl : "")) {
			return error(w, name, "set SSId first");
		}
		jw_str(w, "Restart", "needed: Restart 1");
	}
	jw_str(w, name, "****");
	return 0;
}

static int c_time(const char *name, const char *pl, struct jw *w)
{
	char t[24];

	ARG_UNUSED(pl);
	timesync_format(g_par.tz_ch, t, sizeof(t));
	jw_str(w, name, t[0] ? t : "not set");
	return 0;
}

static int c_backlog(const char *name, const char *pl, struct jw *w);

static const struct cmd cmds[] = {
	{"Status", c_status, "everything"},
	{"Params", c_params, "all tunables"},
	{"Manual", c_manual, "<mL/h> [s]  fixed flow for a while"},
	{"Auto", c_auto, "back to automatic control"},
	{"Purge", c_purge, "[s]  run at the purge flow for a while"},
	{"Calibrate", c_calibrate, "[rev]  turn rev revolutions into a cup"},
	{"CalibrateMl", c_calibrate_ml, "<mL>  sets v_rev_ml from the last Calibrate"},
	{"HoseReplaced", c_simple, "reset the hose revolution counter"},
	{"SensorCheck", c_simple, "check the high sensor again (after a repair)"},
	{"Save", c_simple, "store q_hat and the counters now"},
	{"AcState", c_ac_state, "[cool|dry|off|heat|fan_only|auto]  the AC mode, repeated by HA"},
	{"TestAlarm", c_test_alarm, "[s]  beep for s seconds"},
	{"Restart", c_restart, "1  reboot"},
	{"Upgrade", c_upgrade, "1 install the firmware on offer, 2 without waiting for low water, 0 cancel"},
	{"WifiConfig", c_wificonfig, "2  reboot into the Wi-Fi setup portal"},
	{"SSId", c_ssid, "[ssid]  Wi-Fi network (applied at restart)"},
	{"Password", c_password, "[pass]  Wi-Fi password, - for none (at restart)"},
	{"Time", c_time, "local time"},
	{"Backlog", c_backlog, "<cmd> [pl]; <cmd> [pl]; ...  several at once"},
};

/* Tasmota names for the netcfg keys. */
static const struct {
	const char *name;
	const char *key;
} net_names[] = {
	{"MqttHost", "mqtt_host"},     {"MqttPort", "mqtt_port"},
	{"MqttUser", "mqtt_user"},     {"MqttPassword", "mqtt_pass"},
	{"Topic", "topic"},            {"Discovery", "discovery"},
	{"DiscoveryPrefix", "disc_prefix"}, {"NtpServer", "ntp"},
};

static int run(const char *cmd, const char *pl, struct jw *w, bool nested);

static int c_backlog(const char *name, const char *pl, struct jw *w)
{
	char list[256];
	char *save = NULL;
	int err = 0;

	if (strlen(pl) >= sizeof(list)) {
		return error(w, name, "too long");
	}
	strcpy(list, pl);
	jw_key(w, name);
	jw_raw(w, "[");
	w->first = true;
	for (char *one = strtok_r(list, ";", &save); one; one = strtok_r(NULL, ";", &save)) {
		while (isspace((unsigned char)*one)) {
			one++;
		}
		char *sp = one;

		while (*sp && !isspace((unsigned char)*sp)) {
			sp++;
		}
		char *arg = sp;

		if (*sp) {
			*sp = '\0';
			arg = sp + 1;
		}
		if (*one == '\0') {
			continue;
		}
		jw_obj_open(w, NULL);
		err = run(one, arg, w, true) ?: err;
		jw_obj_close(w);
	}
	jw_raw(w, "]");
	w->first = false;
	return err;
}

static void trim(char *s)
{
	char *p = s;

	while (isspace((unsigned char)*p)) {
		p++;
	}
	memmove(s, p, strlen(p) + 1);
	for (size_t n = strlen(s); n > 0 && isspace((unsigned char)s[n - 1]); n--) {
		s[n - 1] = '\0';
	}
}

static int run(const char *cmd, const char *payload, struct jw *w, bool nested)
{
	char pl[128];

	if (strlen(payload) >= sizeof(pl)) {
		return error(w, cmd, "payload too long");
	}
	strcpy(pl, payload);
	trim(pl);

	for (size_t i = 0; i < ARRAY_SIZE(cmds); i++) {
		if (strcasecmp(cmd, cmds[i].name) == 0) {
			if (nested && cmds[i].fn == c_backlog) {
				return error(w, cmd, "no Backlog inside Backlog");
			}
			return cmds[i].fn(cmds[i].name, pl, w);
		}
	}

	/* Tunables, by name or by their Tasmota equivalent. */
	static const struct {
		const char *alias;
		const char *name;
	} param_alias[] = {
		{"TelePeriod", "tele_period_s"},
		{"Timezone", "tz_h"},
	};
	const struct param_desc *d = params_find(cmd);

	for (size_t i = 0; !d && i < ARRAY_SIZE(param_alias); i++) {
		if (!strcasecmp(cmd, param_alias[i].alias)) {
			d = params_find(param_alias[i].name);
		}
	}

	if (d != NULL) {
		char text[24];

		if ((*pl != '\0') && (params_set(d->name, pl) == -EINVAL)) {
			return error(w, d->name, (d->kind == PARAM_BOOL) ? "0/1/on/off/toggle"
									  : "invalid or out of range");
		}
		params_format(d, *d->ptr, text, sizeof(text));
		jw_key(w, d->name);
		jw_raw(w, text);
		return 0;
	}

	/* Network settings, by Tasmota name or by key. */
	const char *key = NULL;
	const char *shown = cmd;

	for (size_t i = 0; i < ARRAY_SIZE(net_names); i++) {
		if (!strcasecmp(cmd, net_names[i].name) || !strcasecmp(cmd, net_names[i].key)) {
			key = net_names[i].key;
			shown = net_names[i].name;
			break;
		}
	}
	if (key) {
		char val[72];

		if (*pl) {
			int err = netcfg_set(key, pl);

			if (err == -EINVAL) {
				return error(w, shown, "invalid value");
			}
		}
		netcfg_print(key, val, sizeof(val), false);
		jw_str(w, shown, val);
		return 0;
	}

	jw_str(w, "Command", "Unknown");
	return -ENOENT;
}

int cmnd_exec(const char *cmd, const char *payload, char *out, size_t size)
{
	struct jw w;
	int err;

	k_mutex_lock(&lock, K_FOREVER);
	jw_init(&w, out, size);
	jw_obj_open(&w, NULL);
	err = run(cmd, payload ? payload : "", &w, false);
	jw_obj_close(&w);
	if (w.overflow) {
		snprintk(out, size, "{\"%s\":\"Error\",\"Hint\":\"result too long\"}", cmd);
	}
	k_mutex_unlock(&lock);

	LOG_INF("%s %s -> %s", cmd, (payload && *payload) ? "(set)" : "(query)",
		err == 0 ? "ok" : "error");
	return err;
}

/* For the shell's help text. */
void cmnd_list(void (*print)(void *ctx, const char *name, const char *help), void *ctx)
{
	for (size_t i = 0; i < ARRAY_SIZE(cmds); i++) {
		print(ctx, cmds[i].name, cmds[i].help);
	}
	for (size_t i = 0; i < ARRAY_SIZE(net_names); i++) {
		print(ctx, net_names[i].name, "[value]  network setting");
	}
	print(ctx, "TelePeriod", "[s]  telemetry heartbeat (= tele_period_s)");
	print(ctx, "Timezone", "[h]  UTC offset (= tz_h)");
	print(ctx, "<tunable>", "[value]  any name from `pump params`");
}
