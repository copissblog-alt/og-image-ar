#!/usr/bin/env python3
"""ogimage — مولد صور المشاركة (Open Graph) للعناوين العربية.

يرسم العنوان بتشكيل عربي صحيح عبر Pillow + libraqm، ويلفّه على أسطر
حسب العرض الفعلي، ويصغّر الخط حتى يتسع. صورة واحدة أو دفعة من CSV/JSON.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, features

HERE = Path(__file__).resolve().parent
FONT_DIR = HERE / "fonts"
W, H = 1200, 630


@dataclass(frozen=True)
class Theme:
    bg: str
    bg2: str
    title: str
    muted: str
    accent: str
    pill_text: str


THEMES = {
    "dark": Theme("#0b1220", "#14213d", "#ffffff", "#9fb0cc", "#f5b454", "#1a1300"),
    "light": Theme("#f7f8fb", "#e6ebf5", "#111827", "#4b5563", "#2563eb", "#ffffff"),
    "green": Theme("#06281f", "#0d3b2e", "#f0fdf4", "#a7c4b5", "#34d399", "#052e1f"),
}


class RaqmMissing(RuntimeError):
    pass


def require_raqm() -> None:
    """بدون raqm يرسم Pillow الحروف العربية منفصلة ومعكوسة، فنرفض العمل بدل إخراج صور خاطئة."""
    if not features.check("raqm"):
        raise RaqmMissing(
            "مكتبة raqm غير متاحة في Pillow، والنص العربي سيظهر مقطّعاً ومعكوساً.\n"
            "حزمة Pillow من pip تحمل raqm وتحتاج FriBiDi من النظام: sudo apt install libfribidi0\n"
            "تحقق: python3 -c \"from PIL import features; print(features.check('raqm'))\""
        )


def font(size: int, weight: str = "Bold", font_dir: Path = FONT_DIR) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(font_dir / f"Tajawal-{weight}.ttf"), size, layout_engine=ImageFont.Layout.RAQM)


def text_width(f: ImageFont.FreeTypeFont, s: str) -> float:
    return f.getlength(s, direction="rtl", language="ar")


def wrap(s: str, f: ImageFont.FreeTypeFont, max_w: float) -> list[str]:
    """لفّ النص على أسطر بالكلمات حسب عرضه المرسوم فعلاً.

    اللف يحدث على النص المنطقي (بترتيب الكتابة) قبل أي إعادة ترتيب،
    لذلك يبقى السطر الأول هو أول العنوان.
    """
    lines: list[str] = []
    cur = ""
    for word in s.split():
        cand = f"{cur} {word}" if cur else word
        if text_width(f, cand) <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def ellipsize(line: str, f: ImageFont.FreeTypeFont, max_w: float) -> str:
    words = line.split()
    while words and text_width(f, " ".join(words) + "…") > max_w:
        words.pop()
    return (" ".join(words) or line[:10]) + "…"


def balance(s: str, f: ImageFont.FreeTypeFont, max_w: float) -> list[str]:
    """نفس عدد الأسطر بأضيق عرض ممكن، كي لا تبقى كلمة وحيدة في السطر الأخير."""
    lines = wrap(s, f, max_w)
    if len(lines) < 2:
        return lines
    lo, hi = max_w / len(lines), max_w
    while hi - lo > 2:
        mid = (lo + hi) / 2
        if len(wrap(s, f, mid)) <= len(lines):
            hi = mid
        else:
            lo = mid
    return wrap(s, f, hi)


@dataclass
class Fit:
    size: int
    lines: list[str]
    truncated: bool


def fit_title(title: str, max_w: float, max_lines: int = 3, start: int = 76, minimum: int = 44, step: int = 4,
              font_dir: Path = FONT_DIR, balanced: bool = True) -> Fit:
    """أكبر خط يتسع فيه العنوان في max_lines أسطر. إن لم يتسع حتى بأصغر خط يُقص بعلامة …"""
    title = " ".join(title.split())
    size = start
    while True:
        f = font(size, font_dir=font_dir)
        lines = wrap(title, f, max_w)
        if len(lines) <= max_lines and all(text_width(f, l) <= max_w for l in lines):
            return Fit(size, balance(title, f, max_w) if balanced else lines, False)
        if size - step < minimum:
            lines = lines[:max_lines]
            lines[-1] = ellipsize(lines[-1], f, max_w)
            return Fit(size, lines, True)
        size -= step


def gradient(w: int, h: int, c1: str, c2: str) -> Image.Image:
    """تدرج قطري من c1 (أعلى اليمين) إلى c2 (أسفل اليسار)."""
    a, b = Image.new("RGB", (w, h), c1), Image.new("RGB", (w, h), c2)
    x = Image.linear_gradient("L").rotate(90).resize((w, h))  # يزداد نحو اليسار
    y = Image.linear_gradient("L").resize((w, h))  # يزداد نحو الأسفل
    mask = Image.blend(x, y, 0.5)
    return Image.composite(b, a, mask)


def render(title: str, site: str = "", category: str = "", domain: str = "", theme: str = "dark",
           logo: str | os.PathLike | None = None, font_dir: Path = FONT_DIR) -> tuple[Image.Image, Fit]:
    require_raqm()
    t = THEMES[theme]
    img = gradient(W, H, t.bg, t.bg2)
    d = ImageDraw.Draw(img)
    margin = 80
    right = W - margin
    max_w = W - 2 * margin

    # شريط اللون على الحافة اليمنى
    d.rectangle([W - 14, 0, W, H], fill=t.accent)

    y = 78
    if category:
        pf = font(26, font_dir=font_dir)
        pw = text_width(pf, category)
        d.rounded_rectangle([right - pw - 36, y, right, y + 50], radius=25, fill=t.accent)
        d.text((right - 18, y + 25), category, font=pf, fill=t.pill_text, anchor="rm", direction="rtl", language="ar")
        y += 86

    fit = fit_title(title, max_w, font_dir=font_dir)
    f = font(fit.size, font_dir=font_dir)
    line_h = int(fit.size * 1.42)
    for line in fit.lines:
        # anchor="ra": المحاذاة من اليمين، و direction="rtl" تفرض اتجاه الفقرة
        # حتى لو بدأ العنوان بكلمة إنجليزية مثل Nginx
        d.text((right, y), line, font=f, fill=t.title, anchor="ra", direction="rtl", language="ar")
        y += line_h

    # التذييل: الشعار واسم الموقع يميناً، والنطاق يساراً
    fy = H - 70
    fx = right
    if logo:
        lg = Image.open(logo).convert("RGBA")
        lg.thumbnail((56, 56))
        img.paste(lg, (fx - lg.width, fy - lg.height // 2), lg)
        fx -= lg.width + 16
    if site:
        d.text((fx, fy), site, font=font(32, font_dir=font_dir), fill=t.title, anchor="rm", direction="rtl", language="ar")
    if domain:
        d.text((margin, fy), domain, font=font(26, "Regular", font_dir), fill=t.muted, anchor="lm")
    return img, fit


def save(img: Image.Image, path: str | os.PathLike) -> int:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    ext = p.suffix.lower()
    if ext == ".webp":
        img.save(p, "WEBP", quality=85, method=6)
    elif ext in (".jpg", ".jpeg"):
        img.save(p, "JPEG", quality=88, optimize=True, progressive=True)
    elif ext == ".png":
        img.save(p, "PNG", optimize=True)
    else:
        raise ValueError(f"امتداد غير مدعوم: {ext} (استعمل .webp أو .jpg أو .png)")
    return p.stat().st_size


def ar_count(n: int, one: str, two: str, few: str, many: str) -> str:
    """العدد مع المعدود: 1 سطر واحد، 2 سطران، 3-10 أسطر، 11+ سطراً."""
    r = n % 100
    if n == 1:
        return f"{one} واحد" if not one.endswith("ة") else f"{one} واحدة"
    if n == 2:
        return two
    if 3 <= r <= 10:
        return f"{n} {few}"
    if r >= 11:
        return f"{n} {many}"
    return f"{n} {one}"


def slugify(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFC", s) if unicodedata.category(c) != "Mn")  # التشكيل
    keep = "".join(c if c.isalnum() else "-" for c in s.lower())
    return "-".join(x for x in keep.split("-") if x)[:80] or "image"


def read_batch(path: str) -> list[dict]:
    if path.endswith(".json"):
        with open(path, encoding="utf-8") as fh:
            rows = json.load(fh)
    else:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
    out = []
    for i, r in enumerate(rows, 1):
        title = (r.get("title") or "").strip()
        if not title:
            raise ValueError(f"السطر {i}: العنوان فارغ")
        out.append({"title": title, "category": (r.get("category") or "").strip(), "out": (r.get("out") or "").strip()})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="ogimage", description="مولد صور المشاركة للعناوين العربية")
    ap.add_argument("title", nargs="?", help="العنوان (أو استعمل --batch)")
    ap.add_argument("-o", "--out", default="og.webp", help="ملف الإخراج: ‎.webp أو ‎.jpg أو ‎.png")
    ap.add_argument("--batch", help="ملف CSV أو JSON فيه title و category و out")
    ap.add_argument("--outdir", default="og", help="مجلد الإخراج للدفعة")
    ap.add_argument("--format", default="webp", choices=["webp", "jpg", "png"], help="صيغة الدفعة")
    ap.add_argument("--site", default="", help="اسم الموقع في التذييل")
    ap.add_argument("--domain", default="", help="النطاق في التذييل")
    ap.add_argument("--category", default="", help="التصنيف فوق العنوان")
    ap.add_argument("--theme", default="dark", choices=sorted(THEMES))
    ap.add_argument("--logo", help="شعار PNG شفاف")
    a = ap.parse_args(argv)

    try:
        require_raqm()
    except RaqmMissing as e:
        print(e, file=sys.stderr)
        return 2

    if a.batch:
        jobs = read_batch(a.batch)
        if not jobs:
            print(f"لا عناوين في {a.batch}", file=sys.stderr)
            return 1
    elif a.title:
        jobs = [{"title": a.title, "category": a.category, "out": a.out}]
    else:
        ap.error("أعطِ عنواناً أو --batch")

    t0 = time.perf_counter()
    total, cut = 0, 0
    for j in jobs:
        out = j["out"] or os.path.join(a.outdir, f"{slugify(j['title'])}.{a.format}")
        img, fit = render(j["title"], a.site, j["category"] or a.category, a.domain, a.theme, a.logo)
        size = save(img, out)
        total += size
        cut += fit.truncated
        note = "  (قُص)" if fit.truncated else ""
        print(f"{out}  خط {fit.size}px، {ar_count(len(fit.lines), 'سطر', 'سطران', 'أسطر', 'سطراً')}، {size // 1024} KB{note}")
    dt = time.perf_counter() - t0
    if len(jobs) > 1:
        print(f"\n{ar_count(len(jobs), 'صورة', 'صورتان', 'صور', 'صورة')} في {dt:.2f} ثانية ({dt / len(jobs) * 1000:.0f} ms للصورة)، "
              f"المجموع {total // 1024} KB، وقُص من العناوين {cut}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
