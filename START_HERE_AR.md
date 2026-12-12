# دليل البدء مع Claude Code

هذه الحزمة مخصصة لمستودع Backend مستقل لمساعد ترتيب غرفة المعيشة في أوضة. تحتوي على تعليمات التنفيذ ومواصفات الفرونت. سيكتب Claude Code الكود داخل هذا المستودع.

## 1. تجهيز المستودع

1. أنشئ مستودع GitHub خاصاً باسم مقترح oda-room-backend. إذا كان عندك مستودع جاهز استخدمه.
2. للمستودع الفارغ فك الملفات في مجلد مستقل خارج مشروع React. للمستودع الذي يحتوي على ملفات اعمل clone أولاً وادمج الملفات بدون الكتابة فوق عمل الفريق.
3. اتبع الحالة A أو B في [دليل GitHub](docs/09-GITHUB.md). غيّر OWNER إلى اسم حسابك أو المنظمة. لا تنفذ الحالتين معاً.
4. تأكد أن CLAUDE.md ومجلد docs موجودان مباشرة بجانب مجلد .git. نفّذ الأوامر التالية من جذر المستودع.

```powershell
git remote -v
git status --short --branch
git branch --show-current
claude
```

إذا طلب البرنامج إذن تنفيذ أوامر Git، راجع اسم المستودع والفرع قبل السماح. لا تعطّل حماية الأوامر. لا ترسل كلمات المرور أو مفاتيح AI في المحادثة. الفرع الرئيسي يستقبل ملفات التوثيق الأولى فقط في حالة المستودع الفارغ. بعدها تُرفع كل دفعة على فرع العمل وتقدر تشوفها على GitHub باختيار هذا الفرع.

## 2. أول رسالة إلى Claude Code

انسخ النص التالي بعد ربط origin الصحيح. هذا النص يمنحه إذن رفع دفعات الكود إلى فرع العمل فقط.

```text
Read CLAUDE.md, docs/PROGRESS.md, docs/08-DELIVERY.md and docs/09-GITHUB.md.
This is the standalone Oda backend repository. Inspect the remote, branch and
working tree first. Use the existing origin I configured. Never change it.
Implement the complete backend through S17 following the numbered guides
and the exact frontend reference snapshots. Start at the first unfinished slice.
Use SQL Server, Django, DRF APIView classes and the three-layer architecture.
Give a short plan in Arabic and then implement, test and continue autonomously.
I authorize focused commits and incremental pushes to origin on
feature/room-assistant-api only. Push and verify each coherent slice immediately
before the next one when access works. Never batch the whole project into one
commit. Do not push main, merge, deploy, touch the frontend or publish secrets.
If a dependency is unavailable, record the blocker, keep commits separate
and continue independent work. Do not claim live SQL or AI tests without proof.
Report each slice with checks, commit SHA, remote verification and next task.
Finish with a clean setup guide, API schema, Postman collection, tests,
CI status, limitations and the remaining frontend integration steps.
```

## 3. عند فتح جلسة جديدة

```text
Read CLAUDE.md and docs/PROGRESS.md. Reconcile them with Git history,
origin and CI. Resume from the first incomplete slice under the same rules.
Continue through S17. I authorize incremental commits and verified pushes
only to origin/feature/room-assistant-api. Do not merge or deploy.
```

## 4. ما تحتاج تجهيزه

- Python 3.12 وGit وClaude Code وSQL Server مع ODBC Driver 18. راجع [دليل البيئة](docs/03-STACK-SQLSERVER.md).
- قاعدة تطوير فارغة وصلاحيات لاختبارات منفصلة. بعد إنشاء .env.example ضع القيم في .env محلياً.
- بيانات منتجات أوضة إن توفرت. يمكن بدء التطوير ببيانات تجريبية مميزة بوضوح.
- لا تحتاج مفتاح AI للبدء. تفعيل التحليل البصري الفعلي يحتاج إعدادات مزود وموافقة مناسبة على إرسال الصور.
- أعطِ مطور الفرونت [تعليمات الربط](docs/05-HTTP.md). أسهل حل محلي هو Vite proxy مع بقاء الطلبات على نفس الأصل حتى تعمل هوية الزائر.

## 5. خريطة الملفات

| الملف | متى تحتاجه |
|---|---|
| [CLAUDE.md](CLAUDE.md) | قواعد التنفيذ في كل جلسة |
| [01](docs/01-PRODUCT.md) | فهم المستخدم ونطاق النسخة الأولى |
| [02](docs/02-ARCHITECTURE.md) | فصل الطبقات وقواعد DRF |
| [03](docs/03-STACK-SQLSERVER.md) | تشغيل SQL Server وإعداد البيئة |
| [04](docs/04-DATA.md) | الجداول والعلاقات ومنع تكرار النتائج |
| [05](docs/05-HTTP.md) | ربط الفرونت والعقود والأخطاء |
| [06](docs/06-AI-LAYOUT.md) | الصور والخوارزمية وترشيح المنتجات |
| [07](docs/07-QUALITY.md) | الاختبارات والتشغيل وCI |
| [08](docs/08-DELIVERY.md) | مراحل التنفيذ وشروط إنجازها |
| [09](docs/09-GITHUB.md) | ربط GitHub والرفع المتدرج |
| [PROGRESS](docs/PROGRESS.md) | استئناف العمل وتوثيق الأدلة |
| [API contract](docs/reference/API_CONTRACT.md) | الأمثلة الأصلية من الفرونت |
| [Types](docs/reference/TYPES.md) | شكل الحقول وأنواعها |
| [Client](docs/reference/CLIENT.md) | الطلبات الفعلية التي يستعملها React |

## 6. كيف تتحقق من سير المشروع

بعد أول دفعة برمجية راجع سجل الفرع على GitHub. عند S09 جرّب رفع الصور وإنشاء التحليل والتأكيد في جلسة واحدة. عند S12 راجع التوزيع والميزانية. عند S17 اطلب تشغيل المشروع من نسخة نظيفة وقارن نتيجة اختبار SQL Server بنتيجة الاختبارات المعزولة. ظهور النتيجة التجريبية وحده لا يثبت اتصال نموذج الصور.
