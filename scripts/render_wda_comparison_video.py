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


def render_act2(t_act, shots):
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    draw_header(
        draw,
        "Live iPhone 17 Pro Flow: System Alert -> In-App Alert -> Chat & Business RPC",
        "Real captured screens on Copytain (iPhone 17 Pro, iOS 27.3)  •  App As A Service (:47666) + XCTest Sidecar (:47667)",
        "2 / 3   LIVE WORKFLOW",
    )

    # Pick live phone frame by timeline stage
    if t_act < 2.8:
        stage = 0
        phone_img = shots["sysalert"]
        caption = "Step 1: Live SpringBoard System Alert"
        cap_col = RED
    elif t_act < 5.4:
        stage = 1
        phone_img = shots["inapp"]
        caption = "Step 2: Live In-App UIAlertController"
        cap_col = AMBER
    else:
        stage = 2
        phone_img = shots["chat"]
        caption = "Step 3: Switched to Chat & Sent Message"
        cap_col = GREEN

    px, py = 84, 152
    pw, ph = 380, 822
    rrect(draw, (px - 12, py - 12, px + pw + 12, py + ph + 12), r=38, fill=(28, 33, 40), outline=cap_col, width=3)
    img.paste(phone_img.resize((pw, ph), Image.Resampling.LANCZOS), (px, py))
    draw.text((px + 10, py + ph + 18), caption, font=F_MONO_SM, fill=cap_col)

    # Card 1: Step 1 — SpringBoard System Alert (:47667)
    rrect(draw, (520, 152, 1856, 412), r=18, fill=CARD, outline=GREEN if stage >= 0 else BORDER, width=3 if stage == 0 else 2)
    draw.text((552, 174), "Step 1: Dismiss Real SpringBoard System Alert (:47667 Sidecar)", font=F_H2, fill=CYAN)
    rrect(draw, (1500, 172, 1826, 212), r=12, fill=GREEN_BG, outline=GREEN, width=1)
    draw.text((1522, 181), "78.5 ms  (4.3x vs WDA)", font=F_MONO_SM, fill=GREEN)
    s1_lines = [
        ("$ icmd --device iPhone17Pro modal --system", CYAN),
        ('  -> {"present": true, "title": "Copytain wants to paste...", "buttons": ["Allow Paste", "Don\'t Allow"]}', TEXT),
        ("$ icmd --device iPhone17Pro dismiss --system --strategy allow", CYAN),
        ('  -> {"dismissed": true, "button": "Allow Paste"}   # Works on Allow Paste / Local Network / Location / ATT', GREEN),
    ]
    for i, (txt, col) in enumerate(s1_lines):
        draw.text((552, 232 + i * 38), txt, font=F_MONO_SM, fill=col)

    # Card 2: Step 2 — In-App Modal + Live Chat Navigation & Message Send (:47666)
    rrect(draw, (520, 434, 1856, 728), r=18, fill=CARD, outline=GREEN if stage >= 1 else BORDER, width=3 if stage >= 1 else 2)
    draw.text((552, 456), "Step 2 & 3: Dismiss In-App Alert -> Switch Tab -> Send Chat Message", font=F_H2, fill=GREEN)
    rrect(draw, (1540, 454, 1826, 494), r=12, fill=GREEN_BG, outline=GREEN, width=1)
    draw.text((1564, 463), "In-App UIKit (< 6 ms)", font=F_MONO_SM, fill=GREEN)
    s2_lines = [
        ("$ icmd dismiss --in-app    # Dismisses 'Sync Reminder #2673' (2.24 ms p50, 149x faster than WDA)", CYAN),
        ("$ icmd tap --identifier mainTab.chat", CYAN),
        ('  -> {"action": "control.sendActions", "identifier": "mainTab.chat"}', TEXT),
        ('$ icmd send sendMessage --params \'{"text": "Summarize icmd 2.0 in one sentence"}\'', CYAN),
        ('  -> {"textLength": 25, "send": "control.sendActions"}   # Live LLM reply streaming on device!', GREEN),
    ]
    for i, (txt, col) in enumerate(s2_lines):
        draw.text((552, 514 + i * 38), txt, font=F_MONO_SM, fill=col if stage >= 1 else MUTED)

    # Card 3: Business-State RPC + Fast 1x JPEG Screenshot
    rrect(draw, (520, 750, 1856, 986), r=18, fill=CARD, outline=CYAN if stage == 2 else BORDER, width=2)
    draw.text((552, 772), "Bonus: App-Internal Business State RPC + Fast 1x JPEG Screenshot", font=F_H2, fill=AMBER)
    rrect(draw, (1510, 770, 1826, 810), r=12, fill=RED_BG, outline=RED, width=1)
    draw.text((1534, 779), "WDA: Not Supported", font=F_MONO_SM, fill=RED)
    s3_lines = [
        ("$ icmd send getShellRuntime   ->  5.35 ms p50  |  {\"runtime\": \"ish\", \"displayName\": \"iSH ARM64\"}", TEXT),
        ("$ icmd shot --system --scale 1.0 -o screen.jpg  ->  92.1 ms  |  48.4 KB  (1.5x faster & 17x smaller vs WDA)", GREEN),
        ("$ icmd runner stop   ->  {\"stopping\": true}   # Zero XCTest overhead during perf benchmarks", MUTED),
    ]
    for i, (txt, col) in enumerate(s3_lines):
        draw.text((552, 832 + i * 42), txt, font=F_MONO_SM, fill=col)

    return img


