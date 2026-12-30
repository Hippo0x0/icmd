#!/usr/bin/env python3
"""Reproducible end-to-end latency benchmark for icmd (:47666 in-app vs :47667 XCTest sidecar)."""

import argparse
import importlib.machinery
import importlib.util
import json
import os
import statistics
import time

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


def bench_rpc(icmd, host, port, token, cmd, params, runs, warmup, timeout):
    for _ in range(warmup):
        icmd.send_once(host, port, token, cmd, params, timeout)
    samples_ms = []
    last_bytes = 0
    for _ in range(runs):
        t0 = time.perf_counter()
        payload = icmd.send_once(host, port, token, cmd, params, timeout)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        samples_ms.append(dt_ms)
        last_bytes = len(json.dumps(payload).encode("utf-8"))
    s = sorted(samples_ms)
    return {
        "runs": runs,
        "min_ms": round(s[0], 2),
        "p50_ms": round(percentile(s, 50), 2),
        "mean_ms": round(statistics.mean(s), 2),
        "p95_ms": round(percentile(s, 95), 2),
        "p99_ms": round(percentile(s, 99), 2),
        "max_ms": round(s[-1], 2),
        "payload_kb": round(last_bytes / 1024.0, 1),
    }


def main():
    icmd = load_icmd()
    p = argparse.ArgumentParser(description="Benchmark icmd in-app (:47666) vs XCTest sidecar (:47667) RPC latency.")
    p.add_argument("--token", default=icmd.default_token())
    p.add_argument("--device", help="Physical device name or ID.")
    p.add_argument("--udid", help="Physical device UDID.")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=icmd.DEFAULT_PORT)
    p.add_argument("--runner-port", type=int, default=icmd.DEFAULT_RUNNER_PORT)
    p.add_argument("--runs", type=int, default=20, help="Measured iterations per command (default: 20).")
    p.add_argument("--warmup", type=int, default=2, help="Warmup iterations per command (default: 2).")
    p.add_argument("--timeout", type=float, default=15.0)
    p.add_argument("--skip-runner", action="store_true", help="Skip XCTest sidecar (:47667) benchmark.")
    p.add_argument("--json-out", help="Optional path to save raw JSON summary.")
    args = p.parse_args()

    results = []

    with icmd.connect_port(args, args.port) as (h, pt):
        ping_info = icmd.send_once(h, pt, args.token, "ping", {}, args.timeout)
        in_app_cases = [
            ("in-app (:47666)", "ping", {}),
            ("in-app (:47666)", "modal", {}),
            ("in-app (:47666)", "viewTree(depth=4)", {"maxDepth": 4, "includeHidden": False}),
            ("in-app (:47666)", "viewTree(depth=8)", {"maxDepth": 8, "includeHidden": False}),
            ("in-app (:47666)", "captureScreen", {"afterScreenUpdates": True}),
        ]
        for layer, label, params in in_app_cases:
            rpc = label.split("(")[0]
            stats = bench_rpc(icmd, h, pt, args.token, rpc, params, args.runs, args.warmup, args.timeout)
            results.append({"layer": layer, "command": label, **stats})

    if not args.skip_runner:
        try:
            with icmd.connect_port(args, args.runner_port) as (rh, rpt):
                runner_cases = [
                    ("xctest (:47667)", "ping", {}),
                    ("xctest (:47667)", "systemAlert", {}),
                    ("xctest (:47667)", "systemShot", {}),
                ]
                for layer, label, params in runner_cases:
                    stats = bench_rpc(icmd, rh, rpt, args.token, label, params, args.runs, args.warmup, args.timeout)
                    results.append({"layer": layer, "command": label, **stats})
        except Exception as err:
            print(f"[warn] XCTest sidecar (:47667) unavailable, skipped: {err}")

    print(f"\nTarget: bundle={ping_info.get('bundleIdentifier')} | udid={args.udid or args.device or args.host} | runs={args.runs} (warmup={args.warmup})\n")
    print("| Channel | Command | p50 (ms) | Mean (ms) | p95 (ms) | p99 (ms) | Payload (KB) |")
    print("|---|---|---:|---:|---:|---:|---:|")
    for r in results:
        print(
            f"| {r['layer']} | `{r['command']}` | {r['p50_ms']:.2f} | {r['mean_ms']:.2f} | "
            f"{r['p95_ms']:.2f} | {r['p99_ms']:.2f} | {r['payload_kb']:.1f} |"
        )

    if args.json_out:
        out = {
            "target": ping_info,
            "runs": args.runs,
            "warmup": args.warmup,
            "results": results,
        }
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, ensure_ascii=False)
        print(f"\nSaved JSON report to {os.path.abspath(args.json_out)}")


if __name__ == "__main__":
    main()
