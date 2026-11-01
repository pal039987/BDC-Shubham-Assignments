"""Check a generated C header against the register map, line by line.

Nobody should trust a register address by eye. This script reads the CSV
(the datasheet) and the header, and checks:
  1. the base address define has the value you pass with --base
  2. every register in the CSV has a define with the right offset
     (define names end in _REG, _OFFSET or _ADDR, for example TMP_DATA_OFFSET)
  3. any mask define (name ending in _MASK) matches the register's bit range
  4. register access macros use volatile and a fixed-width type

Usage:
  python tools/check_header.py datasheet/tmp_sensor_regs.csv \
      firmware/include/tmp_sensor_regs.h --base 0x40005400

Exit code 0 means every check passed; 1 means at least one failed.
"""
import argparse
import csv
import re
import sys

DEFINE = re.compile(r"^\s*#\s*define\s+(\w+)\s+(.*?)\s*(?:/[/*].*)?$")
HEX = re.compile(r"0[xX]([0-9A-Fa-f]+)[uUlL]*")


def mask_for(bits: str) -> int:
    low, _, high = bits.partition("-")
    low, high = int(low), int(high or low)
    return ((1 << (high - low + 1)) - 1) << low


def read_defines(path: str) -> dict:
    defines = {}
    lines = open(path, encoding="utf-8").read().replace("\\\n", " ").splitlines()
    for line in lines:
        m = DEFINE.match(line)
        if m:
            defines[m.group(1)] = " ".join(m.group(2).split())
    return defines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("csv_file")
    parser.add_argument("header")
    parser.add_argument("--base", required=True, help="base address from the datasheet, e.g. 0x40005400")
    args = parser.parse_args()

    defines = read_defines(args.header)
    failures = 0

    def report(ok: bool, text: str) -> None:
        nonlocal failures
        failures += 0 if ok else 1
        print(("PASS  " if ok else "FAIL  ") + text)

    base_expected = int(args.base, 16)
    base_names = [n for n in defines if n.endswith("BASE")]
    if not base_names:
        report(False, "no *_BASE define found")
    for name in base_names:
        m = HEX.search(defines[name])
        report(bool(m) and int(m.group(1), 16) == base_expected,
               f"{name} = {defines[name]} (datasheet: 0x{base_expected:08X})")

    for row in csv.DictReader(open(args.csv_file, encoding="utf-8")):
        reg, offset = row["name"].strip(), int(row["offset"], 16)
        offset_defs = {n: v for n, v in defines.items()
                       if re.search(rf"(^|_){reg}_(REG|OFFSET|OFS|ADDR)$", n) and HEX.search(v)}
        mask_defs = {n: v for n, v in defines.items() if re.search(rf"(^|_){reg}_(MASK|MSK)$", n)}
        if not offset_defs:
            report(False, f"{reg}: no define with an offset found")
        for name, value in offset_defs.items():
            found = [int(h, 16) for h in HEX.findall(value)]
            ok = offset in found or (base_expected + offset) in found
            report(ok, f"{reg}: {name} uses offset 0x{offset:02X}" if ok
                   else f"{reg}: {name} = {value} does not contain offset 0x{offset:02X}")
            if "*" in value:
                report("volatile" in value, f"{reg}: {name} access macro uses volatile")
                report(bool(re.search(r"uint(8|16|32)_t", value)), f"{reg}: {name} uses a fixed-width type")
        for name, value in mask_defs.items():
            m = HEX.search(value)
            want = mask_for(row["bits"].strip())
            report(bool(m) and int(m.group(1), 16) == want,
                   f"{reg}: {name} = {value} (bits {row['bits']}: 0x{want:X})")

    print()
    print("All checks passed." if failures == 0 else f"{failures} check(s) failed. Fix the header before using it.")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
