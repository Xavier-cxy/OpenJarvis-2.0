#!/bin/sh
# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
# Install the dashboard overlay into an existing, configured OpenJarvis checkout.
set -eu
overlay=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
checkout=${1:-"$HOME/OpenJarvis"}
cd "$checkout"
if git apply --check "$overlay/patches/centre.patch" 2>/dev/null; then
    git apply "$overlay/patches/centre.patch"
elif ! git apply --reverse --check "$overlay/patches/centre.patch" 2>/dev/null; then
    echo "The dashboard integration patch conflicts with this checkout." >&2
    exit 1
fi
cp "$overlay/interface/CommandCentre.tsx" "$overlay/interface/centre.css" frontend/src/pages/
cp "$overlay/integrations/centre.py" src/openjarvis/jarvis_routing/
xcrun swiftc -O "$overlay/integrations/local_vision.swift" -o src/openjarvis/jarvis_routing/jarvis-local-vision
mkdir -p frontend/public/spatial
cp -R "$overlay/modes/vr/." frontend/public/spatial/
cd frontend
npm ci
npm run build
