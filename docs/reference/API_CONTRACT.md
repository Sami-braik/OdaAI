# عقد الواجهات بين الواجهة الأمامية والخادم

هذا الملف هو الاتفاق بين الواجهة الأمامية والخادم لميزة مساعد ترتيب غرفة المعيشة.
الأنواع الدقيقة لكل حقل موجودة في `src/api/types.ts`، وأي تعديل على أحدهما لازم ينعكس على الثاني.

**قواعد عامة**

- كل الأبعاد بالسنتيمتر، وكل الأسعار بالشيكل.
- المخطط ينظر للغرفة من الأعلى: الطول `lengthCm` أفقي من اليسار لليمين، والعرض `widthCm` عمودي من الأعلى للأسفل، ونقطة الأصل الزاوية العليا اليسرى.
- مسافة الباب أو النافذة `offsetCm` تُقاس من الزاوية اليسرى للجدارين العلوي والسفلي، ومن الزاوية العليا للجدارين الأيمن والأيسر.
- عند الخطأ يرجع الخادم رمز حالة غير ناجح وجسمًا فيه `message` بالعربية، والواجهة تعرضه للمستخدم كما هو.
- الواجهة تقرأ عنوان الخادم من `VITE_API_BASE_URL`، مثلًا `http://localhost:8000/api/v1`.

---

## 1. رفع الصور

`POST /uploads/photos`

طلب متعدد الأجزاء، والصور كلها في حقل اسمه `photos` (من 1 إلى 8 صور).

الرد:

```json
{ "photoIds": ["ph_81a", "ph_81b"] }
```

---

## 2. إنشاء التحليل

`POST /room-analyses`

الطلب (`RoomRequest`):

```json
{
  "photoIds": ["ph_81a", "ph_81b"],
  "room": {
    "shape": "rectangle",
    "lengthCm": 450,
    "widthCm": 380,
    "heightCm": null,
    "openings": [
      { "id": "o1", "kind": "door", "wall": "bottom", "offsetCm": 40, "widthCm": 90 },
      { "id": "o2", "kind": "window", "wall": "left", "offsetCm": 110, "widthCm": 140 }
    ],
    "fixedElements": [{ "id": "x1", "label": "عمود في الزاوية", "wall": "top" }]
  },
  "furniture": [
    { "id": "f1", "type": "sofa", "label": "كنبة", "widthCm": 230, "depthCm": 95, "dimsUnknown": false, "decision": "move" },
    { "id": "f2", "type": "armchair", "label": "كرسي منفرد", "widthCm": null, "depthCm": null, "dimsUnknown": true, "decision": "move" }
  ],
  "goal": "family_guests",
  "usage": { "hasKids": true, "receivesGuests": true, "keepWalkway": true, "notes": "غرفتي ضيقة" },
  "preferences": {
    "budgetMaxIls": 2000,
    "noBudget": false,
    "odaOnly": true,
    "styles": ["modern"],
    "colors": ["بيج"],
    "avoid": ""
  }
}
```

القيم المسموحة:

| الحقل | القيم |
|---|---|
| `wall` | `top` · `bottom` · `left` · `right` |
| `kind` | `door` · `window` |
| `type` | `sofa` · `armchair` · `coffee_table` · `side_table` · `tv_unit` · `cabinet` · `bookshelf` · `dining_table` · `rug` · `other` |
| `decision` | `keep` · `move` · `replace` |
| `goal` | `more_space` · `more_seating` · `family_guests` · `tv_focus` · `reading_storage` |
| `styles` | `modern` · `simple` · `classic` · `warm` |

**مهم:** إذا كانت `dimsUnknown` صحيحة، فالعرض والعمق يكونان `null`، والخادم لا يعامل القطعة كأن قياسها دقيق.

الرد (`Understanding`): ما فهمه المساعد، والأسئلة الناقصة.

