import csv
import json
import os
import tempfile
import unittest
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

import ogimage as og

MAX_W = og.W - 160


def locate(line_img: np.ndarray, part: str, size: int) -> int:
    """موضع جزء من السطر أفقياً بمطابقة القالب."""
    f = og.font(size)
    w = int(f.getlength(part)) + 4
    t = Image.new("L", (w, size * 2), 0)
    ImageDraw.Draw(t).text((2, size // 2), part, font=f, fill=255)
    tpl = np.asarray(t, dtype=float)
    best = (float("inf"), 0)
    for x in range(0, line_img.shape[1] - w):
        d = ((line_img[:, x:x + w] - tpl) ** 2).sum()
        best = min(best, (d, x))
    return best[1]


class Wrap(unittest.TestCase):
    def test_lines_fit_and_keep_order(self):
        title = "شرح أمر tar في لينكس: ضغط وفك الملفات وأرشفة المجلدات بأمثلة مجرّبة"
        f = og.font(76)
        lines = og.wrap(title, f, MAX_W)
        self.assertEqual(" ".join(lines), title)
        for l in lines:
            self.assertLessEqual(og.text_width(f, l), MAX_W)

    def test_single_long_word_not_lost(self):
        f = og.font(76)
        self.assertEqual(og.wrap("a" * 80, f, 100), ["a" * 80])

    def test_balance_avoids_orphan(self):
        title = "Nginx أم Apache: أيهما تختار لسيرفرك؟ مقارنة بقياس حقيقي"
        f = og.font(76)
        greedy = og.wrap(title, f, MAX_W)
        bal = og.balance(title, f, MAX_W)
        self.assertEqual(len(greedy), len(bal))
        self.assertEqual(len(greedy[-1].split()), 1)  # كلمة يتيمة
        self.assertGreater(len(bal[-1].split()), 1)


class FitTitle(unittest.TestCase):
    def test_short_title_max_size(self):
        r = og.fit_title("ما هو الـ VPS؟", MAX_W)
        self.assertEqual((r.size, len(r.lines), r.truncated), (76, 1, False))

    def test_long_title_shrinks(self):
        t = "حل خطأ Could not get lock /var/lib/dpkg/lock-frontend في أوبونتو وديبيان بالطريقة الآمنة دون حذف ملفات القفل يدوياً أثناء تحديث النظام"
        r = og.fit_title(t, MAX_W)
        self.assertLess(r.size, 76)
        self.assertLessEqual(len(r.lines), 3)
        self.assertFalse(r.truncated)

    def test_huge_title_truncated(self):
        r = og.fit_title("كلمة " * 200, MAX_W)
        self.assertTrue(r.truncated)
        self.assertEqual(len(r.lines), 3)
        self.assertTrue(r.lines[-1].endswith("…"))
        f = og.font(r.size)
        self.assertLessEqual(og.text_width(f, r.lines[-1]), MAX_W)


class Render(unittest.TestCase):
    def test_size_and_formats(self):
        img, _ = og.render("اختبار", "قيد", "تصنيف", "qeeid.com")
        self.assertEqual(img.size, (1200, 630))
        with tempfile.TemporaryDirectory() as d:
            for ext, fmt in ((".webp", "WEBP"), (".jpg", "JPEG"), (".png", "PNG")):
                p = os.path.join(d, "x" + ext)
                self.assertGreater(og.save(img, p), 1000)
                with Image.open(p) as im:
                    self.assertEqual(im.format, fmt)
            with self.assertRaises(ValueError):
                og.save(img, os.path.join(d, "x.gif"))

    def test_rtl_order_with_latin_first(self):
        # في فقرة RTL يجب أن تكون أول كلمة (Nginx) في أقصى اليمين
        size = 60
        f = og.font(size)
        line = "Nginx أم Apache"
        im = Image.new("L", (900, size * 2), 0)
        ImageDraw.Draw(im).text((880, size // 2), line, font=f, fill=255, anchor="ra", direction="rtl", language="ar")
        a = np.asarray(im, dtype=float)
        self.assertGreater(locate(a, "Nginx", size), locate(a, "Apache", size))

    def test_arabic_is_shaped(self):
        # الحروف المتصلة أضيق من نفس الحروف منفصلة
        f = og.font(60)
        basic = og.ImageFont.truetype(str(og.FONT_DIR / "Tajawal-Bold.ttf"), 60, layout_engine=og.ImageFont.Layout.BASIC)
        word = "المستخدمين"
        self.assertLess(f.getlength(word, direction="rtl"), basic.getlength(word))

    def test_refuses_without_raqm(self):
        with mock.patch.object(og.features, "check", return_value=False):
            with self.assertRaises(og.RaqmMissing):
                og.render("عنوان")
            self.assertEqual(og.main(["عنوان", "-o", os.devnull + ".png"]), 2)


class Batch(unittest.TestCase):
    def test_csv_and_json(self):
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "t.csv")
            with open(c, "w", encoding="utf-8-sig", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["title", "category", "out"])
                w.writerow(["العنوان الأول", "ووردبريس", ""])
                w.writerow(["Second title", "", os.path.join(d, "custom.jpg")])
            j = os.path.join(d, "t.json")
            json.dump([{"title": "ثالث"}], open(j, "w", encoding="utf-8"), ensure_ascii=False)
            self.assertEqual(len(og.read_batch(c)), 2)
            self.assertEqual(og.read_batch(j)[0]["title"], "ثالث")
            self.assertEqual(og.main(["--batch", c, "--outdir", os.path.join(d, "og")]), 0)
            self.assertTrue(os.path.exists(os.path.join(d, "custom.jpg")))
            self.assertEqual(len(os.listdir(os.path.join(d, "og"))), 1)

    def test_empty_title_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "t.csv")
            open(c, "w", encoding="utf-8").write("title,category\n,x\n")
            with self.assertRaises(ValueError):
                og.read_batch(c)

    def test_slugify_arabic(self):
        self.assertEqual(og.slugify("شرح أمر tar: ضغط!"), "شرح-أمر-tar-ضغط")
        self.assertEqual(og.slugify("أمثلة مجرّبة"), "أمثلة-مجربة")

    def test_arabic_counts(self):
        c = lambda n: og.ar_count(n, "صورة", "صورتان", "صور", "صورة")
        self.assertEqual([c(1), c(2), c(3), c(150), c(11)], ["صورة واحدة", "صورتان", "3 صور", "150 صورة", "11 صورة"])


if __name__ == "__main__":
    unittest.main()
