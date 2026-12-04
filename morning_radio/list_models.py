"""Print the Gemini models this API key can use, to pick fallback models.

    python -m morning_radio.list_models
"""
from __future__ import annotations

import os

from .gemini import make_client


def main() -> int:
    client = make_client(os.environ["GEMINI_API_KEY"])
    for model in client.models.list():
        actions = ",".join(getattr(model, "supported_actions", None) or [])
        print(f"{model.name}\t{actions}\t{getattr(model, 'display_name', '') or ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
