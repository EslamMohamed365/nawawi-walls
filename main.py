#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "khatt==0.19.0",
#   "khatt-fonts==1.1.0",
#   "pillow>=10.1",
# ]
# ///
"""
Minimal black wallpaper per hadith. Text is read from nawawi.txt.

  uv run main.py
  uv run main.py --only 1 24 42
  uv run main.py --width 3840 --height 2160
  uv run main.py --font scheherazade
"""

from __future__ import annotations

import argparse
import os
import re
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import khatt
from PIL import Image, ImageDraw

# ---- palette ----
BG = (0, 0, 0)
C_TITLE = (255, 255, 255)
C_BODY = (236, 236, 236)
C_SOURCE = (135, 135, 135)
C_ORNAMENT = (165, 165, 165)
C_LINE = (70, 70, 70)

# ---- layout knobs (fractions of height / width) ----
TITLE_Y = 0.135  # title baseline
TITLE_SIZE = 0.052
DIVIDER_Y = 0.205
BODY_TOP = 0.255
BODY_BOTTOM = 0.925
MAX_FONT = 0.056  # biggest body font (short hadiths)
PREF_MIN_FONT = 0.042  # below this, widen the column instead of shrinking
HARD_MIN_FONT = 0.017
COLUMN_FRACS = (0.60, 0.68, 0.76, 0.84)  # narrow column first -> nicer shape
LINE_PITCH = 1.90  # line height / font size (room for tashkeel)
BASELINE = 0.65  # baseline position inside a line slot
SOURCE_SCALE = 0.70

FALLBACK_FONT = "amiri"  # for glyphs the chosen font lacks
DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
SOURCE_PREFIXES = ("رواه", "حديث", "رويناه")


@dataclass(frozen=True)
class Config:
    width: int
    height: int
    font: str
    title_font: str
    output: Path


@dataclass(frozen=True)
class Line:
    text: str
    size: int
    color: tuple[int, int, int]
    baseline: float  # offset from the top of the body block


@cache
def text_width(text: str, font: str, size: int) -> int:
    left, _, right, _ = khatt.text_bbox(
        text, font=font, size_px=size, fallback_fonts=FALLBACK_FONT
    )
    return right - left


def draw_line(image, x, y, text, font, size, color, anchor="ms"):
    khatt.draw_text(
        image,
        (x, y),
        text,
        font=font,
        size_px=size,
        fill=color,
        anchor=anchor,
        fallback_fonts=FALLBACK_FONT,
    )


def parse_hadiths(text: str) -> list[tuple[str, list[str]]]:
    """Split into (title, paragraphs). A title is a line starting with 'الحديث '."""
    entries: list[tuple[str, list[str]]] = []
    for line in map(str.strip, text.splitlines()):
        if line.startswith("الحديث "):
            entries.append((line, []))
        elif line and entries:
            entries[-1][1].append(line)
    return [(title, body) for title, body in entries if body]


def is_source_line(line: str) -> bool:
    return DIACRITICS.sub("", line).strip().startswith(SOURCE_PREFIXES)


def wrap(text: str, font: str, size: int, max_width: float) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if current and text_width(trial, font, size) > max_width:
            lines.append(current)
            current = word
        else:
            current = trial
    if current:
        lines.append(current)
    return lines


def wrap_balanced(text: str, font: str, size: int, max_width: float) -> list[str]:
    """Same line count as greedy wrap, but evenly filled (no orphan last line)."""
    best = wrap(text, font, size, max_width)
    if len(best) < 2:
        return best
    count, lo, hi = len(best), max_width * 0.5, max_width
    for _ in range(10):
        mid = (lo + hi) / 2
        trial = wrap(text, font, size, mid)
        if len(trial) <= count:
            best, hi = trial, mid
        else:
            lo = mid
    return best


def layout_body(body, size, font, max_width, balanced=False):
    """Return (lines, total_height)."""
    wrapper = wrap_balanced if balanced else wrap
    lines: list[Line] = []
    y = 0.0
    for i, para in enumerate(body):
        source = is_source_line(para)
        para_size = round(size * SOURCE_SCALE) if source else size
        color = C_SOURCE if source else C_BODY
        pitch = para_size * LINE_PITCH
        if i:
            y += pitch * (0.8 if source else 0.35)
        for text in wrapper(para, font, para_size, max_width):
            lines.append(Line(text, para_size, color, y + pitch * BASELINE))
            y += pitch
    return lines, y


def largest_fitting(body, font, max_width, lo, hi, available) -> int | None:
    """Binary search for the biggest size in [lo, hi] whose body fits."""
    best = None
    while lo <= hi:
        mid = (lo + hi) // 2
        if layout_body(body, mid, font, max_width)[1] <= available:
            best, lo = mid, mid + 1
        else:
            hi = mid - 1
    return best


