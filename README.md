# icmd

**Turn any live iOS app into a scriptable localhost service (*App As A Service*) for humans & AI agents.**  
**116× faster than WebDriverAgent** on physical iPhones — with SpringBoard system-alert handling, 1× JPEG fast screenshots, and direct app-internal business RPC.

![icmd vs WebDriverAgent live race on physical iPhone 17 Pro](docs/demo/icmd_vs_wda_preview.gif)

> Full 1080p video: [`docs/demo/icmd_vs_wda_iphone17pro.mp4`](docs/demo/icmd_vs_wda_iphone17pro.mp4) · Measured on physical **iPhone 17 Pro** (iOS 27.3, USB `iproxy`, same live screen, 10 runs + 2 warmup)

| Operation (iPhone 17 Pro, p50) | `icmd 2.0` | `WebDriverAgent 8.9.4` | Advantage |
| --- | ---: | ---: | --- |
| **UI Tree (`viewTree` vs WDA `/source`)** | **5.71 ms** | 663.58 ms | **116.2× faster** |
| **Modal / System Alert Check** | **2.24 ms** (in-app) / **78.48 ms** (system) | 333.69 ms | **149× / 4.3× faster** |
| **Fast Screenshot (`1× JPEG` vs WDA)** | **92.12 ms** (48 KB) | 138.61 ms (841 KB) | **1.5× faster & 17× smaller** |
| **App-Internal Business RPC** | **5.35 ms** | Not supported | **Only in `icmd`** |

`icmd` flips mobile automation inside out: instead of driving an opaque box of pixels through a heavy external WebDriver stack, `icmd` exposes the live app itself as a **millisecond localhost JSON-RPC service** (`127.0.0.1:47666`, DEBUG-only, Swift & ObjC full parity) paired with an optional, stoppable **~300-line XCTest sidecar** (`127.0.0.1:47667`) for out-of-process SpringBoard system alerts, GPU-framebuffer screenshots, and Release-build HID gestures.

| Capability | `icmd` (`ICMDKit` + `ICMDRunner`) | WebDriverAgent / Appium |
| --- | --- | --- |
| Dependencies | **Zero** (POSIX sockets + Python 3 stdlib) | Node / Appium / WDA / Carthage |
| In-app `UIAlertController` & Modal dismissal | **`icmd dismiss`** (supports `--silent` for assert popups) | Click-only |
| SpringBoard system alerts (*Paste / Local Network*) | **`icmd dismiss --system`** (on-demand `ICMDRunner`, 0 idle overhead) | Full WDA required |
| Custom business-state RPC | **`registerCommand`** on both `:47666` & `:47667` | Unsupported |
| Smooth scroll benchmarks | Built-in `CADisplayLink` `autoscroll` + velocity-aware HID `swipe` | External scripts |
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

**SwiftUI** (zero `#if DEBUG` boilerplate — automatically compiles to a no-op in Release, and supports SwiftUI `Text`/`Button`/`Toggle`/`NavigationLink` via `accessibilityElements` + `accessibilityActivate`):

```swift
import SwiftUI
import iDebugCommandKit

@main
struct MyApp: App {
    var body: some Scene {
        WindowGroup {
            ContentView()
                .icmdServer(token: "icmd-debug")
        }
    }
}
```

**UIKit (SwiftPM)** (`Package.swift` exposes `ICMDKit` / `ICMDKitObjC` plus legacy `iDebugCommandKit` / `iDebugCommandKitObjC` aliases):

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
# Physical iPhone (requires --team-id for signing; auto-resolves via devicectl & tunnels over USB iproxy)
icmd runner start --device "iPhone17Pro" --team-id "<YOUR_TEAM_ID>"

# iOS Simulator (no --team-id needed; auto-resolves via simctl & connects directly to 127.0.0.1)
icmd runner start --device "iPhone 17"

# Dismiss SpringBoard permission / paste alerts
icmd --device "iPhone17Pro" dismiss --system --strategy allow

# Real HID tap, velocity-aware swipe, fast 1x JPEG / full-res system screenshot, Home & cross-app lifecycle
icmd --device "iPhone17Pro" tap --hid --x 200 --y 420
icmd --device "iPhone17Pro" swipe --x1 200 --y1 680 --x2 200 --y2 160 --duration 0.25 --repeat 5
icmd --device "iPhone17Pro" shot --system --scale 1.0 -o /tmp/system.jpg
icmd --device "iPhone17Pro" home
icmd --device "iPhone17Pro" app activate com.example.app
icmd --device "iPhone17Pro" send --runner listCommands
icmd --device "iPhone17Pro" runner stop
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

# Run apples-to-apples icmd (:47666) vs WebDriverAgent (:8100) benchmark on the same live screen
python3 scripts/benchmark_vs_wda.py --device "iPhone17Pro" --runs 10 --warmup 2 --json-out /tmp/icmd_vs_wda.json

# Run icmd in-app (:47666) vs XCTest sidecar (:47667) benchmark
python3 scripts/benchmark_icmd.py --device "iPhone17Pro" --runs 15 --warmup 2
```

### Full Real-Device Benchmark Breakdown (`icmd 2.0` vs `WebDriverAgent 8.9.4`)

Same physical device, same live screen (`Copytain`, 10 runs + 2 warmup):

| Operation | `icmd 2.0` p50 (ms) | `WDA 8.9.4` p50 (ms) | Speedup (`WDA / icmd`) |
|---|---:|---:|---:|
| **UI Tree (`viewTree` vs WDA `/source` XML)** | **5.71** | 663.58 | **116.2× faster** |
| **UI Tree (`viewTree` vs WDA `/source?format=json`)** | **5.71** | 485.90 | **85.1× faster** |
| **Modal / Alert Check (In-App `:47666` vs WDA)** | **2.24** | 333.69 | **149.0× faster** |
| **System Alert Check (Sidecar `:47667` vs WDA)** | **78.48** | 333.69 | **4.3× faster** |
| **Health / Ping (`ping` vs WDA `/status`)** | **2.67** | 12.89 | **4.8× faster** |
| **Business-State RPC (`getShellRuntime`)** | **5.35** | N/A (unsupported) | **Only in `icmd`** |
| **Fast Screenshot (`shot --system --scale 1.0 -o out.jpg`)** | **92.12** (48 KB) | 138.61 (841 KB) | **1.5× faster & 17× smaller** |
| **Full-Res PNG Screenshot (`shot --system -o out.png`)** | **118.24** (597 KB) | 138.61 (841 KB) | **1.2× faster** |

## Security Model

`ICMDKit` is strictly DEBUG-only (`#if I_DEBUG_COMMAND_KIT` / `#if defined(DEBUG)`), binds exclusively to `127.0.0.1` loopback, requires a shared token on every JSON-RPC line, and compiles to zero exported symbols in Release builds.
