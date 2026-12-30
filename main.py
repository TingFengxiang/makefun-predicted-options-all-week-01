"""Export the sandbox bind receipt without parsing it."""

import os
from pathlib import Path
import shutil
import sys


def main():
    source = Path(os.getenv("MAKEFUN_BOT_DIR", "/bot")) / "PREDICTED.json"
    output = Path(os.getenv("MAKEFUN_OUTPUT_DIR", "/output"))
    try:
        if source == Path("/bot/PREDICTED.json") and not source.exists():
            source = Path(__file__).resolve().with_name("PREDICTED.json")
        output.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, output / "PREDICTED.json")
    except OSError as error:
        print(f"Cannot copy PREDICTED.json: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
