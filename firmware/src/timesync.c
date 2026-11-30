#include "timesync.h"

#include <time.h>

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/net/sntp.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/clock.h>
#include <zephyr/sys/timeutil.h>

LOG_MODULE_REGISTER(timesync, LOG_LEVEL_INF);

/* Sanity bound on an NTP answer (a fact, not a setting): 2025-01-01. */
#define MIN_VALID_UNIX 1735689600LL

static atomic_t valid;

int timesync_now(const char *server)
{
	struct sntp_time t;
	int err = sntp_simple(server, CONFIG_PUMP_NTP_TIMEOUT_MS, &t);

	if (err) {
		LOG_WRN("NTP %s failed (%d)", server, err);
		return err;
	}
	if ((int64_t)t.seconds < MIN_VALID_UNIX) {
		LOG_WRN("NTP %s returned an implausible time", server);
		return -ERANGE;
	}

	struct timespec ts = {
		.tv_sec = (time_t)t.seconds,
		.tv_nsec = (long)(((uint64_t)t.fraction * 1000000000ULL) >> 32),
	};

	err = sys_clock_settime(SYS_CLOCK_REALTIME, &ts);
	if (err) {
		return err;
	}
	if (!atomic_set(&valid, 1)) {
		LOG_INF("clock set from %s", server);
	}
	return 0;
}

bool timesync_valid(void)
{
	return atomic_get(&valid) != 0;
}

/* Seconds per hundredth of an hour. */
#define S_PER_CH 36

static bool local_tm(int32_t tz_ch, struct tm *tm)
{
	struct timespec ts;
	bool ok = false;

	if (timesync_valid() && (sys_clock_gettime(SYS_CLOCK_REALTIME, &ts) == 0)) {
		const time_t t = ts.tv_sec + ((time_t)tz_ch * S_PER_CH);

		ok = (gmtime_r(&t, tm) != NULL);
	}
	return ok;
}

bool timesync_local_ch(int32_t tz_ch, int32_t *ch_of_day)
{
	struct tm tm;
	const bool ok = local_tm(tz_ch, &tm);

	if (ok) {
		const int32_t s_of_day = (tm.tm_hour * 3600) + (tm.tm_min * 60) + tm.tm_sec;

		*ch_of_day = s_of_day / S_PER_CH;
	}
	return ok;
}

void timesync_format(int32_t tz_ch, char *buf, size_t len)
{
	struct tm tm;

	if (!local_tm(tz_ch, &tm)) {
		buf[0] = '\0';
	} else {
		snprintk(buf, len, "%04d-%02d-%02dT%02d:%02d:%02d", tm.tm_year + 1900,
			 tm.tm_mon + 1, tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec);
	}
}

bool timesync_in_window(int32_t t_ch, int32_t start_ch, int32_t end_ch)
{
	bool inside;

	if (start_ch == end_ch) {
		inside = false;
	} else if (start_ch < end_ch) {
		inside = (t_ch >= start_ch) && (t_ch < end_ch);
	} else {
		inside = (t_ch >= start_ch) || (t_ch < end_ch); /* wraps midnight */
	}
	return inside;
}
