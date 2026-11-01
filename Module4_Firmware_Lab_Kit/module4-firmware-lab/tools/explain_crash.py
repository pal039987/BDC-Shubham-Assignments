"""Send a crash log to the OpenAI Responses API and print its analysis."""
import argparse
import os
from pathlib import Path
from typing import Sequence


INSTRUCTIONS = (
    "This is a HardFault log from a Cortex-M4. Decode CFSR, HFSR and BFAR "
    "bit by bit. Say what kind of fault it is, which address caused it and "
    "the most likely root cause, using the registers and the last log lines. "
    "Say how confident you are. Do not guess function names; the map file "
    "will tell us."
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log_file", type=Path, help="path to the crash log")
    args = parser.parse_args(argv)

    api_key = os.environ.get("OPENAI_API_KEY")
    model = os.environ.get("OPENAI_MODEL")
    if not api_key:
        parser.error("OPENAI_API_KEY is not set")
    if not model:
        parser.error("OPENAI_MODEL is not set")
    try:
        log_text = args.log_file.read_text(encoding="utf-8")
    except OSError as error:
        parser.error(f"cannot read {args.log_file}: {error}")
    if not log_text.strip():
        parser.error(f"{args.log_file} is empty")

    try:
        from openai import APIError, OpenAI
    except ModuleNotFoundError as error:
        if error.name != "openai":
            raise
        parser.error("OpenAI SDK is not installed; run pip install -r requirements-optional.txt")

    client = OpenAI(api_key=api_key)
    try:
        response = client.responses.create(
            model=model,
            instructions=INSTRUCTIONS,
            input=log_text,
        )
    except APIError as error:
        parser.exit(1, f"OpenAI API request failed: {error}\n")

    explanation = response.output_text
    if not explanation or not explanation.strip():
        parser.exit(1, "OpenAI API returned an empty explanation\n")
    print(explanation)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
