# ogimage — صور المشاركة للعناوين العربية (Python + Pillow)

حين يُشارك رابط مقالك في تويتر أو واتساب أو لينكدإن تظهر صورة المشاركة (Open Graph). هذه الأداة تولّدها من العنوان مباشرة، بحروف عربية متصلة وصحيحة الترتيب، حتى مع كلمات إنجليزية وأرقام داخل العنوان.

![مثال](docs/example.webp)

الشرح الكامل والتجارب: https://qeeid.com/python-arabic-og-image-generator-source-code/

## لماذا أداة خاصة بالعربية؟

![ثلاث طرق لرسم نفس العنوان](docs/engines.webp)

1. **Pillow بلا raqm:** حروف منفصلة ومعكوسة.
2. **arabic_reshaper + python-bidi:** الحل المنتشر. يحوّل الحروف إلى «أشكال العرض» (Presentation Forms)، وكثير من الخطوط الحديثة لا تحويها كاملة. خط Tajawal فيه 89 من 141، فظهرت مربعات فارغة في 140 من 150 عنواناً جرّبناها. واللف على أسطر بعد إعادة الترتيب يقلب ترتيب الأسطر.
3. **raqm (هذه الأداة):** تشكيل حقيقي عبر HarfBuzz وFriBiDi، واتجاه الفقرة مفروض RTL حتى لو بدأ العنوان بكلمة مثل Nginx.

## المزايا

- لفّ العنوان حسب عرضه المرسوم فعلاً، وموازنة الأسطر كي لا تبقى كلمة يتيمة في السطر الأخير.
- تصغير الخط تلقائياً حتى يتسع العنوان في ثلاثة أسطر، والقص بعلامة «…» إن لم يتسع.
- تصنيف فوق العنوان، واسم الموقع وشعاره والنطاق في التذييل.
- ثلاثة قوالب ألوان: `dark` و`light` و`green`.
- صورة واحدة أو دفعة من CSV أو JSON. الإخراج WebP أو JPEG أو PNG بمقاس 1200×630.
- ترفض العمل إن لم تتوفر raqm بدل إخراج صور مشوهة.

## التثبيت

```bash
git clone https://github.com/copissblog-alt/og-image-ar.git && cd og-image-ar
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
sudo apt install libfribidi0     # غالباً مثبتة. Pillow من pip تحمل raqm وتحتاج FriBiDi من النظام
python3 -c "from PIL import features; print(features.check('raqm'))"   # يجب أن تطبع True
```

## الاستعمال

```bash
# صورة واحدة
python3 ogimage.py "Nginx أم Apache: أيهما تختار لسيرفرك؟" \
  --site "قيد" --domain qeeid.com --category "لينكس" --logo logo.png -o og.webp

# دفعة: الأعمدة title و category و out (out اختياري)
python3 ogimage.py --batch titles.example.csv --outdir og --format webp --site "قيد" --domain qeeid.com
```

مخرج حقيقي لملف المثال:

```
og/شرح-أمر-tar-في-لينكس-ضغط-وفك-الملفات-وأرشفة-المجلدات-بأمثلة-مجربة.webp  خط 76px، 3 أسطر، 23 KB
og/nginx-vs-apache.webp  خط 76px، 3 أسطر، 22 KB
og/حل-خطأ-could-not-get-lock-في-أوبونتو-بالطريقة-الآمنة.webp  خط 76px، سطران، 19 KB

3 صور في 0.23 ثانية (75 ms للصورة)، المجموع 65 KB، وقُص من العناوين 0.
```

ودفعة من 150 عنواناً حقيقياً من قيد بكل صيغة:

| الصيغة | متوسط الحجم | الزمن للصورة |
|---|---|---|
| WebP (جودة 85) | 19 KB | 62 ms |
| JPEG (جودة 88) | 44 KB | 15 ms |
| PNG | 49 KB | 61 ms |

## في ووردبريس

ولّد الصورة باسم المقال، ارفعها صورةً بارزة، أو اضبطها في حقل صورة المشاركة في Yoast أو Rank Math. والأبسط: شغّل الدفعة على ملف CSV من عناوين مقالاتك (`wp post list --field=post_title`).

## الاختبارات

```bash
pip install -r requirements-dev.txt
python3 -m unittest -v      # 14 اختباراً
```

تتحقق الاختبارات من أن الأسطر لا تتجاوز العرض، وأن الموازنة تزيل الكلمة اليتيمة، وأن أول كلمة في فقرة RTL تقع في أقصى اليمين (بمطابقة صورة الكلمة)، وأن الأداة ترفض العمل بلا raqm.

## الترخيص

الكود: MIT. خط Tajawal في مجلد `fonts`: رخصة SIL Open Font License (الملف `fonts/OFL.txt`).
