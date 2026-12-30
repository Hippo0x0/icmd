import Darwin
import Foundation
import XCTest

public struct ICMDRunnerError: Error {
    public let code: String
    public let message: String

    public init(code: String, message: String) {
        self.code = code
        self.message = message
    }
}

public typealias ICMDRunnerCommandHandler = ([String: Any]) throws -> [String: Any]

/// Lightweight loopback-only XCTest sidecar for `icmd` (default 127.0.0.1:47667).
/// Handles out-of-process SpringBoard system alerts (Local Network, Allow Paste,
/// Location, Notifications, ATT, Low Battery), system-level HID tap/swipe,
/// Home/app-lifecycle/systemShot, and custom registered XCTest commands.
final class ICMDRunnerServerTests: XCTestCase {
    private static var customHandlers: [String: ICMDRunnerCommandHandler] = [:]
    private static let builtInCommands: [String] = [
        "ping", "listCommands", "systemAlert", "dismissSystemAlert",
        "hidTap", "hidSwipe", "home", "activateApp", "terminateApp",
        "systemShot", "setClipboard", "stop"
    ]

    /// Register a custom out-of-process XCTest command callable via `icmd send --runner <name>`.
    public static func registerCommand(_ name: String, handler: @escaping ICMDRunnerCommandHandler) {
        customHandlers[name] = handler
    }

    /// Unregister a previously registered custom XCTest command.
    public static func unregisterCommand(_ name: String) {
        customHandlers.removeValue(forKey: name)
    }
    private static let defaultAllowButtons: [String] = [
        "Allow", "Allow Paste", "Allow While Using App", "Allow Once",
        "OK", "Continue", "Trust", "Close", "Not Now",
        "允许", "允许粘贴", "使用App时允许", "使用 App 时允许", "仅允许一次",
        "好", "好的", "知道了", "继续", "信任", "关闭", "以后", "暂不"
    ]
    private static let defaultDenyButtons: [String] = [
        "Don't Allow", "Don’t Allow", "Cancel", "Ask App Not to Track", "Not Now",
        "不允许", "取消", "要求App不跟踪", "要求 App 不跟踪", "以后"
    ]

    private let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
    private var shouldStop = false
    private var listenFD: Int32 = -1

    override func setUp() {
        super.setUp()
        continueAfterFailure = true
    }

