/* Wall-clock time from NTP (the C3 has no battery RTC), for night mode. */

#ifndef PUMP_TIMESYNC_H_
#define PUMP_TIMESYNC_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* One SNTP query; sets the realtime clock. Blocks up to a few seconds:
 * network thread only. */
int timesync_now(const char *server);

/* The realtime clock has been set since boot. */
bool timesync_valid(void);

/* Local time of day in hundredths of an hour [0, 2400), for a UTC offset
 * in hundredths of an hour (-300 = UTC-3). False if the clock is not set.
 * Never blocks: the control thread calls it. */
bool timesync_local_ch(int32_t tz_ch, int32_t *ch_of_day);

/* "2026-11-28T22:15:03" local time, or "" when not set. */
void timesync_format(int32_t tz_ch, char *buf, size_t len);

/* t inside [start, end), wrapping midnight when start > end; never when
 * start == end. All in hundredths of an hour. */
bool timesync_in_window(int32_t t_ch, int32_t start_ch, int32_t end_ch);

#endif /* PUMP_TIMESYNC_H_ */