def pick_layout(body, cfg: Config) -> tuple[int, int]:
    """Prefer big text in a narrow column; widen the column before shrinking."""
    h = cfg.height
    available = (BODY_BOTTOM - BODY_TOP) * h
    pref_min = int(h * PREF_MIN_FONT)

    for frac in COLUMN_FRACS:
        max_width = int(cfg.width * frac)
        size = largest_fitting(
            body, cfg.font, max_width, pref_min, int(h * MAX_FONT), available
        )
        if size:
            return size, max_width

    size = largest_fitting(
        body, cfg.font, max_width, int(h * HARD_MIN_FONT), pref_min - 1, available
    )
    if size:
        return size, max_width
    raise ValueError("النص أطول من المساحة المتاحة.")


def draw_header(image: Image.Image, title: str, cfg: Config) -> None:
    w, h = cfg.width, cfg.height
    cx = w / 2

    size = round(h * TITLE_SIZE)
    title_width = text_width(title, cfg.title_font, size)
    if title_width > w * 0.9:  # narrow / portrait screens
        size = int(size * w * 0.9 / title_width)
    draw_line(image, cx, h * TITLE_Y, title, cfg.title_font, size, C_TITLE)

    # tiny divider: two short hairlines around a small ornament
    y = h * DIVIDER_Y
    half, gap = w * 0.06, max(w * 0.014, h * 0.022)
    stroke = max(1, round(h / 1080))
    draw = ImageDraw.Draw(image)
    draw.line((cx - half, y, cx - gap, y), fill=C_LINE, width=stroke)
    draw.line((cx + gap, y, cx + half, y), fill=C_LINE, width=stroke)

    # "mt" = centred, anchored by ink top, so the ornament sits exactly on the line
    orn_size = round(h * 0.028)
    _, top, _, bottom = khatt.text_bbox(
        "۞", font=cfg.font, size_px=orn_size, fallback_fonts=FALLBACK_FONT
    )
    draw_line(
        image, cx, y - (bottom - top) / 2, "۞", cfg.font, orn_size, C_ORNAMENT, "mt"
    )


def render_one(number: int, title: str, body: list[str], cfg: Config) -> Path:
    image = Image.new("RGB", (cfg.width, cfg.height), BG)
    draw_header(image, title, cfg)

    size, max_width = pick_layout(body, cfg)
    lines, total = layout_body(body, size, cfg.font, max_width, balanced=True)
    top = BODY_TOP * cfg.height
    available = (BODY_BOTTOM - BODY_TOP) * cfg.height
    y0 = top + max(0.0, available - total) / 2
    for line in lines:
        draw_line(
            image,
            cfg.width / 2,
            y0 + line.baseline,
            line.text,
            cfg.font,
            line.size,
            line.color,
        )

    target = cfg.output / f"hadith-{number:02d}.png"
    image.save(target, "PNG", optimize=True)
    return target


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="خلفية مستقلة لكل حديث.")
    p.add_argument("--input", type=Path, default=Path(__file__).with_name("nawawi.txt"))
    p.add_argument("--output", type=Path, default=Path.home() / "Pictures/nawawi")
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--font", default="amiri-quran", help="اسم خط khatt أو مسار ملف")
    p.add_argument("--title-font", help="خط العنوان (افتراضياً نفس خط المتن)")
    p.add_argument("--only", type=int, nargs="+", help="أرقام أحاديث محددة")
    p.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    p.add_argument("--list-fonts", action="store_true", help="اعرض الخطوط المتاحة")
    return p.parse_args()


def check_font(font: str) -> str:
    try:
        khatt.missing_characters("ا", font)
    except (KeyError, OSError, ValueError) as error:
        raise SystemExit(f"خط غير صالح: {font} ({error})") from None
    return font


def main() -> None:
    args = parse_args()
    if args.list_fonts:
        print("\n".join(khatt.list_fonts()))
        return

    src = args.input.expanduser()
    if not src.is_file():
        raise SystemExit(f"ملف النص غير موجود: {src}")
    hadiths = parse_hadiths(src.read_text(encoding="utf-8-sig"))
    if not hadiths:
        raise SystemExit("لم أستطع العثور على عناوين الأحاديث في النص.")

    wanted = sorted(set(args.only or range(1, len(hadiths) + 1)))
    invalid = [n for n in wanted if not 1 <= n <= len(hadiths)]
    if invalid:
        raise SystemExit(f"أرقام خارج النطاق 1-{len(hadiths)}: {invalid}")

    cfg = Config(
        width=args.width,
        height=args.height,
        font=check_font(args.font),
        title_font=check_font(args.title_font or args.font),
        output=args.output.expanduser(),
    )
    cfg.output.mkdir(parents=True, exist_ok=True)

    failed = 0
    with ProcessPoolExecutor(max_workers=max(1, min(args.jobs, len(wanted)))) as pool:
        jobs = {pool.submit(render_one, n, *hadiths[n - 1], cfg): n for n in wanted}
        for done, job in enumerate(as_completed(jobs), start=1):
            number = jobs[job]
            try:
                print(f"[{done:02d}/{len(wanted):02d}] {job.result()}")
            except ValueError as error:
                failed += 1
                print(f"[{done:02d}/{len(wanted):02d}] الحديث {number}: {error}")

    if failed:
        raise SystemExit(f"\nفشل {failed} من {len(wanted)}.")
    print(f"\nتم. المجلد: {cfg.output}")


if __name__ == "__main__":
    main()
