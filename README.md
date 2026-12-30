# icmd

**Turn any live iOS app into a scriptable localhost service for humans & AI agents.**

`icmd` flips mobile automation inside out: instead of treating a running iOS app as an opaque box of pixels driven by heavy external WebDriver stacks, `icmd` exposes the live app itself as a **`< 5 ms` localhost JSON-RPC service** (`127.0.0.1:47666`, DEBUG-only) paired with an optional **~250-line XCTest sidecar** (`127.0.0.1:47667`) for out-of-process SpringBoard system alerts and Release-build HID gestures.

| Capability | `icmd` (`ICMDKit` + `ICMDRunner`) | WebDriverAgent / Appium |
| --- | --- | --- |
| View tree & screenshot latency | **`< 5 ms`** (in-process UIKit RPC) | 200–1,500 ms (XCTest snapshot IPC) |
| Dependencies | **Zero** (POSIX sockets + Python 3 stdlib) | Node / Appium / WDA / Carthage |
| In-app `UIAlertController` & Modal dismissal | **`icmd dismiss`** (supports `--silent` for assert popups) | Click-only |
| SpringBoard system alerts (*Paste / Local Network*) | **`icmd dismiss --system`** (via ~250-line `ICMDRunner`) | Full WDA required |
| Smooth scroll benchmarks | Built-in `CADisplayLink` `autoscroll` + HID `swipe` | External scripts |
| Release binary isolation | **`#if DEBUG` stripped completely** (0 symbols in Release) | External |
| AI Coding Agent ready | Ships with [`skills/icmd/SKILL.md`](skills/icmd/SKILL.md) | Custom glue |

---

## Quick Start

### 1. CLI (`bin/icmd`)

```bash
chmod +x bin/icmd
# Optional: install globally via pipx / uv
uv tool install .   # or: ln -sf "$PWD/bin/icmd" /usr/local/bin/icmd

icmd ping
icmd tree --max-depth 10 --out /tmp/tree.json
icmd shot -o /tmp/app.png
icmd tap --identifier saveButton
icmd dismiss                       # Auto: in-app modal/alert (:47666) -> SpringBoard alert (:47667)
icmd dismiss --silent              # Dismiss UIAlertController without invoking action handlers
icmd scroll down --amount 400
icmd autoscroll --direction both --duration 8 --speed 1200 --wait
```

Pass `--device "<iPhone Name or UDID>"` to auto-tunnel over USB via `iproxy`. Token defaults to `$ICMD_TOKEN` (or `"icmd-debug"`). Legacy `tools/debug-command` remains supported as a wrapper.

### 2. In-App Server (`ICMDKit`, DEBUG-only, `:47666`)

**SwiftPM** (`Package.swift` exposes `ICMDKit` / `ICMDKitObjC` plus legacy `iDebugCommandKit` / `iDebugCommandKitObjC` aliases):

```swift
#if DEBUG
import iDebugCommandKit

private let icmdServer = DebugCommandServer(token: "icmd-debug")
// In application(_:didFinishLaunchingWithOptions:):
icmdServer.start()
#endif
```

**CocoaPods** (`ICMDKit.podspec` or legacy `iDebugCommandKit.podspec`, scoped strictly to `Debug`):

```ruby
pod 'ICMDKit', :git => 'https://github.com/Hippo0x0/icmd.git', :configurations => ['Debug']
# Pure Objective-C (zero Swift dependency):
# pod 'ICMDKit/ObjC', :git => 'https://github.com/Hippo0x0/icmd.git', :configurations => ['Debug']
```

```objc
#if DEBUG
#import <ICMDKit/IDCDebugCommandServer.h> // or <iDebugCommandKit/IDCDebugCommandServer.h>
[[IDCDebugCommandServer sharedServer] startWithPort:47666 token:@"icmd-debug"];
#endif
```

### 3. Optional XCTest Sidecar (`Runner/ICMDRunner.xcodeproj`, `:47667`)

