#!/usr/bin/env python3
"""Apples-to-apples physical-device latency benchmark: icmd (:47666) vs WebDriverAgent (:8100)."""

import argparse
import contextlib
import importlib.machinery
import importlib.util
import json
import os
import statistics
import subprocess
import time
import urllib.error
import urllib.request

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICMD_PATH = os.path.join(REPO_ROOT, "bin", "icmd")


def load_icmd():
    loader = importlib.machinery.SourceFileLoader("icmd_cli", ICMD_PATH)
    spec = importlib.util.spec_from_loader("icmd_cli", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def percentile(sorted_vals, pct):
    if not sorted_vals:
        return 0.0
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = idx - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def summarize(samples_ms, last_bytes):
    s = sorted(samples_ms)
    return {
        "runs": len(s),
        "samples_ms": [round(x, 2) for x in samples_ms],
        "min_ms": round(s[0], 2),
        "p50_ms": round(percentile(s, 50), 2),
        "mean_ms": round(statistics.mean(s), 2),
        "p95_ms": round(percentile(s, 95), 2),
        "max_ms": round(s[-1], 2),
        "payload_kb": round(last_bytes / 1024.0, 1),
    }


def http_get(url, timeout=30.0):
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def http_post(url, body, timeout=30.0):
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


@contextlib.contextmanager
def iproxy_tunnel(udid, remote_port, icmd):
    if not udid:
        yield "127.0.0.1", remote_port
        return
    local_port = icmd.find_free_local_port()
    proc = subprocess.Popen(
        ["iproxy", "-u", udid, f"{local_port}:{remote_port}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(0.4)
    try:
        yield "127.0.0.1", local_port
    finally:
        proc.terminate()
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=2)
        if proc.poll() is None:
            proc.kill()


def bench_wda(base_url, path, runs, warmup, timeout=30.0):
    url = f"{base_url}{path}"
    for _ in range(warmup):
        http_get(url, timeout=timeout)
    samples = []
    last_bytes = 0
    for _ in range(runs):
        t0 = time.perf_counter()
        _, body = http_get(url, timeout=timeout)
        samples.append((time.perf_counter() - t0) * 1000.0)
        last_bytes = len(body)
    return summarize(samples, last_bytes)


def bench_icmd(icmd, host, port, token, cmd, params, runs, warmup, timeout=15.0):
    for _ in range(warmup):
        icmd.send_once(host, port, token, cmd, params, timeout)
    samples = []
    last_bytes = 0
    for _ in range(runs):
        t0 = time.perf_counter()
        payload = icmd.send_once(host, port, token, cmd, params, timeout)
        samples.append((time.perf_counter() - t0) * 1000.0)
        last_bytes = len(json.dumps(payload).encode("utf-8"))
    return summarize(samples, last_bytes)


def main():
    icmd = load_icmd()
    p = argparse.ArgumentParser(description="Benchmark icmd (:47666) vs WebDriverAgent (:8100) on the same live iOS screen.")
    p.add_argument("--udid", help="Physical device UDID.")
    p.add_argument("--device", help="Physical device name.")
    p.add_argument("--token", default=icmd.default_token())
    p.add_argument("--icmd-port", type=int, default=47666)
    p.add_argument("--wda-port", type=int, default=8100)
    p.add_argument("--runs", type=int, default=10)
    p.add_argument("--warmup", type=int, default=2)
    p.add_argument("--custom-cmd", default="getShellRuntime", help="Optional app-defined business-state RPC to benchmark.")
    p.add_argument("--shot-out", help="Optional path to save a live PNG screenshot of the benchmarked screen.")
    p.add_argument("--json-out", required=True)
    args = p.parse_args()

    udid = args.udid or icmd.resolve_udid(args.device)
    out = {"udid": udid, "runs": args.runs, "warmup": args.warmup, "icmd": {}, "wda": {}, "comparisons": []}

    with iproxy_tunnel(udid, args.icmd_port, icmd) as (ih, ip), iproxy_tunnel(udid, args.wda_port, icmd) as (wh, wp):
        wda_base = f"http://{wh}:{wp}"
        # Wait for both
        icmd.wait_for_server(ih, ip, args.token, 5.0, None)
        ping_info = icmd.send_once(ih, ip, args.token, "ping", {}, 5.0)
        out["bundleIdentifier"] = ping_info.get("bundleIdentifier")

        _, status_raw = http_get(f"{wda_base}/status", timeout=10.0)
        status_json = json.loads(status_raw.decode("utf-8"))
        session_id = status_json.get("sessionId")
        if not session_id:
            _, s_raw = http_post(f"{wda_base}/session", {"capabilities": {}}, timeout=15.0)
            session_id = json.loads(s_raw.decode("utf-8")).get("sessionId")

        print(f"Benchmarking live app={out['bundleIdentifier']} on UDID={udid} (WDA session={session_id})")

        # 1. Health / Ping
        out["icmd"]["ping"] = bench_icmd(icmd, ih, ip, args.token, "ping", {}, args.runs, args.warmup)
        out["wda"]["status"] = bench_wda(wda_base, "/status", args.runs, args.warmup)

        # 2. UI Tree Inspection (depth=8 vs WDA /source XML & JSON)
        out["icmd"]["viewTree_d8"] = bench_icmd(
            icmd, ih, ip, args.token, "viewTree", {"maxDepth": 8, "includeHidden": False}, args.runs, args.warmup
        )
        out["wda"]["source_xml"] = bench_wda(wda_base, "/source", args.runs, args.warmup, timeout=45.0)
        out["wda"]["source_json"] = bench_wda(wda_base, "/source?format=json", args.runs, args.warmup, timeout=45.0)

        # 3. Modal / Alert Inspection (optional on older icmd 1.x builds)
        try:
            out["icmd"]["modal"] = bench_icmd(icmd, ih, ip, args.token, "modal", {}, args.runs, args.warmup)
        except Exception as err:
            out["icmd"]["modal"] = {"error": str(err)}
        alert_path = f"/session/{session_id}/wda/alert/buttons" if session_id else "/wda/alert/buttons"
        out["wda"]["alert_buttons"] = bench_wda(wda_base, alert_path, args.runs, args.warmup)

        # 4. Screenshot
        out["icmd"]["captureScreen"] = bench_icmd(
            icmd, ih, ip, args.token, "captureScreen", {"afterScreenUpdates": True}, args.runs, args.warmup
        )
        out["wda"]["screenshot"] = bench_wda(wda_base, "/screenshot", args.runs, args.warmup)

        # 5. Optional Business-State RPC (WDA has no equivalent)
        if args.custom_cmd:
            try:
                out["icmd"]["custom_rpc"] = {
                    "command": args.custom_cmd,
                    **bench_icmd(icmd, ih, ip, args.token, args.custom_cmd, {}, args.runs, args.warmup),
                }
            except Exception as err:
                out["icmd"]["custom_rpc"] = {"command": args.custom_cmd, "error": str(err)}

        if args.shot_out:
            import base64
            shot_payload = icmd.send_once(ih, ip, args.token, "captureScreen", {"afterScreenUpdates": True}, 15.0)
            os.makedirs(os.path.dirname(os.path.abspath(args.shot_out)), exist_ok=True)
            with open(args.shot_out, "wb") as sf:
                sf.write(base64.b64decode(shot_payload["pngBase64"]))

    pairs = [
        ("Health / Ping", "ping", "status"),
        ("UI Tree (vs WDA XML)", "viewTree_d8", "source_xml"),
        ("UI Tree (vs WDA JSON)", "viewTree_d8", "source_json"),
        ("Modal / Alert Check", "modal", "alert_buttons"),
        ("Screenshot", "captureScreen", "screenshot"),
    ]
    print("\n| Operation | icmd p50 (ms) | WDA p50 (ms) | Speedup (WDA / icmd) |")
    print("|---|---:|---:|---:|")
    for label, ik, wk in pairs:
        if "p50_ms" not in out["icmd"].get(ik, {}):
            continue
        ip50 = out["icmd"][ik]["p50_ms"]
        wp50 = out["wda"][wk]["p50_ms"]
        speedup = round(wp50 / ip50, 1) if ip50 > 0 else 0.0
        out["comparisons"].append({
            "operation": label,
            "icmd_key": ik,
            "wda_key": wk,
            "icmd_p50_ms": ip50,
            "wda_p50_ms": wp50,
            "speedup_x": speedup,
        })
        print(f"| {label} | {ip50:.2f} | {wp50:.2f} | **{speedup:.1f}x** |")
    if "p50_ms" in out["icmd"].get("custom_rpc", {}):
        cr = out["icmd"]["custom_rpc"]
        print(f"| Business RPC (`{cr['command']}`) | {cr['p50_ms']:.2f} | N/A (unsupported) | **Only in icmd** |")

    with open(args.json_out, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(f"\nSaved JSON to {args.json_out}")


if __name__ == "__main__":
    main()
