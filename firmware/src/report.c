#include "report.h"

#include <errno.h>
#include <string.h>

#include <zephyr/app_version.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/util.h>

#include "ota.h"
#include "params.h"
#include "pump.h"
#include "pumpnet.h"
#include "timesync.h"
#include "wifi_prov.h"

/* ---- Writer ------------------------------------------------------------------ */

void jw_init(struct jw *w, char *buf, size_t size)
{
	w->buf = buf;
	w->size = size;
	w->len = 0u;
	w->first = true;
	w->overflow = (size == 0u);
	if (size > 0u) {
		buf[0] = '\0';
	}
}

/* Append n bytes; on overflow keep what fits up to the last full append. */
static void append(struct jw *w, const char *s, size_t n)
{
	if (!w->overflow) {
		if (w->len + n < w->size) {
			memcpy(&w->buf[w->len], s, n);
			w->len += n;
			w->buf[w->len] = '\0';
		} else {
			w->overflow = true;
		}
	}
}

void jw_raw(struct jw *w, const char *s)
{
	append(w, s, strlen(s));
}

void jw_escape(struct jw *w, const char *s)
{
	for (const char *c = s; (*c != '\0') && !w->overflow; c++) {
		const unsigned char ch = (unsigned char)*c;

		if ((ch == (unsigned char)'"') || (ch == (unsigned char)'\\')) {
			const char esc[2] = { '\\', (char)ch };

			append(w, esc, sizeof(esc));
		} else if (ch < 0x20u) {
			char esc[8];

			snprintk(esc, sizeof(esc), "\\u%04x", (unsigned int)ch);
			jw_raw(w, esc);
		} else {
			append(w, (const char *)c, 1u);
		}
	}
}

void jw_key(struct jw *w, const char *key)
{
	if (!w->first) {
		jw_raw(w, ",");
	}
	jw_raw(w, "\"");
	jw_escape(w, key);
	jw_raw(w, "\":");
	w->first = false;
}

void jw_str(struct jw *w, const char *key, const char *val)
{
	jw_key(w, key);
	jw_raw(w, "\"");
	jw_escape(w, val);
	jw_raw(w, "\"");
}

void jw_int(struct jw *w, const char *key, int64_t val)
{
	char num[24];

	snprintk(num, sizeof(num), "%lld", (long long)val);
	jw_key(w, key);
	jw_raw(w, num);
}

void jw_dec(struct jw *w, const char *key, int64_t val, uint32_t decimals)
{
	static const int64_t pow10[] = {1, 10, 100, 1000, 10000, 100000, 1000000};
	const uint32_t d = MIN(decimals, (uint32_t)(ARRAY_SIZE(pow10) - 1u));
	const int64_t mag = (val < 0) ? -val : val;
	char num[48]; /* sign + 19 digits + point + up to 6 decimals */

	if (d == 0u) {
		snprintk(num, sizeof(num), "%lld", (long long)val);
	} else {
		snprintk(num, sizeof(num), "%s%lld.%0*lld", (val < 0) ? "-" : "",
			 (long long)(mag / pow10[d]), (int)d, (long long)(mag % pow10[d]));
	}
	jw_key(w, key);
	jw_raw(w, num);
}

void jw_bool(struct jw *w, const char *key, bool val)
{
	jw_key(w, key);
	jw_raw(w, val ? "true" : "false");
}

void jw_obj_open(struct jw *w, const char *key)
{
	if (key != NULL) {
		jw_key(w, key);
	} else if (!w->first) {
		jw_raw(w, ",");
	} else {
		/* first bare object */
	}
	jw_raw(w, "{");
	w->first = true;
}

void jw_obj_close(struct jw *w)
{
	jw_raw(w, "}");
	w->first = false;
}

static int done(const struct jw *w)
{
	return w->overflow ? -ENOSPC : (int)w->len;
}

/* ---- Reports ------------------------------------------------------------------ */

const char *report_ac_name(enum ctl_ac ac)
{
	const char *name = "unknown";

	if (ac == CTL_AC_COOLING) {
		name = "cooling";
	} else if (ac == CTL_AC_OFF) {
		name = "off";
	} else {
		/* nobody told us lately */
	}
	return name;
}