Need to dismiss iOS **SpringBoard system alerts** (*Allow Paste*, *Local Network*, *Location*, *Low Battery*) or inject real **HID taps/swipes** into React Native Fabric `<Pressable>`, WebViews, or **Release** benchmark builds?

```bash
# Start the ~250-line sidecar once on your simulator or physical iPhone
icmd runner start --device "iPhone17Pro" --team-id "<YOUR_TEAM_ID>"

# Dismiss SpringBoard permission / paste alerts
icmd --device "iPhone17Pro" dismiss --system --strategy allow

# Real HID tap, inertial fling, system screenshot, Home & cross-app lifecycle
icmd --device "iPhone17Pro" tap --hid --x 200 --y 420
icmd --device "iPhone17Pro" swipe --x1 200 --y1 680 --x2 200 --y2 160 --repeat 5
icmd --device "iPhone17Pro" shot --system -o /tmp/system.png
icmd --device "iPhone17Pro" home
icmd --device "iPhone17Pro" app activate com.example.app
icmd --device "iPhone17Pro" send --runner listCommands
```

Both channels support custom commands:
- In-app (`:47666`): `registerCommand:handler:` (ObjC) / `registerCommand(_:handler:)` (Swift) → `icmd send <name> --params '{...}'`
- XCTest Sidecar (`:47667`): `ICMDRunnerServerTests.registerCommand(_:handler:)` → `icmd send --runner <name> --params '{...}'`

---

## Built-In Commands

- **In-app (`:47666`, Swift & ObjC full parity)**: `ping`, `listCommands`, `viewTree`, `captureScreen`, `tap` (`UIControl` / `UISwitch` / `UITableView` / `UICollectionView` / `accessibilityActivate`), `scroll` (`overshoot` / `endDragging`), `autoScroll` (`CADisplayLink`), `setText`, `modal`, `dismissModal`, plus app-defined custom commands (`registerCommand:`).
- **XCTest Sidecar (`:47667`)**: `ping`, `listCommands`, `systemAlert`, `dismissSystemAlert`, `hidTap`, `hidSwipe`, `home`, `activateApp`, `terminateApp`, `systemShot`, `stop`, plus custom commands (`ICMDRunnerServerTests.registerCommand(_:handler:)`).

## Testing & Benchmarks

```bash
# Run CLI & JSON-RPC integration tests (mock loopback servers, no device needed)
python3 -m unittest discover -s tests -v

# Run reproducible end-to-end latency benchmark against a live simulator or physical iPhone
python3 scripts/benchmark_icmd.py --device "iPhone17Pro" --runs 15 --warmup 2
```

Measured on physical **iPhone 17 Pro** over USB (`iproxy`, 15 runs, 2 warmup, live production-scale UIKit app):

| Channel | Command | p50 (ms) | Mean (ms) | p95 (ms) | Payload (KB) |
|---|---|---:|---:|---:|---:|
| In-App (`:47666`) | `ping` | **3.76** | 5.76 | 13.94 | 0.1 |
| In-App (`:47666`) | `modal` | **2.24** | 3.63 | 9.69 | 0.0 |
| In-App (`:47666`) | `viewTree (depth=4)` | **2.91** | 4.21 | 11.29 | 1.8 |
| In-App (`:47666`) | `viewTree (depth=8)` | **3.54** | 6.19 | 16.43 | 3.7 |
| In-App (`:47666`) | `captureScreen` | 435.34 | 432.33 | 458.12 | 7740.6 |
| XCTest (`:47667`) | `ping` (checks SpringBoard alert) | 79.35 | 78.68 | 83.45 | 0.1 |
| XCTest (`:47667`) | `systemAlert` | 78.48 | 84.33 | 112.19 | 0.0 |
| XCTest (`:47667`) | `systemShot` (GPU framebuffer) | **185.06** | 185.31 | 193.78 | 3071.1 |

## Security Model

`ICMDKit` is strictly DEBUG-only (`#if I_DEBUG_COMMAND_KIT` / `#if defined(DEBUG)`), binds exclusively to `127.0.0.1` loopback, requires a shared token on every JSON-RPC line, and compiles to zero exported symbols in Release builds.
