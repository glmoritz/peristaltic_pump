/*
 * Glue between plain integers in units and libfixmath's fix16_t.
 *
 * The arithmetic is libfixmath's (fix16_smul, fix16_sadd, ...) and Zephyr's
 * (DIV_ROUND_CLOSEST, CLAMP). This file only adds the few conversions this
 * firmware needs between them.
 */

#ifndef PUMP_FXUTIL_H_
#define PUMP_FXUTIL_H_

#include <stdint.h>

#include <fix16.h>
#include <zephyr/sys/util.h>

/** Saturate a 64-bit intermediate to int32_t. */
static inline int32_t sat_i32(int64_t v)
{
	return (int32_t)CLAMP(v, (int64_t)INT32_MIN, (int64_t)INT32_MAX);
}

/** Kconfig per-mille (no fractions there) -> fix16_t: 1250 -> 1.25. */
static inline fix16_t fix16_from_permille(int32_t permille)
{
	return fix16_div(fix16_from_int(permille), fix16_from_int(1000));
}

/** Integer quantity -> fix16_t, saturated to the fix16_t range. */
static inline fix16_t fix16_from_int_sat(int64_t v)
{
	return fix16_from_int((int)CLAMP(v, (int64_t)-32767, (int64_t)32767));
}

/** Integer quantity times a gain, rounded: x * k (|x| < 32768). */
static inline int32_t scale_by(int32_t x, fix16_t k)
{
	return (int32_t)fix16_to_int(fix16_smul(fix16_from_int_sat(x), k));
}

#endif /* PUMP_FXUTIL_H_ */
