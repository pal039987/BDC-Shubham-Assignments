/*
 * tmp_sensor.h - public interface of the TMPX-1 driver.
 *
 * This file is provided. In Lab 4.2 Copilot writes firmware/src/tmp_sensor.c
 * to implement these two functions.
 */
#ifndef TMP_SENSOR_H
#define TMP_SENSOR_H

#include <stdint.h>

#define TMP_I2C_ADDR 0x48u          /* from datasheet/TMPX1_notes.md */

typedef enum {
    TMP_OK = 0,
    TMP_ERR_I2C = 1,        /* the I2C transfer failed */
    TMP_ERR_TIMEOUT = 2,    /* no reading within 100 ms */
    TMP_ERR_RANGE = 3,      /* reading outside -40.0 to +125.0 degrees C */
    TMP_ERR_ARG = 4         /* a NULL pointer was passed in */
} tmp_status_t;

/* Turn the sensor on (set CTRL.ENABLE). */
tmp_status_t tmp_sensor_init(void);

/* Read the temperature in thousandths of a degree C (23500 = 23.5 C). */
tmp_status_t tmp_sensor_read_celsius(int32_t *milli_celsius);

#endif /* TMP_SENSOR_H */