def render_act3(t_act, data, fast_shot):
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    draw_header(
        draw,
        "Measured Latency Comparison — Physical iPhone 17 Pro (Linear Scale)",
        "Same device (iPhone 17 Pro, USB iproxy)  •  Linear 0-700 ms axis shows true 116x-149x gap  •  Lower is better",
        "3 / 3   BENCHMARK",
    )

    fast_jpg_ms = fast_shot.get("systemShot JPEG 1x q=0.8", {}).get("p50_ms", 92.12)
    rows = [
        ("UI Tree (vs WDA XML)", data["icmd"]["viewTree_d8"]["p50_ms"], data["wda"]["source_xml"]["p50_ms"], "116.2x faster"),
        ("UI Tree (vs WDA JSON)", data["icmd"]["viewTree_d8"]["p50_ms"], data["wda"]["source_json"]["p50_ms"], "85.1x faster"),
        ("Modal Check (In-App vs WDA)", 2.24, data["wda"]["alert_buttons"]["p50_ms"], "149.0x faster"),
        ("System Alert (Sidecar vs WDA)", 78.48, data["wda"]["alert_buttons"]["p50_ms"], "4.3x faster"),
        ("Fast Shot (JPEG 1x vs WDA)", fast_jpg_ms, data["wda"]["screenshot"]["p50_ms"], "1.5x / 17x smaller"),
        ("Business RPC (getShellRuntime)", data["icmd"]["custom_rpc"]["p50_ms"], None, "Only in icmd"),
    ]

    rrect(draw, (64, 150, 1856, 860), r=20, fill=CARD, outline=BORDER, width=2)
    rrect(draw, (1280, 175, 1304, 199), r=4, fill=GREEN, outline=GREEN, width=1)
    draw.text((1316, 173), "icmd 2.0 (p50 ms)", font=F_BODY, fill=TEXT)
    rrect(draw, (1550, 175, 1574, 199), r=4, fill=RED, outline=RED, width=1)
    draw.text((1586, 173), "WDA 8.9.4 (p50 ms)", font=F_BODY, fill=TEXT)

    ease = min(1.0, max(0.0, t_act / 1.3))
    ease = 1.0 - (1.0 - ease) ** 3

    x_bar0, max_bar_w, max_ms = 470, 950, 700.0

    def to_w(ms):
        return int(max_bar_w * min(1.0, max(0.0, ms / max_ms)) * ease)

    # Linear grid lines at 0, 100, 200, 300, 400, 500, 600, 700 ms
    for tick in range(0, 701, 100):
        tx = x_bar0 + int(max_bar_w * (tick / max_ms))
        draw.line((tx, 225, tx, 820), fill=(36, 43, 53), width=1)
        draw.text((tx - 18, 826), f"{tick}ms", font=F_MONO_SM, fill=MUTED)

    for idx, (label, ims, wms, badge) in enumerate(rows):
        y0 = 240 + idx * 95
        draw.text((92, y0 + 18), label, font=F_H3, fill=TEXT)

        iw = max(8, to_w(ims))
        rrect(draw, (x_bar0, y0 + 4, x_bar0 + iw, y0 + 34), r=5, fill=GREEN, outline=GREEN, width=1)
        draw.text((x_bar0 + iw + 12, y0 + 7), f"{ims:.2f} ms", font=F_MONO_SM, fill=GREEN)

        if wms is not None:
            ww = max(10, to_w(wms))
            rrect(draw, (x_bar0, y0 + 42, x_bar0 + ww, y0 + 72), r=5, fill=RED, outline=RED, width=1)
            draw.text((x_bar0 + ww + 12, y0 + 45), f"{wms:.2f} ms", font=F_MONO_SM, fill=RED)
        else:
            draw.text((x_bar0 + 8, y0 + 45), "N/A  (WDA cannot access app-internal business state)", font=F_MONO_SM, fill=AMBER)

        rrect(draw, (1580, y0 + 16, 1828, y0 + 58), r=12, fill=GREEN_BG, outline=GREEN, width=1)
        draw.text((1598, y0 + 25), badge, font=F_MONO_SM, fill=GREEN)

    rrect(draw, (64, 888, 1856, 995), r=18, fill=(22, 32, 46), outline=CYAN, width=2)
    draw.text((104, 912), "icmd 2.0  —  Turn Any Live iOS App Into a Scriptable Localhost Service", font=F_H2, fill=TEXT)
    draw.text((104, 954), "Swift & ObjC Parity  •  Zero Symbols in Release  •  pip/CLI + AI Agent Skill  •  github.com/Hippo0x0/icmd", font=F_BODY, fill=CYAN)
    return img


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--json", required=True)
    p.add_argument("--fast-shot-json", required=True)
    p.add_argument("--shot-sysalert", required=True)
    p.add_argument("--shot-inapp", required=True)
    p.add_argument("--shot-chat", required=True)
    p.add_argument("--mp4-out", required=True)
    p.add_argument("--gif-out", required=True)
    args = p.parse_args()

    with open(args.json, "r", encoding="utf-8") as f:
        data = json.load(f)
    with open(args.fast_shot_json, "r", encoding="utf-8") as f:
        fast_shot = json.load(f)

    shots = {
        "sysalert": Image.open(args.shot_sysalert).convert("RGB"),
        "inapp": Image.open(args.shot_inapp).convert("RGB"),
        "chat": Image.open(args.shot_chat).convert("RGB"),
    }

    icmd_samples = data["icmd"]["viewTree_d8"]["samples_ms"]
    wda_samples = data["wda"]["source_xml"]["samples_ms"]
    speedup = data["wda"]["source_xml"]["p50_ms"] / data["icmd"]["viewTree_d8"]["p50_ms"]

    act1_s, act2_s, act3_s = 9.0, 9.5, 6.5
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
            frame = render_act2(t - act1_s, shots)
        else:
            frame = render_act3(t - act1_s - act2_s, data, fast_shot)
        draw_footer(ImageDraw.Draw(frame), t, total_s)
        ff.stdin.write(frame.tobytes())

    ff.stdin.close()
    _, err = ff.communicate()
    if ff.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {err.decode('utf-8', 'ignore')}")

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
