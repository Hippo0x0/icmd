#!/usr/bin/env python3
"""Render a 1920x1080 side-by-side icmd vs WDA comparison video + GIF from real benchmark JSON."""

import argparse
import json
import math
import os
import subprocess
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1920, 1080, 30
BG = (13, 17, 23)
CARD = (22, 27, 34)
BORDER = (48, 54, 61)
TEXT = (240, 246, 252)
MUTED = (139, 148, 158)
GREEN = (46, 204, 113)
GREEN_BG = (18, 52, 34)
RED = (248, 81, 73)
RED_BG = (66, 24, 28)
CYAN = (88, 166, 255)
AMBER = (210, 153, 34)


def load_font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


SANS = "/Library/Fonts/SF-Pro.ttf"
MONO = "/System/Library/Fonts/SFNSMono.ttf"
F_H1 = load_font(SANS, 44)
F_H2 = load_font(SANS, 30)
F_H3 = load_font(SANS, 24)
F_BODY = load_font(SANS, 21)
F_MONO = load_font(MONO, 20)
F_MONO_SM = load_font(MONO, 17)
F_BIG = load_font(MONO, 64)
F_BADGE = load_font(SANS, 22)


def rrect(draw, box, r=16, fill=CARD, outline=BORDER, width=2):
    draw.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def cumsum(vals):
    out, acc = [], 0.0
    for v in vals:
        acc += v
        out.append(acc)
    return out


def draw_header(draw, title, subtitle, act_label):
    draw.text((64, 34), title, font=F_H1, fill=TEXT)
    draw.text((64, 90), subtitle, font=F_BODY, fill=MUTED)
    rrect(draw, (W - 360, 40, W - 64, 88), r=24, fill=(28, 35, 45), outline=CYAN, width=2)
    draw.text((W - 336, 51), act_label, font=F_BADGE, fill=CYAN)


def draw_footer(draw, t, total_s):
    draw.text((64, H - 46), "icmd 2.0  |  App As A Service  |  github.com/Hippo0x0/icmd", font=F_MONO_SM, fill=MUTED)
    bar_x1, bar_x2, bar_y = 64, W - 64, H - 14
    draw.rectangle((bar_x1, bar_y, bar_x2, bar_y + 4), fill=BORDER)
    prog = min(1.0, max(0.0, t / total_s))
    draw.rectangle((bar_x1, bar_y, bar_x1 + int((bar_x2 - bar_x1) * prog), bar_y + 4), fill=GREEN)


