"""Writes the OpenAPI document to contracts/openapi.yaml.

uv run python -m app.export_openapi          write the file
uv run python -m app.export_openapi --check  exit 1 if the committed file is out of date
"""

import sys
from pathlib import Path

import yaml

from app.main import create_app

OPENAPI_PATH = Path(__file__).resolve().parents[2] / "contracts" / "openapi.yaml"


def render() -> str:
    schema = create_app(readiness_checks={}).openapi()
    text: str = yaml.safe_dump(schema, sort_keys=False, allow_unicode=True, width=100)
    return text


def main(argv: list[str]) -> int:
    text = render()
    if "--check" in argv:
        if not OPENAPI_PATH.exists() or OPENAPI_PATH.read_text(encoding="utf-8") != text:
            print("contracts/openapi.yaml is out of date. Run: uv run python -m app.export_openapi")
            return 1
        return 0
    OPENAPI_PATH.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OPENAPI_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
