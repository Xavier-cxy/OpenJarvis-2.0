#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -m ui_v2.server
