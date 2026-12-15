#!/bin/sh
# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
# Build a release with the system compiler and local OpenJarvis artwork.
set -eu
root=$(CDPATH='' cd -- "$(dirname "$0")/.." && pwd)
stage=$(mktemp -d /private/tmp/jarvis-native-release.XXXXXX)
name='Jarvis Command Centre.app'
contents="$stage/$name/Contents"
mkdir -p "$contents/MacOS" "$contents/Resources"
cp "$root/$name/Contents/Info.plist" "$contents/Info.plist"
python3 - "$contents/Info.plist" <<'PY'
import plistlib, sys
from pathlib import Path
path = Path(sys.argv[1])
info = plistlib.loads(path.read_bytes())
info.update(CFBundleShortVersionString="2.0", CFBundleVersion="2", LSMinimumSystemVersion="13.0",
            NSMicrophoneUsageDescription="Jarvis records when you click Talk and transcribes the recording on this Mac.")
path.write_bytes(plistlib.dumps(info))
PY
cp "$root/packaging/native_bridge.py" "$root/packaging/start_centre.py" "$root/modes/vocal.py" "$root/modes/clicky.py" "$contents/Resources/"
cp "$HOME/OpenJarvis/frontend/src-tauri/icons/icon.icns" "$contents/Resources/Jarvis.icns"
xcrun swiftc -parse-as-library -module-cache-path /private/tmp/jarvis-swift-module-cache -target "$(uname -m)-apple-macos13" "$root/packaging/Jarvis.swift" -o "$contents/MacOS/Jarvis"
codesign --force --sign - "$stage/$name"
codesign --verify --strict "$stage/$name"
ditto -c -k --noextattr --norsrc --keepParent "$stage/$name" "$stage/release.zip"
ditto -x -k "$stage/release.zip" "$stage/check"
codesign --verify --strict "$stage/check/$name"
cp "$stage/release.zip" "$root/Jarvis Command Centre.zip"
ditto --noextattr --norsrc "$stage/$name" "$root/$name"
