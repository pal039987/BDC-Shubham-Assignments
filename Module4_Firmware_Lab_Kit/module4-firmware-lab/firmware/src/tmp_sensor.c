#include <stddef.h>

#include "i2c_hal.h"
#include "tmp_sensor.h"
#include "tmp_sensor_regs.h"

#define TMP_TRANSFER_TIMEOUT_MS 100u

tmp_status_t tmp_sensor_init(void)
{
    const uint8_t enable = (uint8_t)TMP_CTRL_ENABLE;

    if (i2c_write_reg(TMP_I2C_ADDR, (uint8_t)TMP_CTRL_OFFSET, &enable,
                      1u, TMP_TRANSFER_TIMEOUT_MS) != HAL_OK) {
        return TMP_ERR_I2C;
    }

    return TMP_OK;
}

tmp_status_t tmp_sensor_read_celsius(int32_t *milli_celsius)
{
    uint8_t status = 0u;
    uint8_t data[2] = {0u, 0u};
    uint16_t raw_data;
    int32_t signed_data;
    uint32_t start_ms;
    uint32_t elapsed_ms;
    uint32_t remaining_ms;

    if (milli_celsius == NULL) {
        return TMP_ERR_ARG;
    }

    start_ms = hal_get_tick_ms();
    for (;;) {
        elapsed_ms = (uint32_t)(hal_get_tick_ms() - start_ms);
        if (elapsed_ms >= TMP_TRANSFER_TIMEOUT_MS) {
            return TMP_ERR_TIMEOUT;
        }
        remaining_ms = TMP_TRANSFER_TIMEOUT_MS - elapsed_ms;
        if (i2c_read_reg(TMP_I2C_ADDR, (uint8_t)TMP_STATUS_OFFSET, &status,
                         1u, remaining_ms) != HAL_OK) {
            return TMP_ERR_I2C;
        }
        if ((status & (uint8_t)TMP_STATUS_DATA_READY) != 0u) {
            break;
        }
    }

    elapsed_ms = (uint32_t)(hal_get_tick_ms() - start_ms);
    if (elapsed_ms >= TMP_TRANSFER_TIMEOUT_MS) {
        return TMP_ERR_TIMEOUT;
    }
    remaining_ms = TMP_TRANSFER_TIMEOUT_MS - elapsed_ms;
    if (i2c_read_reg(TMP_I2C_ADDR, (uint8_t)TMP_DATA_OFFSET, data, 2u,
                     remaining_ms) != HAL_OK) {
        return TMP_ERR_I2C;
    }

    raw_data = (uint16_t)(((uint16_t)data[0] << 8u) | (uint16_t)data[1]);
    signed_data = ((raw_data & 0x8000u) != 0u)
                      ? (int32_t)raw_data - 65536
                      : (int32_t)raw_data;
    if (signed_data < -5120 || signed_data > 16000) {
        return TMP_ERR_RANGE;
    }

    *milli_celsius = (signed_data * 1000) / 128;
    return TMP_OK;
}