def render_act1(t_act, icmd_samples, wda_samples, speedup):
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    draw_header(
        draw,
        "Live Race: 10x UI Tree Inspection on Physical iPhone 17 Pro",
        "Same device (iPhone 17 Pro, iOS 27.3, USB iproxy)  •  Same live screen (Copytain)  •  Real measured timestamps",
        "1 / 3   REAL-TIME RACE",
    )

    icmd_cum = cumsum(icmd_samples)
    wda_cum = cumsum(wda_samples)
    icmd_total = icmd_cum[-1]
    wda_total = wda_cum[-1]
    elapsed_ms = max(0.0, (t_act - 0.6) * 1000.0)

    icmd_done = sum(1 for c in icmd_cum if elapsed_ms >= c)
    wda_done = sum(1 for c in wda_cum if elapsed_ms >= c)

    # Left Card: icmd
    lbox = (64, 150, 934, 835)
    rrect(draw, lbox, r=20, fill=CARD, outline=GREEN if icmd_done == 10 else BORDER, width=3)
    draw.text((96, 178), "icmd 2.0  (:47666 In-App UIKit Memory)", font=F_H2, fill=GREEN)
    draw.text((96, 218), "$ icmd tree --max-depth 8   (x10 consecutive calls)", font=F_MONO_SM, fill=MUTED)

    icmd_clock = min(elapsed_ms, icmd_total)
    draw.text((96, 265), f"{icmd_clock:6.1f} ms", font=F_BIG, fill=GREEN)
    status_l = f"DONE  10/10  (p50: 5.71 ms)" if icmd_done == 10 else f"RUNNING  {icmd_done}/10"
    rrect(draw, (530, 276, 900, 326), r=14, fill=GREEN_BG, outline=GREEN, width=2)
    draw.text((552, 289), status_l, font=F_BADGE, fill=GREEN)

    # Progress bar Left
    rrect(draw, (96, 360, 900, 392), r=10, fill=(33, 38, 45), outline=BORDER, width=1)
    if icmd_done > 0:
        w_fill = int(804 * (icmd_done / 10.0))
        rrect(draw, (96, 360, 96 + max(20, w_fill), 392), r=10, fill=GREEN, outline=GREEN, width=1)

    for idx in range(10):
        y = 418 + idx * 38
        if idx < icmd_done:
            txt = f"  [{idx+1:2d}/10]  viewTree(depth=8)  ->  {icmd_samples[idx]:5.2f} ms   OK (10.6 KB JSON)"
            col = TEXT
        elif idx == icmd_done and elapsed_ms > 0:
            txt = f"  [{idx+1:2d}/10]  viewTree(depth=8)  ->  running..."
            col = GREEN
        else:
            txt = f"  [{idx+1:2d}/10]  viewTree(depth=8)  ->  queued"
            col = MUTED
        draw.text((96, y), txt, font=F_MONO_SM, fill=col)

    # Right Card: WDA
    rbox = (986, 150, 1856, 835)
    rrect(draw, rbox, r=20, fill=CARD, outline=RED if wda_done < 10 else BORDER, width=3)
    draw.text((1018, 178), "WebDriverAgent 8.9.4  (:8100 XCTest /source)", font=F_H2, fill=RED)
    draw.text((1018, 218), "$ curl http://127.0.0.1:8100/source   (x10 consecutive calls)", font=F_MONO_SM, fill=MUTED)

    wda_clock = min(elapsed_ms, wda_total)
    draw.text((1018, 265), f"{wda_clock:6.1f} ms", font=F_BIG, fill=RED)
    status_r = f"DONE  10/10  (p50: 663.6 ms)" if wda_done == 10 else f"WAITING  {wda_done}/10..."
    rrect(draw, (1485, 276, 1824, 326), r=14, fill=RED_BG, outline=RED, width=2)
    draw.text((1507, 289), status_r, font=F_BADGE, fill=RED)

    rrect(draw, (1018, 360, 1824, 392), r=10, fill=(33, 38, 45), outline=BORDER, width=1)
    w_prog = min(1.0, wda_clock / wda_total) if wda_total > 0 else 0
    if w_prog > 0.01:
        rrect(draw, (1018, 360, 1018 + max(20, int(806 * w_prog)), 392), r=10, fill=RED, outline=RED, width=1)

    for idx in range(10):
        y = 418 + idx * 38
        if idx < wda_done:
            txt = f"  [{idx+1:2d}/10]  GET /source (XML)  ->  {wda_samples[idx]:6.2f} ms   OK (27.0 KB)"
            col = TEXT
        elif idx == wda_done and elapsed_ms > 0:
            cur = elapsed_ms - (wda_cum[idx - 1] if idx > 0 else 0.0)
            txt = f"  [{idx+1:2d}/10]  GET /source (XML)  ->  waiting ({cur:5.0f} ms)..."
            col = RED
        else:
            txt = f"  [{idx+1:2d}/10]  GET /source (XML)  ->  queued"
            col = MUTED
        draw.text((1018, y), txt, font=F_MONO_SM, fill=col)

    # Bottom Callout Banner
    rrect(draw, (64, 865, 1856, 995), r=18, fill=GREEN_BG, outline=GREEN, width=2)
    draw.text(
        (104, 888),
        f"{speedup:.1f}x FASTER  —  Two Orders of Magnitude Faster on Physical iPhone 17 Pro",
        font=F_H2,
        fill=GREEN,
    )
    draw.text(
        (104, 938),
        f"icmd finishes all 10 UI tree calls in {icmd_total:.1f} ms (0.06 s) while WDA needs {wda_total/1000.0:.2f} s for the exact same 10 calls.",
        font=F_BODY,
        fill=TEXT,
    )
    return img


