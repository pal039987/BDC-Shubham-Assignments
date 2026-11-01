/*
 * i2c_hal.h - minimal I2C hardware abstraction layer (HAL) for the labs.
 *
 * This file is provided. It only declares the functions; the real versions
 * come from your board's vendor library. In Lab 4.2 the driver is compiled
 * with "gcc -c", which checks the code without needing these bodies.
 */
#ifndef I2C_HAL_H
#define I2C_HAL_H

#include <stdint.h>

typedef enum {
    HAL_OK = 0,      /* transfer finished */
    HAL_ERROR = 1,   /* bus error or no acknowledge from the device */
    HAL_TIMEOUT = 2  /* transfer did not finish within timeout_ms */
} hal_status_t;

/* Write len bytes to register reg of the device at dev_addr. */
hal_status_t i2c_write_reg(uint8_t dev_addr, uint8_t reg,
                           const uint8_t *data, uint16_t len,
                           uint32_t timeout_ms);

/* Read len bytes from register reg of the device at dev_addr. */
hal_status_t i2c_read_reg(uint8_t dev_addr, uint8_t reg,
                          uint8_t *data, uint16_t len,
                          uint32_t timeout_ms);

/* Milliseconds since start-up. Use it to build timeouts; never spin forever. */
uint32_t hal_get_tick_ms(void);

#endif /* I2C_HAL_H */
