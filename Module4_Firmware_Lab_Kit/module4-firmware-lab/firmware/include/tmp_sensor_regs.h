/* Generated from datasheet/tmp_sensor_regs.csv and TMPX1_notes.md. */
#ifndef TMP_SENSOR_REGS_H
#define TMP_SENSOR_REGS_H

#include <stdint.h>

#define TMP_BASE 0x40005400u

#define TMP_CTRL_OFFSET 0x00u
#define TMP_CTRL_REG (*(volatile uint32_t *)(TMP_BASE + TMP_CTRL_OFFSET))
#define TMP_CTRL_MASK 0xFFu

#define TMP_STATUS_OFFSET 0x04u
#define TMP_STATUS_REG (*(volatile uint32_t *)(TMP_BASE + TMP_STATUS_OFFSET))
#define TMP_STATUS_MASK 0xFu

#define TMP_DATA_OFFSET 0x10u
#define TMP_DATA_REG (*(volatile uint32_t *)(TMP_BASE + TMP_DATA_OFFSET))
#define TMP_DATA_MASK 0xFFFFu

#define TMP_CTRL_ENABLE (1u << 0u)
#define TMP_STATUS_DATA_READY (1u << 0u)

#endif /* TMP_SENSOR_REGS_H */
