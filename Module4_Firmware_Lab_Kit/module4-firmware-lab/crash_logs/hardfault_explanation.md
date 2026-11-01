# HardFault explanation

The `CFSR` value `0x00008200` has `PRECISERR` (bit 9) and `BFARVALID` (bit 15)
set. This is a precise data bus fault, and `BFAR` contains the address involved.
`HFSR` is `0x40000000`, so `FORCED` (bit 30) indicates that the configurable
fault escalated to a HardFault.

`BFAR` is `0x20020000`, exactly one byte past the end of the RAM region
`0x20000000`–`0x2001FFFF`. In the stacked registers, `R3` is the log buffer
start (`0x2001FF00`), `R2` is its size (`0x100`, or 256 bytes), and `R0` is
`0x20020000`, the invalid pointer equal to `start + size`. The final log line
also says the 256-byte buffer was full. Together these indicate an off-by-one
write past the end of the log buffer.

The map file places PC `0x08001A3C` inside `log_append` and LR `0x08001B5D`
(with the Thumb bit removed) inside `main_loop`. Thus the faulting operation
was in `log_append`, called from `main_loop`. The PC, map file, fault registers,
and full-buffer log agree; confidence in this diagnosis is high.
