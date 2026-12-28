#include "params.h"

#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/settings/settings.h>
#include <zephyr/sys/atomic.h>

#include "fxutil.h"

LOG_MODULE_REGISTER(params, LOG_LEVEL_INF);

struct app_params g_par;
struct app_state g_state;

static atomic_t generation;

#define P_INT(field, label, unit, dec, lo, hi, st)                                             \
	{ #field, label, unit, &g_par.field, PARAM_INT, dec, lo, hi, st }
#define C_INT(field, label, unit, lo, hi, st)                                                  \
	{ #field, label, unit, &g_par.ctl.field, PARAM_INT, 0, lo, hi, st }
#define C_FIX(field, label, lo_pm, hi_pm)                                                      \
	{ #field, label, "", &g_par.ctl.field, PARAM_FIX16, 3, lo_pm, hi_pm, 10 }
#define P_BOOL(field, label) { #field, label, "", &g_par.field, PARAM_BOOL, 0, 0, 1, 1 }

/*
 * The table. For PARAM_FIX16 min/max/step are in per-mille here and turned
 * into fix16 once in params_init() (Kconfig and C initialisers have no
 * fractions, and libfixmath's F16() would use floating point).
 */
static struct param_desc descs[] = {
	C_INT(v_lh_ml, "Volume L to H", "mL", 5, 500, 1),
	C_FIX(k_lo, "Fill factor", 300, 990),
	C_FIX(k_hi, "Drain factor", 1010, 3000),
	C_FIX(k_hwet, "Drain factor, H wet", 1010, 5000),
	C_INT(q_min_mlh, "Inflow estimate floor", "mL/h", 10, 1000, 10),
	C_INT(q_hat_max_mlh, "Inflow estimate ceiling", "mL/h", 500, 10000, 10),
	C_INT(q_emerg_mlh, "Emergency flow", "mL/h", 1000, 30000, 100),
	C_INT(q_safe_mlh, "Sensor fault flow", "mL/h", 100, 10000, 10),
	C_FIX(ema_alpha, "Estimate smoothing", 10, 1000),
	C_FIX(boost_factor, "Boost factor", 1050, 4000),
	C_FIX(idle_factor, "Idle factor", 100, 1000),
	C_INT(night_cap_mlh, "Night cap", "mL/h", 0, 10000, 10),
	C_INT(v_below_l_ml, "Volume below L before idle", "mL", 5, 200, 1),
	C_INT(max_boosts, "Boosts before emergency", "", 0, 10, 1),
	C_INT(t_drain_s, "Boost delay", "s", 10, 3600, 1),
	C_INT(t_fail_s, "Problem delay", "s", 10, 3600, 1),
	C_INT(t_idle_s, "Idle timeout", "s", 10, 86400, 1),
	C_INT(v_dry_ml, "Dry-out volume", "mL", 0, 500, 5),
	C_INT(q_dry_mlh, "Dry-out flow", "mL/h", 100, 10000, 50),
	C_INT(t_dry_delay_s, "Dry-out delay", "s", 60, 86400, 60),
	C_INT(t_sensor_fault_s, "Sensor fault delay", "s", 5, 3600, 1),
	C_INT(q_in_max_mlh, "Guard: largest inflow", "mL/h", 0, 10000, 50),
	C_FIX(k_guard, "Guard: weakest pump", 300, 1000),
	C_INT(v_above_h_ml, "Volume H to lid", "mL", 30, 500, 1),
	C_INT(v_fill_max_ml, "Guard: end of fill", "mL", 5, 200, 1),
	C_INT(t_h_check_s, "High sensor check interval", "s", 0, 604800, 3600),
	C_INT(q_blind_mlh, "Blind flow", "mL/h", 0, 10000, 50),
	C_INT(t_ac_dry_s, "No-water warning delay", "s", 60, 86400, 60),
	C_INT(t_dry_ac_off_s, "Dry-out delay, AC off", "s", 60, 86400, 60),
	P_BOOL(float_fitted, "Overflow float fitted"),
	/* Stored in uL, shown in mL: "v_rev_ml 1.7" stores 1700. */
	{ "v_rev_ml", "Volume per revolution", "mL", &g_par.v_rev_ul, PARAM_INT, 3, 100,
	  20000, 10 },
	P_INT(ramp_mlh_s, "Ramp rate", "mL/h/s", 0, 10, 10000, 10),
	P_INT(ramp_fast_mlh_s, "Emergency ramp rate", "mL/h/s", 0, 10, 100000, 100),
	P_INT(hose_life_revs, "Hose life", "rev", 0, 0, 1000000000, 1000),
	P_BOOL(night_sched, "Night schedule"),
	P_BOOL(quiet, "Quiet now"),
	/* Hours, stored in hundredths: "night_start_h 22.5" stores 2250. */
	{ "night_start_h", "Night start", "h", &g_par.night_start_ch, PARAM_INT, 2, 0, 2400, 25 },
	{ "night_end_h", "Night end", "h", &g_par.night_end_ch, PARAM_INT, 2, 0, 2400, 25 },
	{ "tz_h", "UTC offset", "h", &g_par.tz_ch, PARAM_INT, 2, -1200, 1400, 50 },
	P_INT(tele_period_s, "Telemetry period", "s", 0, 10, 3600, 1),
};

static void defaults(void)
{
	ctl_params_default(&g_par.ctl);
	g_par.v_rev_ul = CONFIG_PUMP_DEF_V_REV_UL;
	g_par.ramp_mlh_s = CONFIG_PUMP_DEF_RAMP_MLH_S;
	g_par.ramp_fast_mlh_s = CONFIG_PUMP_DEF_RAMP_FAST_MLH_S;
	g_par.hose_life_revs = CONFIG_PUMP_DEF_HOSE_LIFE_REVS;
	g_par.night_sched = 0;
	g_par.quiet = 0;
	g_par.night_start_ch = CONFIG_PUMP_DEF_NIGHT_START_CH;
	g_par.night_end_ch = CONFIG_PUMP_DEF_NIGHT_END_CH;
	g_par.tz_ch = CONFIG_PUMP_DEF_TZ_CH;
	g_par.float_fitted = IS_ENABLED(CONFIG_PUMP_DEF_FLOAT_FITTED) ? 1 : 0;
	g_par.tele_period_s = CONFIG_PUMP_DEF_TELE_PERIOD_S;

	g_state.q_hat_mlh = CONFIG_PUMP_DEF_Q_HAT_MLH;
	g_state.total_ul = 0;
	g_state.hose_usteps = 0;
}

/* Per-mille ranges of the gains -> fix16, once. */
static void gains_to_fix16(void)
{
	for (size_t i = 0; i < ARRAY_SIZE(descs); i++) {
		struct param_desc *d = &descs[i];

		if (d->kind == PARAM_FIX16) {
			d->min = fix16_from_permille(d->min);
			d->max = fix16_from_permille(d->max);
			d->step = fix16_from_permille(d->step);
		}
	}
}

size_t params_count(void)
{
	return ARRAY_SIZE(descs);
}

const struct param_desc *params_get(size_t i)
{
	return (i < ARRAY_SIZE(descs)) ? &descs[i] : NULL;
}

uint32_t params_generation(void)
{
	return (uint32_t)atomic_get(&generation);
}

const struct param_desc *params_find(const char *name)
{
	const struct param_desc *found = NULL;

	for (size_t i = 0; (i < ARRAY_SIZE(descs)) && (found == NULL); i++) {
		if (strcasecmp(descs[i].name, name) == 0) {
			found = &descs[i];
		}
	}
	return found;
}

void params_format(const struct param_desc *d, int32_t v, char *buf, size_t len)
{
	if (d->kind == PARAM_FIX16) {
		char tmp[16]; /* fix16_to_str writes at most "-32768.000" + NUL */

		fix16_to_str(v, tmp, 3);
		snprintk(buf, len, "%s", tmp);
	} else if ((d->kind == PARAM_INT) && (d->decimals > 0u)) {
		/* Integer scaled by 10^decimals, printed with integers only. */
		const int32_t scale = (d->decimals == 3u) ? 1000 : ((d->decimals == 2u) ? 100 : 10);
		const int64_t mag = (v < 0) ? -(int64_t)v : (int64_t)v;

		snprintk(buf, len, "%s%lld.%0*lld", (v < 0) ? "-" : "", mag / scale,
			 (int)d->decimals, mag % scale);
	} else {
		snprintk(buf, len, "%d", v);
	}
}

static int parse_bool(const struct param_desc *d, const char *s, int32_t *v)
{
	int rc = 0;

	if (!strcasecmp(s, "1") || !strcasecmp(s, "on") || !strcasecmp(s, "true")) {
		*v = 1;
	} else if (!strcasecmp(s, "0") || !strcasecmp(s, "off") || !strcasecmp(s, "false")) {
		*v = 0;
	} else if (!strcasecmp(s, "toggle") || !strcasecmp(s, "2")) {
		*v = (*d->ptr != 0) ? 0 : 1;
	} else {
		rc = -EINVAL;
	}
	return rc;
}

/* Text -> stored representation. */
static int parse_value(const struct param_desc *d, const char *s, int32_t *v)
{
	int rc = -EINVAL;

	if (d->kind == PARAM_BOOL) {
		rc = parse_bool(d, s, v);
	} else if ((d->kind == PARAM_FIX16) || (d->decimals > 0u)) {
		/* A decimal number: libfixmath parses it without float. */
		const fix16_t f = fix16_from_str(s);

		if (f != fix16_overflow) {
			if (d->kind == PARAM_FIX16) {
				*v = f;
			} else {
				const int32_t scale = (d->decimals == 3u) ? 1000
						    : ((d->decimals == 2u) ? 100 : 10);

				*v = (int32_t)fix16_to_int(fix16_smul(f, fix16_from_int(scale)));
			}
			rc = 0;
		}
	} else {
		char *end = NULL;
		const long n = strtol(s, &end, 10);

		if ((end != s) && (*end == '\0') && (n >= INT32_MIN) && (n <= INT32_MAX)) {
			*v = (int32_t)n;
			rc = 0;
		}
	}
	if ((rc == 0) && ((*v < d->min) || (*v > d->max))) {
		rc = -EINVAL;
	}
	return rc;
}

int params_set(const char *name, const char *value)
{
	const struct param_desc *d = params_find(name);
	int32_t v = 0;
	int rc = -ENOENT;

	if (d != NULL) {
		rc = parse_value(d, value, &v);
	}
	if (rc == 0) {
		char key[48];

		*d->ptr = v; /* one aligned word: the control thread sees old or new */
		atomic_inc(&generation);
		snprintk(key, sizeof(key), "pump/p/%s", d->name);
		rc = settings_save_one(key, &v, sizeof(v));
	}
	return rc;
}

int params_save_state(const struct app_state *s)
{
	int err = settings_save_one("pump/s/q_hat_mlh", &s->q_hat_mlh, sizeof(s->q_hat_mlh));

	if (err == 0) {
		err = settings_save_one("pump/s/total_ul", &s->total_ul, sizeof(s->total_ul));
	}
	if (err == 0) {
		err = settings_save_one("pump/s/hose_usteps", &s->hose_usteps,
					sizeof(s->hose_usteps));
	}
	return err;
}

static int load_value(size_t len, settings_read_cb read_cb, void *cb_arg, void *dst, size_t size)
{
	int rc = -EINVAL;

	if (len == size) {
		rc = (read_cb(cb_arg, dst, size) == (ssize_t)size) ? 0 : -EIO;
	}
	return rc;
}

static int h_set(const char *key, size_t len, settings_read_cb read_cb, void *cb_arg)
{
	const char *next = NULL;
	int rc = 0;

	if (settings_name_steq(key, "p", &next) && (next != NULL)) {
		const struct param_desc *d = params_find(next);
		int32_t v = 0;

		if (d == NULL) {
			LOG_WRN("stored tunable %s is unknown, ignored", next);
		} else if ((load_value(len, read_cb, cb_arg, &v, sizeof(v)) == 0) && (v >= d->min) &&
			   (v <= d->max)) {
			*d->ptr = v;
		} else {
			LOG_WRN("stored tunable %s is invalid, default kept", next);
		}
	} else if (settings_name_steq(key, "s/q_hat_mlh", NULL)) {
		rc = load_value(len, read_cb, cb_arg, &g_state.q_hat_mlh, sizeof(g_state.q_hat_mlh));
	} else if (settings_name_steq(key, "s/total_ul", NULL)) {
		rc = load_value(len, read_cb, cb_arg, &g_state.total_ul, sizeof(g_state.total_ul));
	} else if (settings_name_steq(key, "s/hose_usteps", NULL)) {
		rc = load_value(len, read_cb, cb_arg, &g_state.hose_usteps,
				sizeof(g_state.hose_usteps));
	} else {
		/* an old key: ignore */
	}
	return rc;
}

SETTINGS_STATIC_HANDLER_DEFINE(pump, "pump", NULL, h_set, NULL, NULL);

int params_init(void)
{
	int err;

	defaults();
	gains_to_fix16();

	err = settings_subsys_init();
	if (err != 0) {
		LOG_ERR("settings init failed (%d), running on defaults", err);
	} else {
		err = settings_load_subtree("pump");
		if (err != 0) {
			LOG_ERR("settings load failed (%d)", err);
		}
	}
	LOG_INF("q_hat %d mL/h, total %lld mL, hose %lld microsteps", g_state.q_hat_mlh,
		g_state.total_ul / 1000, g_state.hose_usteps);
	return err;
}
