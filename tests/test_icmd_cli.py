#!/usr/bin/env python3
"""Minimal end-to-end integration tests for `bin/icmd` CLI & JSON-RPC protocol."""

import base64
import importlib.machinery
import importlib.util
import json
import os
import socketserver
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICMD_PATH = os.path.join(REPO_ROOT, "bin", "icmd")
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def load_icmd_module():
    loader = importlib.machinery.SourceFileLoader("icmd_cli", ICMD_PATH)
    spec = importlib.util.spec_from_loader("icmd_cli", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class MockRPCServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, handler_fn, token="icmd-test"):
        self.handler_fn = handler_fn
        self.token = token
        self.received = []
        super().__init__(("127.0.0.1", 0), _MockRPCHandler)
        self.thread = threading.Thread(target=self.serve_forever, daemon=True)
        self.thread.start()

    @property
    def port(self):
        return self.server_address[1]

    def close(self):
        self.shutdown()
        self.server_close()


class _MockRPCHandler(socketserver.StreamRequestHandler):
    def handle(self):
        raw = self.rfile.readline()
        if not raw:
            return
        req = json.loads(raw.decode("utf-8"))
        self.server.received.append(req)
        req_id = req.get("id")
        if req.get("token") != self.server.token:
            resp = {
                "id": req_id,
                "status": "error",
                "error": {"code": "unauthorized", "message": "Invalid token."},
            }
        else:
            resp = self.server.handler_fn(req_id, req.get("command"), req.get("params") or {})
        self.wfile.write((json.dumps(resp) + "\n").encode("utf-8"))


class ICMDIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.in_app_dismiss = False

        def handle_in_app(req_id, cmd, params):
            if cmd == "ping":
                return {"id": req_id, "status": "ok", "payload": {"appState": "active", "bundleIdentifier": "com.example.demo"}}
            if cmd == "listCommands":
                return {"id": req_id, "status": "ok", "payload": {"builtin": ["ping", "listCommands", "autoScroll"], "custom": ["openURL"]}}
            if cmd == "modal":
                return {"id": req_id, "status": "ok", "payload": {"present": self.in_app_dismiss, "kind": "alert" if self.in_app_dismiss else "none"}}
            if cmd == "dismissModal":
                return {"id": req_id, "status": "ok", "payload": {"dismissed": self.in_app_dismiss, "silent": bool(params.get("silent"))}}
            if cmd == "captureScreen":
                return {"id": req_id, "status": "ok", "payload": {"pngBase64": base64.b64encode(TINY_PNG).decode("ascii")}}
            return {"id": req_id, "status": "error", "error": {"code": "unknown_command", "message": cmd}}

        def handle_runner(req_id, cmd, params):
            if cmd == "ping":
                return {"id": req_id, "status": "ok", "payload": {"mode": "xctest", "springboardAlertPresent": True}}
            if cmd == "listCommands":
                return {"id": req_id, "status": "ok", "payload": {"builtin": ["ping", "home", "systemShot"], "custom": []}}
            if cmd == "systemAlert":
                return {"id": req_id, "status": "ok", "payload": {"present": True, "title": "Allow Paste", "buttons": ["Allow Paste", "Don't Allow"]}}
            if cmd == "dismissSystemAlert":
                return {"id": req_id, "status": "ok", "payload": {"dismissed": True, "button": "Allow Paste"}}
            if cmd == "hidSwipe":
                return {"id": req_id, "status": "ok", "payload": {"action": "hidSwipe", "duration": params["duration"], "repeat": params["repeat"]}}
            if cmd == "home":
                return {"id": req_id, "status": "ok", "payload": {"action": "home"}}
            if cmd == "activateApp":
                return {"id": req_id, "status": "ok", "payload": {"action": "activateApp", "bundleId": params["bundleId"]}}
            if cmd == "systemShot":
                return {"id": req_id, "status": "ok", "payload": {"pngBase64": base64.b64encode(TINY_PNG).decode("ascii")}}
            return {"id": req_id, "status": "error", "error": {"code": "unknown_command", "message": cmd}}

        self.in_app = MockRPCServer(handle_in_app)
        self.runner = MockRPCServer(handle_runner)

    def tearDown(self):
        self.in_app.close()
        self.runner.close()

    def run_cli(self, *extra_args, token="icmd-test"):
        cmd = [
            sys.executable,
            ICMD_PATH,
            "--token", token,
            "--host", "127.0.0.1",
            "--port", str(self.in_app.port),
            "--runner-port", str(self.runner.port),
            *extra_args,
        ]
        return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def test_ping_both_channels_and_auth_rejection(self):
        r1 = self.run_cli("ping")
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertEqual(json.loads(r1.stdout)["bundleIdentifier"], "com.example.demo")

        r2 = self.run_cli("ping", "--runner")
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertEqual(json.loads(r2.stdout)["mode"], "xctest")

        bad = self.run_cli("ping", token="wrong-token")
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("unauthorized", bad.stderr)

    def test_dismiss_auto_fallback_and_in_app_silent(self):
        # In-app has no modal -> auto fallback hits XCTest sidecar
        self.in_app_dismiss = False
        r = self.run_cli("dismiss")
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual(data["layer"], "xctest-sidecar")
        self.assertTrue(data["dismissed"])

        # In-app silent mode stays on :47666 and forwards silent=True
        self.in_app_dismiss = True
        r2 = self.run_cli("dismiss", "--in-app", "--silent")
        self.assertEqual(r2.returncode, 0, r2.stderr)
        data2 = json.loads(r2.stdout)
        self.assertEqual(data2["layer"], "in-app")
        self.assertTrue(data2["silent"])

    def test_shots_swipe_home_app_and_list_commands(self):
        with tempfile.TemporaryDirectory() as td:
            p1 = os.path.join(td, "app.png")
            p2 = os.path.join(td, "sys.png")
            self.assertEqual(self.run_cli("shot", "-o", p1).returncode, 0)
            self.assertEqual(self.run_cli("shot", "--system", "-o", p2).returncode, 0)
            with open(p1, "rb") as f:
                self.assertEqual(f.read(), TINY_PNG)
            with open(p2, "rb") as f:
                self.assertEqual(f.read(), TINY_PNG)

        r_swipe = self.run_cli("swipe", "--x1", "200", "--y1", "600", "--x2", "200", "--y2", "200", "--duration", "0.35")
        self.assertEqual(r_swipe.returncode, 0, r_swipe.stderr)
        self.assertAlmostEqual(json.loads(r_swipe.stdout)["duration"], 0.35)

        self.assertEqual(json.loads(self.run_cli("home").stdout)["action"], "home")
        self.assertEqual(json.loads(self.run_cli("app", "activate", "com.example.demo").stdout)["bundleId"], "com.example.demo")
        self.assertIn("openURL", json.loads(self.run_cli("send", "listCommands").stdout)["custom"])
        self.assertIn("systemShot", json.loads(self.run_cli("send", "--runner", "listCommands").stdout)["builtin"])

    def test_runner_device_resolution_physical_and_simulator(self):
        mod = load_icmd_module()
        with mock.patch.object(mod, "resolve_udid", return_value="PHYS-UDID-1"):
            self.assertEqual(mod.resolve_destination(device_name_or_id="iPhone17Pro"), "id=PHYS-UDID-1")

        with mock.patch.object(mod, "resolve_udid", return_value=None), \
             mock.patch.object(mod, "resolve_simulator_udid", return_value="SIM-UDID-17"):
            self.assertEqual(
                mod.resolve_destination(device_name_or_id="iPhone 17"),
                "platform=iOS Simulator,id=SIM-UDID-17",
            )

        with mock.patch.object(sys, "argv", ["icmd", "runner", "start", "--device", "iPhone 17", "--team-id", "TEAM123"]):
            args = mod.parse_args()
            self.assertEqual(args.command, "runner")
            self.assertEqual(args.action, "start")
            self.assertEqual(args.runner_device, "iPhone 17")
            self.assertEqual(args.team_id, "TEAM123")


if __name__ == "__main__":
    unittest.main(verbosity=2)
