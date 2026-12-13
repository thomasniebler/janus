#!/usr/bin/env bash
# Build the iOS client and run its unit tests on a simulator (macOS with Xcode and XcodeGen).
# CI runs this in the `ios-build` job; locally: scripts/ios_test.sh
set -euo pipefail

cd "$(dirname "$0")/../ios/JanusMobile"
xcodegen generate

# The newest available iPhone simulator, whatever this Xcode ships.
device=$(xcrun simctl list devices available --json | python3 -c '
import json, sys

runtimes = json.load(sys.stdin)["devices"]
def version(name):
    return [int(part) for part in name.rsplit("iOS-", 1)[-1].split("-") if part.isdigit()]
phones = [
    (version(runtime), device["udid"])
    for runtime, devices in runtimes.items() if "iOS-" in runtime
    for device in devices if device["name"].startswith("iPhone")
]
if not phones:
    sys.exit("no iPhone simulator is available")
print(max(phones)[1])
')

xcodebuild test \
  -project JanusMobile.xcodeproj \
  -scheme JanusMobile \
  -destination "platform=iOS Simulator,id=$device" \
  CODE_SIGNING_ALLOWED=NO
