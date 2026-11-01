"""Find which function or variable an address belongs to, using the map file.

The linker's map file lists where every function and variable was placed.
After a crash, use it to turn a bare address (PC, LR, BFAR) into a name.

Usage:
  python tools/find_symbol.py crash_logs/firmware.map 0x08001A3C
  python tools/find_symbol.py crash_logs/firmware.map 0x08001B5D 0x20020000
"""
import re
import sys

SECTION = re.compile(r"^\s*\.(?:text|bss|data|rodata)\.(\w+)\s*$")
SECTION_INLINE = re.compile(r"^\s*\.(?:text|bss|data|rodata)\.(\w+)\s+0x([0-9a-fA-F]+)\s+0x([0-9a-fA-F]+)\s+(\S+)")
PLACEMENT = re.compile(r"^\s+0x([0-9a-fA-F]+)\s+0x([0-9a-fA-F]+)\s+(\S+)")
REGION = re.compile(r"^(\w+)\s+0x([0-9a-fA-F]+)\s+0x([0-9a-fA-F]+)")


def parse(path: str):
    symbols, regions, pending = [], {}, None
    for line in open(path, encoding="utf-8"):
        m = REGION.match(line)
        if m and m.group(1) in ("FLASH", "RAM"):
            regions[m.group(1)] = (int(m.group(2), 16), int(m.group(3), 16))
            continue
        m = SECTION_INLINE.match(line)
        if m:
            symbols.append((m.group(1), int(m.group(2), 16), int(m.group(3), 16), m.group(4)))
            continue
        m = SECTION.match(line)
        if m:
            pending = m.group(1)
            continue
        m = PLACEMENT.match(line)
        if m and pending:
            symbols.append((pending, int(m.group(1), 16), int(m.group(2), 16), m.group(3)))
            pending = None
    return symbols, regions


def explain(addr_text: str, symbols, regions) -> str:
    raw = int(addr_text, 16)
    addr = raw & ~1 if raw < 0x20000000 else raw   # code addresses may carry the Thumb bit
    note = " (Thumb bit removed)" if addr != raw else ""
    for name, start, size, obj in symbols:
        if start <= addr < start + size:
            return f"0x{raw:08X}{note} is inside {name} (0x{start:08X} to 0x{start + size - 1:08X}), from {obj}"
    region_note = ""
    for region, (origin, length) in regions.items():
        if origin <= addr < origin + length:
            region_note = f"inside {region}"
        elif addr == origin + length:
            region_note = f"exactly one byte past the end of {region} (0x{origin:08X} to 0x{origin + length - 1:08X})"
    before = [s for s in symbols if s[1] + s[2] <= addr]
    near = max(before, key=lambda s: s[1] + s[2], default=None)
    near_note = f"; nearest symbol before it is {near[0]}, which ends at 0x{near[1] + near[2] - 1:08X}" if near else ""
    return f"0x{raw:08X} is not inside any symbol; {region_note or 'outside FLASH and RAM'}{near_note}"


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    symbols, regions = parse(sys.argv[1])
    for addr in sys.argv[2:]:
        print(explain(addr, symbols, regions))
    return 0


if __name__ == "__main__":
    sys.exit(main())
