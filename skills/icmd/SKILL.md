---
name: icmd
description: Drive and inspect a live iOS app on a simulator or physical iPhone via icmd's localhost JSON-RPC server (:47666) and optional XCTest sidecar (:47667). Use when inspecting UIKit view trees, capturing screenshots, tapping/scrolling/typing, dismissing in-app UIAlertController/Modal dialogs or SpringBoard system permission alerts, or running CADisplayLink scroll benchmarks.
---

# `icmd` — Live iOS App Control Skill

`icmd` exposes a running iOS app as a scriptable localhost service:
- **Port `47666` (In-App `ICMDKit`, `#if DEBUG`)**: `< 5 ms` UIKit memory-level `ping`, `tree`, `shot`, `tap`, `scroll`, `autoscroll`, `type`, `modal`, `dismiss`, and app-defined `send` commands.
- **Port `47667` (`ICMDRunner` XCTest Sidecar)**: Out-of-process `com.apple.springboard` system alert dismissal (*Local Network*, *Allow Paste*, *Location*, *Notifications*, *Low Battery*) and system HID `tap --hid` / `swipe` (works on Release builds, React Native Fabric `<Pressable>`, and WebViews).

## Standard Workflow

1. **Check connectivity & clear blocking popups**:
   ```bash
   icmd --device "<device>" ping
   icmd --device "<device>" dismiss          # Auto: tries in-app modal (:47666), falls back to SpringBoard (:47667)
   icmd --device "<device>" dismiss --silent # Dismiss debug assert UIAlertController without invoking callbacks
   ```
2. **Inspect live UIKit hierarchy & screenshot**:
   ```bash
   icmd --device "<device>" tree --max-depth 10 --out /tmp/tree.json
   icmd --device "<device>" shot -o /tmp/screen.png
   ```
3. **Interact & scroll**:
   ```bash
   icmd --device "<device>" tap --text "Checkout"
   icmd --device "<device>" tap --hid --x 200 --y 420        # Real HID touch via :47667 (RN / WebView / Release)
   icmd --device "<device>" scroll down --amount 500
   icmd --device "<device>" autoscroll --direction both --duration 8 --speed 1200 --wait
   icmd --device "<device>" swipe --x1 200 --y1 680 --x2 200 --y2 160 --repeat 5
   ```
4. **Start the optional XCTest sidecar (SpringBoard alerts, Release HID touches, system screenshot, Home / app lifecycle, or custom runner commands)**:
   ```bash
   icmd runner start --device "<device>" --team-id "<TEAM_ID>"
   icmd --device "<device>" dismiss --system --strategy allow
   icmd --device "<device>" shot --system -o /tmp/system.png
   icmd --device "<device>" home
   icmd --device "<device>" app activate <bundle_id>
   icmd --device "<device>" send --runner listCommands
   icmd --device "<device>" runner stop
   ```