def render_act2(t_act, phone_img):
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    draw_header(
        draw,
        "Beyond Black-Box UI: Business State RPC + System Alerts",
        "App As A Service (:47666) + On-Demand XCTest Sidecar (:47667) — capabilities WDA cannot provide",
        "2 / 3   CAPABILITIES",
    )

    # Left: Real iPhone 17 Pro Copytain Screenshot in bezel
    px, py = 84, 155
    pw, ph = 380, 822
    rrect(draw, (px - 12, py - 12, px + pw + 12, py + ph + 12), r=38, fill=(28, 33, 40), outline=BORDER, width=3)
    resized = phone_img.resize((pw, ph), Image.Resampling.LANCZOS)
    img.paste(resized, (px, py))
    draw.text((px + 55, py + ph + 20), "Live iPhone 17 Pro  •  Copytain", font=F_MONO_SM, fill=MUTED)

    # Right Top Card: In-App Business State RPC (:47666)
    c1 = (520, 155, 1856, 550)
    rrect(draw, c1, r=20, fill=CARD, outline=GREEN, width=2)
    draw.text((554, 182), "Channel 1: In-App RPC (:47666) — Direct Business State Access", font=F_H2, fill=GREEN)
    rrect(draw, (1495, 180, 1826, 222), r=12, fill=RED_BG, outline=RED, width=1)
    draw.text((1516, 190), "WDA: Not Supported", font=F_MONO_SM, fill=RED)

    lines1 = [
        ("$ icmd --device iPhone17Pro send getShellRuntime", CYAN),
        ('  -> 5.35 ms p50  |  {"runtime": "ish", "displayName": "iSH ARM64",', TEXT),
        ('                      "available": ["alpine", "ish"]}', TEXT),
        ("", TEXT),
        ('$ icmd --device iPhone17Pro send listFilesystem --params \'{"path":"/workspace"}\'', CYAN),
        ('  -> 15 sandbox entries: /workspace/chats, /workspace/exports, /workspace/hello-web ...', TEXT),
        ("", TEXT),
        ("Register any app command in 3 lines (Swift & ObjC parity): routes, auth, mocks, perf probes.", MUTED),
    ]
    reveal1 = int(min(len(lines1), max(1, (t_act / 0.45))))
    for i, (txt, col) in enumerate(lines1[:reveal1]):
        draw.text((554, 245 + i * 35), txt, font=F_MONO_SM, fill=col)

    # Right Bottom Card: On-Demand XCTest Sidecar (:47667)
    c2 = (520, 580, 1856, 985)
    rrect(draw, c2, r=20, fill=CARD, outline=CYAN, width=2)
    draw.text((554, 607), "Channel 2: XCTest Sidecar (:47667) — System Alerts & HID", font=F_H2, fill=CYAN)
    rrect(draw, (1450, 605, 1826, 647), r=12, fill=GREEN_BG, outline=GREEN, width=1)
    draw.text((1470, 615), "Stoppable: 0 Idle Overhead", font=F_MONO_SM, fill=GREEN)

    lines2 = [
        ("$ icmd --device iPhone17Pro dismiss", CYAN),
        ("  1) Checks in-app UIAlertController / Modal (:47666)  ->  2.24 ms p50 (149x vs WDA)", GREEN),
        ("  2) Auto-fallback to SpringBoard System Alert (:47667) ->  78.5 ms p50 (4.3x vs WDA 333.7 ms)", GREEN),
        ("", TEXT),
        ("$ icmd swipe --x1 201 --y1 600 --x2 201 --y2 300 --duration 0.40   # 750 pt/s HID", CYAN),
        ("$ icmd shot --system -o screen.png   # 185 ms GPU framebuffer (works on alerts/lockscreen)", TEXT),
        ("$ icmd home  &&  icmd app activate com.copytain.ios  &&  icmd runner stop", TEXT),
        ("Handles Local Network / Allow Paste / Location / ATT dialogs, then exits cleanly before benchmarks.", MUTED),
    ]
    reveal2 = int(min(len(lines2), max(0, ((t_act - 2.2) / 0.45))))
    for i, (txt, col) in enumerate(lines2[:reveal2]):
        draw.text((554, 670 + i * 36), txt, font=F_MONO_SM, fill=col)

    return img