int report_sensor(char *buf, size_t size, const struct app_status *st)
{
	struct jw w;
	char t[24];
	int64_t wear_permille = 0;

	if (g_par.hose_life_revs > 0) {
		wear_permille = (st->hose_usteps * 1000) /
				((int64_t)g_par.hose_life_revs * PUMP_USTEPS_PER_REV);
	}
	timesync_format(g_par.tz_ch, t, sizeof(t));

	jw_init(&w, buf, size);
	jw_obj_open(&w, NULL);
	if (t[0] != '\0') {
		jw_str(&w, "time", t);
	}
	jw_str(&w, "state", ctl_state_name(st->state));
	jw_int(&w, "flow", st->flow_mlh);                    /* mL/h */
	jw_int(&w, "target", st->flow_target_mlh);          /* mL/h */
	jw_dec(&w, "rpm", st->rpm_centi, 2u);
	jw_int(&w, "inflow", st->q_hat_mlh);                 /* mL/h */
	jw_int(&w, "measured", st->last_meas_mlh);           /* mL/h */
	jw_int(&w, "n_meas", st->n_measurements);
	jw_bool(&w, "low", st->low_wet);
	jw_bool(&w, "high", st->high_wet);
	jw_bool(&w, "low_raw", st->low_raw);
	jw_bool(&w, "high_raw", st->high_raw);
	jw_dec(&w, "total", st->total_ul / 1000, 3u);        /* L, from mL */
	jw_int(&w, "hose_rev", st->hose_usteps / PUMP_USTEPS_PER_REV);
	jw_dec(&w, "hose_wear", wear_permille, 1u);          /* % */
	jw_bool(&w, "manual", st->manual);
	jw_int(&w, "manual_q", st->manual_q_mlh);
	jw_int(&w, "manual_left", st->manual_left_s);
	jw_bool(&w, "calibrating", st->calibrating);
	jw_dec(&w, "calib_rev", (st->calib_usteps * 100) / PUMP_USTEPS_PER_REV, 2u);
	jw_bool(&w, "night", st->night);
	jw_bool(&w, "problem", st->problem);
	jw_bool(&w, "sensor_fault", st->sensor_fault);
	jw_str(&w, "fault", ctl_fault_name(st->fault));
	jw_bool(&w, "overflow", st->overflow);
	jw_bool(&w, "float", st->float_wet);
	jw_bool(&w, "ac_dry", st->ac_dry);
	jw_str(&w, "ac", report_ac_name(st->ac));
	jw_bool(&w, "hose_worn", st->hose_worn);
	jw_bool(&w, "muted", st->muted);
	jw_int(&w, "boosts", st->n_boosts);
	jw_int(&w, "emergencies", st->n_emergencies);
	jw_obj_close(&w);
	return done(&w);
}

int report_state(char *buf, size_t size)
{
	struct jw w;
	struct pumpnet_stats ns;
	struct app_status st;
	char t[24];

	pumpnet_get_stats(&ns);
	app_get_status(&st);
	timesync_format(g_par.tz_ch, t, sizeof(t));

	jw_init(&w, buf, size);
	jw_obj_open(&w, NULL);
	if (t[0] != '\0') {
		jw_str(&w, "time", t);
	}
	jw_int(&w, "uptime", k_uptime_get() / MSEC_PER_SEC);
	jw_str(&w, "version", APP_VERSION_STRING);
	jw_str(&w, "ssid", wifi_prov_get_ssid());
	jw_int(&w, "rssi", wifi_prov_get_rssi());
	jw_str(&w, "ip", wifi_prov_get_ip());
	jw_int(&w, "mqtt_connects", ns.mqtt_connects);
	jw_int(&w, "events_dropped", st.events_dropped);
	jw_int(&w, "cycle_overruns", st.cycle_overruns);
	jw_bool(&w, "time_valid", timesync_valid());
	jw_obj_close(&w);
	return done(&w);
}

/* HA rejects the whole message if it has any key it does not know
 * (MQTT_JSON_UPDATE_SCHEMA), so everything else goes in release_summary. */
int report_ota(char *buf, size_t size)
{
	struct jw w;
	struct ota_status o;

	ota_get_status(&o);
	jw_init(&w, buf, size);
	jw_obj_open(&w, NULL);
	jw_str(&w, "installed_version", APP_VERSION_STRING);
	jw_str(&w, "latest_version", o.latest);
	jw_str(&w, "release_summary", o.note);
	if (o.percent >= 0) {
		jw_int(&w, "update_percentage", o.percent);
	} else {
		jw_key(&w, "update_percentage");
		jw_raw(&w, "null");
	}
	jw_bool(&w, "in_progress", o.phase != OTA_IDLE);
	jw_obj_close(&w);
	return done(&w);
}

int report_params(char *buf, size_t size)
{
	struct jw w;
	char num[24];

	jw_init(&w, buf, size);
	jw_obj_open(&w, NULL);
	for (size_t i = 0u; i < params_count(); i++) {
		const struct param_desc *d = params_get(i);

		params_format(d, *d->ptr, num, sizeof(num));
		jw_key(&w, d->name);
		jw_raw(&w, num);
	}
	jw_obj_close(&w);
	return done(&w);
}
