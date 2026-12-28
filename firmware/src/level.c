/*
 * Level sensor debounce: a sensor must hold a new state for
 * CONFIG_PUMP_DEBOUNCE_MS before it counts (ripples on the water surface).
 */

#include "level.h"

#include <zephyr/kernel.h>

#include "hw.h"

struct debounced {
	bool raw;          /* last sample */
	bool stable;       /* debounced state */
	int64_t since_ms;  /* the raw state has held since */
	bool primed;       /* first sample taken */
};

static struct debounced low;  /* L sensor */
static struct debounced high; /* H sensor */
static struct debounced flt;  /* overflow float (optional) */

static void debounce(struct debounced *s, bool raw, int64_t now_ms)
{
	if (!s->primed) {
		/* First sample: trust it, so boot does not wait for the debounce. */
		*s = (struct debounced){ raw, raw, now_ms, true };
	} else {
		if (raw != s->raw) {
			s->raw = raw;
			s->since_ms = now_ms;
		}
		if ((s->stable != s->raw) && (now_ms - s->since_ms >= CONFIG_PUMP_DEBOUNCE_MS)) {
			s->stable = s->raw;
		}
	}
}

int level_init(void)
{
	return level_hw_init();
}

void level_sample(int64_t now_ms)
{
	bool l = false;
	bool h = false;
	bool f = false;

	level_hw_read(&l, &h, &f);
	debounce(&low, l, now_ms);
	debounce(&high, h, now_ms);
	debounce(&flt, f, now_ms);
}

bool level_low_wet(void)
{
	return low.stable;
}

bool level_high_wet(void)
{
	return high.stable;
}

bool level_float_wet(void)
{
	return flt.stable;
}

bool level_low_raw(void)
{
	return low.raw;
}

bool level_high_raw(void)
{
	return high.raw;
}
