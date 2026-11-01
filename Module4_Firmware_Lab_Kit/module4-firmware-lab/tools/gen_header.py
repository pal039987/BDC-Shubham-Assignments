"""Generate the TMPX-1 register header from the lab datasheet files."""
import argparse
import csv
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def register_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    required = {"name", "offset", "bits", "access"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError(f"{path} must contain these CSV columns: {', '.join(sorted(required))}")
    return rows


def bit_define(notes: str, register: str, bit_name: str) -> str:
    for line in notes.splitlines():
        fields = [field.strip() for field in line.strip().strip("|").split("|")]
        if len(fields) >= 5 and fields[0] == register:
            match = re.search(rf"\bBit\s+(\d+)\s*=\s*{re.escape(bit_name)}\b", fields[4])
            if match:
                bit = int(match.group(1))
                if bit >= 32:
                    raise ValueError(f"{register}.{bit_name} bit position must be below 32")
                return f"#define TMP_{register}_{bit_name} (1u << {bit}u)"
    raise ValueError(f"Could not find {register}.{bit_name} in datasheet/TMPX1_notes.md")


def generate(base: int, csv_path: Path, notes_path: Path) -> str:
    rows = register_rows(csv_path)
    lines = [
        "/* Generated from datasheet/tmp_sensor_regs.csv and TMPX1_notes.md. */",
        "#ifndef TMP_SENSOR_REGS_H",
        "#define TMP_SENSOR_REGS_H",
        "",
        "#include <stdint.h>",
        "",
        f"#define TMP_BASE 0x{base:08X}u",
        "",
    ]
    for row in rows:
        name = row["name"].strip()
        offset = int(row["offset"].strip(), 0)
        low_text, separator, high_text = row["bits"].strip().partition("-")
        low = int(low_text)
        high = int(high_text) if separator else low
        if low < 0 or high < low or high >= 32:
            raise ValueError(f"Invalid bit range for {name}: {row['bits']}")
        mask = ((1 << (high - low + 1)) - 1) << low
        lines.extend(
            [
                f"#define TMP_{name}_OFFSET 0x{offset:02X}u",
                f"#define TMP_{name}_REG (*(volatile uint32_t *)(TMP_BASE + TMP_{name}_OFFSET))",
                f"#define TMP_{name}_MASK 0x{mask:X}u",
                "",
            ]
        )

    notes = notes_path.read_text(encoding="utf-8")
    lines.extend(
        [
            bit_define(notes, "CTRL", "ENABLE"),
            bit_define(notes, "STATUS", "DATA_READY"),
            "",
            "#endif /* TMP_SENSOR_REGS_H */",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, type=lambda value: int(value, 0))
    parser.add_argument("--csv", type=Path, default=ROOT / "datasheet/tmp_sensor_regs.csv")
    parser.add_argument("--notes", type=Path, default=ROOT / "datasheet/TMPX1_notes.md")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "firmware/include/tmp_sensor_regs.h"
    )
    args = parser.parse_args()

    try:
        header = generate(args.base, args.csv, args.notes)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(header, encoding="utf-8")
    print(f"Generated {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