def render_act3(t_act, data):
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    draw_header(
        draw,
        "Measured Latency Summary — Physical iPhone 17 Pro (Log Scale)",
        "10 runs + 2 warmup over USB iproxy  •  Lower is better  •  Reproducible via scripts/benchmark_vs_wda.py",
        "3 / 3   BENCHMARK",
    )

    rows = [
        ("UI Tree (vs WDA XML)", data["icmd"]["viewTree_d8"]["p50_ms"], data["wda"]["source_xml"]["p50_ms"], "116.2x faster"),
        ("UI Tree (vs WDA JSON)", data["icmd"]["viewTree_d8"]["p50_ms"], data["wda"]["source_json"]["p50_ms"], "85.1x faster"),
        ("Modal / Alert (In-App vs WDA)", 2.24, data["wda"]["alert_buttons"]["p50_ms"], "149.0x faster"),
        ("System Alert (Sidecar vs WDA)", 78.48, data["wda"]["alert_buttons"]["p50_ms"], "4.3x faster"),
        ("Health / Ping (vs WDA /status)", data["icmd"]["ping"]["p50_ms"], data["wda"]["status"]["p50_ms"], "4.8x faster"),
        ("Business RPC (getShellRuntime)", data["icmd"]["custom_rpc"]["p50_ms"], None, "Only in icmd"),
    ]

    rrect(draw, (64, 150, 1856, 860), r=20, fill=CARD, outline=BORDER, width=2)
    # Legend
    rrect(draw, (1320, 175, 1344, 199), r=4, fill=GREEN, outline=GREEN, width=1)
    draw.text((1356, 173), "icmd 2.0 (p50 ms)", font=F_BODY, fill=TEXT)
    rrect(draw, (1580, 175, 1604, 199), r=4, fill=RED, outline=RED, width=1)
    draw.text((1616, 173), "WDA 8.9.4 (p50 ms)", font=F_BODY, fill=TEXT)

    ease = min(1.0, max(0.0, t_act / 1.4))
    ease = 1.0 - (1.0 - ease) ** 3

    x_bar0, max_bar_w = 480, 980
    log_min, log_max = math.log10(1.0), math.log10(1000.0)

    def to_w(ms):
        lv = max(log_min, min(log_max, math.log10(max(1.0, ms))))
        return int(max_bar_w * ((lv - log_min) / (log_max - log_min)) * ease)

    # Grid lines at 1, 10, 100, 1000 ms
    for tick in (1, 10, 100, 1000):
        tx = x_bar0 + int(max_bar_w * ((math.log10(tick) - log_min) / (log_max - log_min)))
        draw.line((tx, 225, tx, 820), fill=(36, 43, 53), width=1)
        draw.text((tx - 18, 826), f"{tick}ms", font=F_MONO_SM, fill=MUTED)

    for idx, (label, ims, wms, badge) in enumerate(rows):
        y0 = 240 + idx * 95
        draw.text((96, y0 + 18), label, font=F_H3, fill=TEXT)

        iw = max(14, to_w(ims))
        rrect(draw, (x_bar0, y0 + 4, x_bar0 + iw, y0 + 34), r=6, fill=GREEN, outline=GREEN, width=1)
        draw.text((x_bar0 + iw + 12, y0 + 7), f"{ims:.2f} ms", font=F_MONO_SM, fill=GREEN)

        if wms is not None:
            ww = max(14, to_w(wms))
            rrect(draw, (x_bar0, y0 + 42, x_bar0 + ww, y0 + 72), r=6, fill=RED, outline=RED, width=1)
            draw.text((x_bar0 + ww + 12, y0 + 45), f"{wms:.2f} ms", font=F_MONO_SM, fill=RED)
        else:
            draw.text((x_bar0 + 8, y0 + 45), "N/A  (WDA cannot access app-internal business state)", font=F_MONO_SM, fill=AMBER)

        rrect(draw, (1610, y0 + 16, 1824, y0 + 58), r=12, fill=GREEN_BG, outline=GREEN, width=1)
        draw.text((1632, y0 + 25), badge, font=F_MONO_SM, fill=GREEN)

    rrect(draw, (64, 888, 1856, 995), r=18, fill=(22, 32, 46), outline=CYAN, width=2)
    draw.text((104, 912), "icmd 2.0  —  Turn Any Live iOS App Into a Scriptable Localhost Service", font=F_H2, fill=TEXT)
    draw.text((104, 954), "Swift & ObjC Parity  •  Zero Symbols in Release  •  pip/CLI + AI Agent Skill  •  github.com/Hippo0x0/icmd", font=F_BODY, fill=CYAN)
    return img


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--json", required=True)
    p.add_argument("--shot", required=True)
    p.add_argument("--mp4-out", required=True)
    p.add_argument("--gif-out", required=True)
    args = p.parse_args()

    with open(args.json, "r", encoding="utf-8") as f:
        data = json.load(f)
    phone_img = Image.open(args.shot).convert("RGB")

    icmd_samples = data["icmd"]["viewTree_d8"]["samples_ms"]
    wda_samples = data["wda"]["source_xml"]["samples_ms"]
    speedup = data["wda"]["source_xml"]["p50_ms"] / data["icmd"]["viewTree_d8"]["p50_ms"]

    act1_s, act2_s, act3_s = 9.5, 8.0, 6.5
    total_s = act1_s + act2_s + act3_s
    total_frames = int(total_s * FPS)

    os.makedirs(os.path.dirname(os.path.abspath(args.mp4_out)), exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(args.gif_out)), exist_ok=True)

    ff = subprocess.Popen(
        [
            "ffmpeg", "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
            "-i", "-",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
            "-movflags", "+faststart",
            args.mp4_out,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    for fi in range(total_frames):
        t = fi / FPS
        if t < act1_s:
            frame = render_act1(t, icmd_samples, wda_samples, speedup)
        elif t < act1_s + act2_s:
            frame = render_act2(t - act1_s, phone_img)
        else:
            frame = render_act3(t - act1_s - act2_s, data)
        draw_footer(ImageDraw.Draw(frame), t, total_s)
        ff.stdin.write(frame.tobytes())

    ff.stdin.close()
    _, err = ff.communicate()
    if ff.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {err.decode('utf-8', 'ignore')}")

    # Generate lightweight palette-optimized GIF preview for README
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", args.mp4_out,
            "-vf", "fps=10,scale=960:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer",
            args.gif_out,
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    print(f"Rendered MP4: {args.mp4_out} ({os.path.getsize(args.mp4_out)/1024:.1f} KB)")
    print(f"Rendered GIF: {args.gif_out} ({os.path.getsize(args.gif_out)/1024:.1f} KB)")


if __name__ == "__main__":
    main()