    func testRunICMDRunnerServer() throws {
        let env = ProcessInfo.processInfo.environment
        let port = UInt16(env["ICMD_RUNNER_PORT"] ?? "") ?? 47667
        let token = (env["ICMD_RUNNER_TOKEN"]?.isEmpty == false)
            ? env["ICMD_RUNNER_TOKEN"]!
            : ((env["ICMD_TOKEN"]?.isEmpty == false) ? env["ICMD_TOKEN"]! : "icmd-debug")

        let fd = socket(AF_INET, SOCK_STREAM, 0)
        XCTAssertGreaterThanOrEqual(fd, 0, "socket() failed")
        var yes: Int32 = 1
        setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &yes, socklen_t(MemoryLayout<Int32>.size))
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &yes, socklen_t(MemoryLayout<Int32>.size))

        var addr = sockaddr_in()
        addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = port.bigEndian
        addr.sin_addr = in_addr(s_addr: INADDR_LOOPBACK.bigEndian)

        let bindRes = withUnsafePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                bind(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size))
            }
        }
        XCTAssertEqual(bindRes, 0, "bind(127.0.0.1:\(port)) failed: errno=\(errno)")
        XCTAssertEqual(listen(fd, SOMAXCONN), 0, "listen() failed")
        listenFD = fd
        defer { close(fd) }

        print("[icmd-runner] listening on 127.0.0.1:\(port)")
        while !shouldStop {
            let clientFD = accept(fd, nil, nil)
            if clientFD < 0 {
                if errno == EINTR { continue }
                break
            }
            handleClient(clientFD, expectedToken: token, port: port)
        }
    }

    private func handleClient(_ fd: Int32, expectedToken: String, port: UInt16) {
        defer { close(fd) }
        var yes: Int32 = 1
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &yes, socklen_t(MemoryLayout<Int32>.size))
        var tv = timeval(tv_sec: 20, tv_usec: 0)
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))

        var data = Data()
        var buf = [UInt8](repeating: 0, count: 4096)
        while data.count < 1024 * 1024 {
            let n = recv(fd, &buf, buf.count, 0)
            if n <= 0 { break }
            data.append(buf, count: n)
            if buf[0..<n].contains(0x0A) { break }
        }
        if let nl = data.firstIndex(of: 0x0A) {
            data = data.subdata(in: 0..<nl)
        }

        let response = routeRequest(data: data, expectedToken: expectedToken, port: port)
        if var json = try? JSONSerialization.data(withJSONObject: response, options: []) {
            json.append(0x0A)
            json.withUnsafeBytes { raw in
                guard let base = raw.baseAddress else { return }
                var sent = 0
                while sent < raw.count {
                    let n = send(fd, base.advanced(by: sent), raw.count - sent, 0)
                    if n <= 0 { break }
                    sent += n
                }
            }
        }
    }

    private func routeRequest(data: Data, expectedToken: String, port: UInt16) -> [String: Any] {
        guard let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return err(nil, "invalid_json", "Request must be a JSON object.")
        }
        let id = obj["id"] as? String
        guard (obj["token"] as? String) == expectedToken else {
            return err(id, "unauthorized", "Invalid runner token.")
        }
        guard let cmd = obj["command"] as? String, !cmd.isEmpty else {
            return err(id, "missing_command", "Missing command.")
        }
        let params = obj["params"] as? [String: Any] ?? [:]

        if let custom = Self.customHandlers[cmd] {
            do {
                return ok(id, try custom(params))
            } catch let runnerErr as ICMDRunnerError {
                return err(id, runnerErr.code, runnerErr.message)
            } catch {
                return err(id, "custom_command_failed", error.localizedDescription)
            }
        }

        switch cmd {
        case "ping":
            let alert = springboard.alerts.firstMatch
            return ok(id, [
                "mode": "xctest",
                "port": Int(port),
                "springboardAlertPresent": alert.exists,
                "timestamp": Date().timeIntervalSince1970
            ])
        case "listCommands":
            return ok(id, [
                "builtin": Self.builtInCommands,
                "custom": Array(Self.customHandlers.keys).sorted()
            ])
        case "systemAlert":
            return ok(id, inspectSystemAlert())
        case "dismissSystemAlert":
            return dismissSystemAlert(id: id, params: params)
        case "hidTap":
            return hidTap(id: id, params: params)
        case "hidSwipe":
            return hidSwipe(id: id, params: params)
        case "home":
            XCUIDevice.shared.press(.home)
            return ok(id, ["action": "home"])
        case "activateApp":
            guard let bundleId = params["bundleId"] as? String, !bundleId.isEmpty else {
                return err(id, "invalid_params", "Missing required parameter 'bundleId'.")
            }
            XCUIApplication(bundleIdentifier: bundleId).activate()
            return ok(id, ["action": "activateApp", "bundleId": bundleId])
        case "terminateApp":
            guard let bundleId = params["bundleId"] as? String, !bundleId.isEmpty else {
                return err(id, "invalid_params", "Missing required parameter 'bundleId'.")
            }
            XCUIApplication(bundleIdentifier: bundleId).terminate()
            return ok(id, ["action": "terminateApp", "bundleId": bundleId])
        case "systemShot":
            let screenshot = XCUIScreen.main.screenshot()
            let fmt = ((params["format"] as? String) ?? "png").lowercased()
            let quality = max(0.1, min(params["quality"] as? Double ?? 0.8, 1.0))
            let reqScale = params["scale"] as? Double
            var image = screenshot.image
            if let s = reqScale, s > 0, s < Double(image.scale) {
                let targetScale = CGFloat(max(0.25, s))
                let rfmt = UIGraphicsImageRendererFormat()
                rfmt.scale = targetScale
                rfmt.opaque = true
                image = UIGraphicsImageRenderer(size: image.size, format: rfmt).image { _ in
                    image.draw(in: CGRect(origin: .zero, size: image.size))
                }
            }
            let data: Data
            let outFmt: String
            if fmt == "jpeg" || fmt == "jpg" {
                guard let jpg = image.jpegData(compressionQuality: CGFloat(quality)) else {
                    return err(id, "system_shot_failed", "JPEG encoding failed.")
                }
                data = jpg
                outFmt = "jpeg"
            } else {
                data = (reqScale != nil) ? (image.pngData() ?? screenshot.pngRepresentation) : screenshot.pngRepresentation
                outFmt = "png"
            }
            return ok(id, [
                "format": outFmt,
                "dataBase64": data.base64EncodedString(),
                "pngBase64": outFmt == "png" ? data.base64EncodedString() : "",
                "width": Double(image.size.width),
                "height": Double(image.size.height),
                "scale": Double(image.scale),
                "bytes": data.count
            ])
        case "setClipboard":
            let text = params["text"] as? String ?? ""
            UIPasteboard.general.string = text
            return ok(id, ["action": "setClipboard", "length": text.count])
        case "stop":
            shouldStop = true
            return ok(id, ["stopping": true])
        default:
            return err(id, "unknown_command", "Unsupported runner command: \(cmd)")
        }
    }

    private func inspectSystemAlert() -> [String: Any] {
        let alert = springboard.alerts.firstMatch
        guard alert.exists else {
            return ["present": false, "title": "", "buttons": []]
        }
        let buttons = alert.buttons.allElementsBoundByIndex.map { $0.label }.filter { !$0.isEmpty }
        return ["present": true, "title": alert.label, "buttons": buttons]
    }

    private func dismissSystemAlert(id: String?, params: [String: Any]) -> [String: Any] {
        let alert = springboard.alerts.firstMatch
        let waitSec = params["wait"] as? Double ?? 0.5
        if !alert.exists && waitSec > 0 {
            _ = alert.waitForExistence(timeout: min(waitSec, 5.0))
        }
        guard alert.exists else {
            return ok(id, ["dismissed": false, "reason": "no_system_alert"])
        }
        let title = alert.label
        let buttons = alert.buttons.allElementsBoundByIndex
        let labels = buttons.map { $0.label }
        let requested = params["button"] as? String
        let contains = params["contains"] as? Bool ?? false
        let strategy = (params["strategy"] as? String ?? "allow").lowercased()
        let fallbackFirst = params["fallbackFirst"] as? Bool ?? false

        var chosen: XCUIElement?
        if let req = requested, !req.isEmpty {
            chosen = buttons.first { b in
                contains ? b.label.contains(req) : (b.label == req)
            }
            if chosen == nil {
                return err(id, "dismiss_system_alert_failed", "No button matching '\(req)' in \(labels).")
            }
        } else {
            let candidates = (strategy == "deny") ? Self.defaultDenyButtons : Self.defaultAllowButtons
            for cand in candidates {
                if let match = buttons.first(where: { $0.label == cand }) {
                    chosen = match
                    break
                }
            }
            if chosen == nil && fallbackFirst {
                chosen = buttons.first
            }
        }
        guard let target = chosen else {
            return err(id, "dismiss_system_alert_failed", "No matching safe button for strategy '\(strategy)' in \(labels).")
        }
        let tappedLabel = target.label
        target.tap()
        return ok(id, [
            "dismissed": true,
            "title": title,
            "button": tappedLabel,
            "availableButtons": labels
        ])
    }

    private func hidTap(id: String?, params: [String: Any]) -> [String: Any] {
        if let x = params["x"] as? Double, let y = params["y"] as? Double {
            let origin = springboard.coordinate(withNormalizedOffset: CGVector(dx: 0, dy: 0))
            origin.withOffset(CGVector(dx: x, dy: y)).tap()
            return ok(id, ["action": "hidTap.point", "x": x, "y": y])
        }
        if let bundleId = params["bundleId"] as? String, !bundleId.isEmpty,
           let label = (params["text"] as? String) ?? (params["label"] as? String), !label.isEmpty {
            let app = XCUIApplication(bundleIdentifier: bundleId)
            let el = app.descendants(matching: .any).matching(NSPredicate(format: "label == %@", label)).firstMatch
            guard el.exists else {
                return err(id, "hid_tap_failed", "No element matching '\(label)' in \(bundleId).")
            }
            el.tap()
            return ok(id, ["action": "hidTap.element", "bundleId": bundleId, "label": label])
        }
        return err(id, "hid_tap_failed", "Provide x/y coordinates or bundleId + text/label.")
    }

    private func hidSwipe(id: String?, params: [String: Any]) -> [String: Any] {
        guard let x1 = params["x1"] as? Double, let y1 = params["y1"] as? Double,
              let x2 = params["x2"] as? Double, let y2 = params["y2"] as? Double else {
            return err(id, "hid_swipe_failed", "Provide x1, y1, x2, y2 in points.")
        }
        let duration = max(0.01, min(params["duration"] as? Double ?? 0.08, 5.0))
        let repeatCount = max(1, min(params["repeat"] as? Int ?? 1, 50))
        let interval = max(0.05, min(params["interval"] as? Double ?? 0.8, 5.0))
        let distance = hypot(x2 - x1, y2 - y1)
        let velocityPtsPerSec = max(50.0, min(distance / duration, 15000.0))
        let velocity = XCUIGestureVelocity(rawValue: CGFloat(velocityPtsPerSec))
        let origin = springboard.coordinate(withNormalizedOffset: CGVector(dx: 0, dy: 0))
        let start = origin.withOffset(CGVector(dx: x1, dy: y1))
        let end = origin.withOffset(CGVector(dx: x2, dy: y2))
        for i in 0..<repeatCount {
            start.press(forDuration: 0.01, thenDragTo: end, withVelocity: velocity, thenHoldForDuration: 0.0)
            if i + 1 < repeatCount {
                Thread.sleep(forTimeInterval: interval)
            }
        }
        return ok(id, [
            "action": "hidSwipe",
            "repeat": repeatCount,
            "duration": duration,
            "distance": distance,
            "velocityPtsPerSec": velocityPtsPerSec
        ])
    }

    private func ok(_ id: String?, _ payload: [String: Any]) -> [String: Any] {
        var d: [String: Any] = ["status": "ok", "payload": payload]
        if let id { d["id"] = id }
        return d
    }

    private func err(_ id: String?, _ code: String, _ message: String) -> [String: Any] {
        var d: [String: Any] = ["status": "error", "error": ["code": code, "message": message]]
        if let id { d["id"] = id }
        return d
    }
}
