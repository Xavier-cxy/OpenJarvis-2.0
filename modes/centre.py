# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Serve the dashboard using the first model in the user's configured fallback order."""
import os
import sys
from pathlib import Path
from openjarvis.engine.fallback import FallbackEngine


def main():
    models = FallbackEngine().list_models()
    if not models:
        raise SystemExit("No inference providers are configured in FALLBACK_ORDER.")
    launcher = Path(sys.executable).with_name("jarvis")
    os.execv(launcher, [str(launcher), "serve", "--host", "127.0.0.1", "--port", "8766",
                        "--engine", "fallback", "--model", models[0]])


if __name__ == "__main__":
    main()
