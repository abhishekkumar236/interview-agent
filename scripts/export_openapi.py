"""
Writes the API's OpenAPI schema to a file, without starting a server.
The web app generates its TypeScript types from it: `npm run api:types` in web/.

uv run python scripts/export_openapi.py web/src/lib/api/openapi.json
"""

import json
import sys
from pathlib import Path

from ai_agent.main import create_app


def main() -> None:
    target = Path(sys.argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(create_app().openapi(), indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote {target}")


if __name__ == "__main__":
    main()
