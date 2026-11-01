# TMPX-1 temperature sensor: notes for the labs

TMPX-1 is a made-up sensor used only for this training. The values below are
examples, not taken from a real part. Treat this file as "the datasheet".

## Where the registers live

| Item | Value |
| --- | --- |
| Peripheral base address (memory-mapped access) | `0x40005400` |
| I2C device address (I2C access) | `0x48` |
| Register map | `tmp_sensor_regs.csv` (same folder) |

The register offsets in the CSV work both ways: added to the base address for
memory-mapped access, or used as the register number over I2C.

## Registers

| Register | Offset | Bits | Access | Meaning |
| --- | --- | --- | --- | --- |
| CTRL | 0x00 | 0-7 | Read/write | Bit 0 = ENABLE (1 turns the sensor on). Other bits: write 0. |
| STATUS | 0x04 | 0-3 | Read only | Bit 0 = DATA_READY (1 when a new reading is waiting). |
| DATA | 0x10 | 0-15 | Read only | Temperature as a signed 16-bit number, in steps of 1/128 °C. |

## Converting DATA to temperature

`temperature in °C = (signed 16-bit DATA value) / 128`

Examples: `0x0BC0` (3008) = 23.5 °C, `0xFB00` (-1280) = -10.0 °C.

Over I2C, DATA is read as 2 bytes, **most significant byte first**.

## Working range

The sensor measures from **-40.0 °C to +125.0 °C**. A value outside this range
means a fault and must be reported as an error, never passed on as a reading.

## Timing

After setting ENABLE, the first reading is ready within **50 ms**. Code must
never wait forever: give up and return a timeout error after 100 ms.
