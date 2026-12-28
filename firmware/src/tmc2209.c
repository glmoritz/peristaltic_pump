/* TMC2209 register access, on Zephyr's TMC UART datagram helper. */

#include <errno.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/util.h>

#include <adi_tmc_uart.h>

#include "tmc2209.h"

/* Node address: MS1 and MS2 are open, i.e. low. */
#define TMC_ADDR 0u

/* Registers (TMC2209 datasheet, chapter 5). */
#define REG_GCONF      0x00u
#define REG_GSTAT      0x01u
#define REG_IFCNT      0x02u
#define REG_IOIN       0x06u
#define REG_MSCNT      0x6Au
#define REG_DRV_STATUS 0x6Fu

#define GCONF_PDN_DISABLE BIT(6)

#define IOIN_ENN  BIT(0)
#define IOIN_MS1  BIT(2)
#define IOIN_MS2  BIT(3)
#define IOIN_STEP BIT(7)
#define IOIN_DIR  BIT(9)

#define IOIN_VERSION_MASK GENMASK(31, 24)
#define IFCNT_MASK        GENMASK(7, 0)
#define MSCNT_MASK        GENMASK(9, 0)

static const struct device *const uart = DEVICE_DT_GET(DT_ALIAS(pump_driver_uart));

static int reg_read(uint8_t reg, uint32_t *val)
{
	return tmc_uart_read_register(uart, TMC_ADDR, reg, val);
}

int tmc2209_read_status(struct tmc2209_status *st)
{
	uint32_t ifcnt = 0u;
	int err = 0;

	*st = (struct tmc2209_status){0};
	if (!device_is_ready(uart)) {
		return -ENODEV;
	}

	const struct {
		uint8_t reg;
		uint32_t *val;
	} regs[] = {
		{REG_IOIN, &st->ioin},   {REG_GCONF, &st->gconf},
		{REG_GSTAT, &st->gstat}, {REG_DRV_STATUS, &st->drv_status},
		{REG_MSCNT, &st->mscnt}, {REG_IFCNT, &ifcnt},
	};

	for (size_t i = 0u; (i < ARRAY_SIZE(regs)) && (err == 0); i++) {
		err = reg_read(regs[i].reg, regs[i].val);
	}
	if (err != 0) {
		return err;
	}

	st->mscnt &= MSCNT_MASK;
	st->ifcnt = (uint8_t)(ifcnt & IFCNT_MASK);
	st->version = (uint8_t)FIELD_GET(IOIN_VERSION_MASK, st->ioin);
	st->enn = (st->ioin & IOIN_ENN) != 0u;
	st->ms1 = (st->ioin & IOIN_MS1) != 0u;
	st->ms2 = (st->ioin & IOIN_MS2) != 0u;
	st->step = (st->ioin & IOIN_STEP) != 0u;
	st->dir = (st->ioin & IOIN_DIR) != 0u;
	return 0;
}

int tmc2209_probe(uint8_t addr, uint32_t *ioin)
{
	if (!device_is_ready(uart)) {
		return -ENODEV;
	}
	return tmc_uart_read_register(uart, addr, REG_IOIN, ioin);
}

int tmc2209_write_test(void)
{
	uint32_t before = 0u; /* IFCNT before the write */
	uint32_t after = 0u;  /* IFCNT after it */
	uint32_t gconf = 0u;
	int err = 0;

	if (!device_is_ready(uart)) {
		return -ENODEV;
	}
	err = reg_read(REG_GCONF, &gconf);
	if (err == 0) {
		err = reg_read(REG_IFCNT, &before);
	}
	if (err == 0) {
		err = tmc_uart_write_register(uart, TMC_ADDR, REG_GCONF,
					      gconf | GCONF_PDN_DISABLE);
	}
	if (err == 0) {
		err = reg_read(REG_IFCNT, &after);
	}
	if ((err == 0) && (((after - before) & IFCNT_MASK) != 1u)) {
		err = -EBADMSG;
	}
	return err;
}
