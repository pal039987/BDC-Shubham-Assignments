# Module 4 lab starter: TMPX-1 firmware

Starter files for the Module 4 labs (OpenAI for Firmware Engineering).
It holds only the starting point; you build the rest live, following
`Module4_Lab_Manual.docx`. No hardware is needed.

## What is here

| Path | Used in | Purpose |
| --- | --- | --- |
| `datasheet/tmp_sensor_regs.csv` | Lab 4.1 | Register map: the source of truth for addresses |
| `datasheet/TMPX1_notes.md` | Labs 4.1, 4.2 | Plain-English "datasheet" of a made-up sensor |
| `tools/gen_header.py` | Lab 4.1 | Generates the register header from the CSV and notes |
| `tools/check_header.py` | Lab 4.1 | Checks a generated header against the CSV, line by line |
| `firmware/include/tmp_sensor_regs.h` | Lab 4.1 | Generated register offsets, masks and access macros |
| `firmware/include/i2c_hal.h` | Lab 4.2 | I2C functions the driver may call |
| `firmware/include/tmp_sensor.h` | Lab 4.2 | The two driver functions Copilot implements |
| `firmware/src/tmp_sensor.c` | Lab 4.2 | I2C initialization and bounded temperature-read implementation |
| `sim/sim_device.py` | Lab 4.3 | Simulated sensor board on a local port |
| `host/sensor_link.py` | Lab 4.3 | Python code that reads the board; the tests check it |
| `tests/conftest.py`, `tests/test_smoke.py`, `tests/test_sensor.py` | Lab 4.3 | Starts the simulated board and tests normal and error replies |
| `crash_logs/` | Lab 4.3 | Sample crash log, matching map file and reviewed explanation |
| `tools/find_symbol.py` | Lab 4.3 | Turns a crash address into a function or variable name |
| `tools/explain_crash.py` | Lab 4.3, optional API route | Sends a crash log to the OpenAI Responses API |
| `AGENTS.md` | All | Project rules Codex and Copilot read |

These implementation files are included here as completed lab examples. The
manual still walks through generating, reviewing and testing them live.

## Quick start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pytest -q
```

Expected: all tests pass. All values in this kit are examples, not from a real part.

## Optional API crash explanation

Install the optional dependency, then set `OPENAI_API_KEY` and `OPENAI_MODEL`
without putting the key in source control:

```bash
pip install -r requirements-optional.txt
python tools/explain_crash.py crash_logs/hardfault_01.txt
```

Only send logs that your organization permits sharing with an external API.
The offline explanation is in `crash_logs/hardfault_explanation.md`.
