"""Write api/openapi.json. Run after changing a route or schema."""

import json
from pathlib import Path

from dub_api.app import create_app

OUT = Path(__file__).parents[1] / "api" / "openapi.json"


def render() -> str:
    return json.dumps(create_app().openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUT.write_text(render(), encoding="utf-8")
    print(f"Wrote {OUT}")
