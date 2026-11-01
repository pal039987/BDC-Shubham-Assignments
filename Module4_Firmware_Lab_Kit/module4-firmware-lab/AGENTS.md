# TMPX-1 firmware lab

## Target
- Cortex-M4, C99, no heap (no malloc), no RTOS
- Use stdint.h fixed-width types (uint8_t, uint16_t, int32_t)
- Never invent register addresses or bit positions: use datasheet/ only

## Layout
- datasheet/      register map CSV and sensor notes (the source of truth)
- firmware/       C headers and driver code
- host/, sim/     Python link to the sensor and a simulated device
- tests/          pytest tests (run: pytest -q)
- tools/          helper scripts

## Rules
- Python: standard library plus pyserial and pytest only
- No unbounded wait loops in C; every wait has a timeout
- Every I2C call checks its return value

## Before you finish
- C: gcc -std=c99 -Wall -Wextra -Ifirmware/include -c <file> must give no warnings
- Python: pytest -q must pass