```json
{
  "analysisId": "an_42",
  "summary": "غرفة مستطيلة 450×380 سم فيها 5 قطع...",
  "detectedItems": [
    { "id": "d1", "label": "نافذة على الجدار الأيسر", "note": "ظاهرة في الصور وتطابق ما أدخلته", "confidence": "high" },
    { "id": "d2", "label": "مقبس كهرباء خلف مكان التلفاز", "note": "يبدو ظاهرًا في إحدى الصور", "confidence": "low" }
  ],
  "questions": [
    { "id": "q-width-f2", "text": "كم عرض «كرسي منفرد» تقريبًا؟", "kind": "number", "unit": "سم" },
    { "id": "q-window", "text": "هل في الغرفة نافذة؟", "kind": "choice", "options": ["لا", "نعم"] }
  ]
}
```

- العناصر بثقة `high` تظهر مؤكدة مسبقًا، والعناصر بثقة `low` لازم المستخدم يؤكدها أو يرفضها قبل المتابعة.
- نوع السؤال واحد من: `number` أو `choice` (ومعه `options`) أو `text`.

---

## 3. التأكيد واستلام النتيجة

`POST /room-analyses/{analysisId}/confirm`

الطلب (`ConfirmRequest`):

```json
{
  "confirmations": [
    { "itemId": "d1", "status": "confirmed" },
    { "itemId": "d2", "status": "rejected" }
  ],
  "answers": [{ "questionId": "q-width-f2", "value": "85" }]
}
```

الأسئلة التي تركها المستخدم فارغة لا تُرسل، والخادم يكمل بقياس تقريبي ويضيف تنبيهًا بذلك.

الرد (`RoomResult`):

```json
{
  "analysisId": "an_42",
  "problemSummary": "الكنبة والقطع الكبيرة موزعة على أكثر من جدار...",
  "recommendations": [{ "id": "r1", "title": "اجعل الكنبة مقابل التلفاز", "detail": "..." }],
  "currentPlan": { "lengthCm": 450, "widthCm": 380, "openings": [], "items": [] },
  "proposedPlan": {
    "lengthCm": 450,
    "widthCm": 380,
    "openings": [],
    "items": [
      { "id": "f1", "label": "كنبة", "kind": "moved", "xCm": 110, "yCm": 10, "widthCm": 230, "depthCm": 95, "approximate": false },
      { "id": "new-p-duo", "label": "طاولتان متداخلتان", "kind": "new", "xCm": 185, "yCm": 150, "widthCm": 80, "depthCm": 50, "approximate": false, "productId": "p-duo" }
    ]
  },
  "comparison": [{ "label": "عدد المقاعد", "current": "4", "proposed": "6" }],
  "suggestions": [
    {
      "product": {
        "id": "p-duo",
        "name": "طاولتان متداخلتان",
        "category": "طاولات",
        "imageUrl": "https://.../p-duo.jpg",
        "widthCm": 80, "depthCm": 50, "heightCm": 45,
        "priceIls": 420, "oldPriceIls": 520,
        "colors": ["خشبي"],
        "availability": "in_stock"
      },
      "reason": "تتداخلان وقت عدم الاستخدام فتوفران مساحة الحركة",
      "fits": true,
      "fitNote": "عرضها 80 سم، ويبقى 370 سم من طول الجدار"
    }
  ],
  "warnings": [{ "id": "w1", "level": "info", "text": "المخطط توضيحي وليس تصميمًا هندسيًا معتمدًا." }]
}
```

- `kind` لكل قطعة في المخطط: `kept` · `moved` · `new` · `removed`.
- `approximate: true` معناها أن القياس تقديري، والواجهة ترسم القطعة بإطار متقطع.
- إذا كانت القطعة منتجًا مقترحًا، فقيمة `productId` لازم تطابق `product.id` في `suggestions`.
- `availability` واحدة من: `in_stock` · `made_to_order` · `out_of_stock`.
- إذا ما في صورة للمنتج، ابعت `imageUrl: null` والواجهة تعرض رسمًا بديلًا.

**القاعدة الأساسية من وثيقة الفكرة:** النموذج اللغوي يفهم ويشرح فقط. الأبعاد تأتي من المستخدم أو من الكتالوج، والأسعار من الكتالوج، وفحص الملاءمة يتم بالحساب وليس بالتخمين.
