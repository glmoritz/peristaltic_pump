/*
 * TMC2209 registers over its single-wire UART (docs/electronics.md §5):
 * GPIO5 TX -> 1k -> PDN_UART, GPIO10 RX = PDN_UART. Diagnostics only: the
 * motor still runs on STEP/EN, with the current set on the VREF pot.
 *
 * Every call blocks for a few ms. Shell or store threads only, never the
 * control thread.
 */

#ifndef TMC2209_H_
#define TMC2209_H_

#include <stdbool.h>
#include <stdint.h>

/* IOIN.VERSION of a TMC2209. */
#define TMC2209_VERSION 0x21u

struct tmc2209_status {
	uint32_t gconf;      /* GCONF, raw */
	uint32_t gstat;      /* GSTAT, raw: bit 0 reset, 1 driver error, 2 charge pump low */
	uint32_t ioin;       /* IOIN, raw */
	uint32_t drv_status; /* DRV_STATUS, raw */
	uint32_t mscnt;      /* position in the sine table, 0..1023: 32 per 1/8 step */
	uint8_t ifcnt;       /* valid writes received, wraps at 256 */
	uint8_t version;     /* chip version, TMC2209_VERSION */
	bool enn;            /* level of the EN pin (high = motor off) */
	bool ms1;            /* level of the MS1 pin */
	bool ms2;            /* level of the MS2 pin */
	bool step;           /* level of the STEP pin */
	bool dir;            /* level of the DIR pin */
};

/*
 * Read all the registers above.
 * 0 = ok, -ENODEV = UART not ready, -EIO = our own bytes did not come back
 * (or came back damaged), -EAGAIN = they did, but the driver did not answer.
 */
int tmc2209_read_status(struct tmc2209_status *st);

/*
 * Write GCONF with pdn_disable set (right for a UART-connected PDN pin) and
 * the other bits unchanged, and check that the driver counted the write.
 * -EBADMSG = it did not. Other errors as above.
 */
int tmc2209_write_test(void);

/*
 * Read IOIN at another node address (0..3 = MS1 + 2 * MS2), to find a driver
 * whose MS pins are not low. Errors as above.
 */
int tmc2209_probe(uint8_t addr, uint32_t *ioin);

#endif /* TMC2209_H_ */
