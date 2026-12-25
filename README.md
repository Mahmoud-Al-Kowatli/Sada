# صدى (Sada) — منصة مصرفية رقمية مزوّدة بكشف التزييف الصوتي

نموذج أولي لمشروع فصلي: مصرف رقمي (حسابات، دفتر أستاذ بقيد مزدوج، تحويلات، محرك مخاطر، تذاكر دعم حساسة، مراجعة بشرية، تدقيق) مع خدمة ذكاء اصطناعي منفصلة لتقييم التسجيلات الصوتية.

```
sada/
├── backend/      Sada Platform API  — FastAPI + SQLAlchemy + PostgreSQL   (منفذ 8000)
├── ai-service/   Sada AI            — FastAPI + numpy/soundfile (+ PyTorch اختياري) (منفذ 8100)
├── frontend/     تطبيق الويب        — React + TypeScript + Vite, RTL/LTR, خط Cairo  (منفذ 5173)
└── docker-compose.yml
```

## مراجعة التطبيق

[تقرير المرحلة 3.0 إلى 3.4](Docs/PHASE_3.md) يشرح آلية منع تكرار التحويل، ومطابقة الدفتر، وإدارة الجلسات، وترقية قاعدة البيانات إلى الإصدار `0007`، ونتائج الاختبارات.

يوضح [تقرير مراجعة البرمجيات](Docs/SOFTWARE_REVIEW.md) حدود النسخة التجريبية والعقود البرمجية والاختبارات. تتضمن نسخة Docker عاملاً لمهام الصوت ومحاكياً للأحداث الموقّعة. تعمل نسخة Windows المحلية بالتقييم المتزامن.

## واجهة المستخدم في المرحلة 3.5

تدعم الواجهة العربية والإنجليزية، وتستخدم React وTypeScript وTanStack Query مع أنواع مولّدة من FastAPI. راجع [تقرير المرحلة 3.5](Docs/PHASE_3_5.md) و[بنية الواجهة](Docs/FRONTEND_ARCHITECTURE.md) و[دليل الاختبارات](Docs/FRONTEND_TESTING.md).

## المرحلة الثانية

نستخدم FastAPI مع فصل سياسات المخاطر عن قاعدة البيانات، وفصل أوامر التحويل عن استعلامات السجل. تفاصيل البنية والاختبارات في [دليل المرحلة الثانية](Docs/PHASE_2.md).

## التشغيل السريع (Docker)

إذا كانت المنافذ مشغولة بمشروع آخر، اضبط `$env:SADA_POSTGRES_PORT="55440"` و`$env:SADA_REDIS_PORT="56379"` في PowerShell قبل تشغيل Docker Compose.

```bash
docker compose up --build
```
ثم افتح http://localhost:5173 . قاعدة البيانات تُهيأ تلقائياً (Alembic) وتُزرع ببيانات تجريبية.

## التشغيل اليدوي (Windows / بدون Docker)

شغّل `start-dev.bat` لإعداد بيئات Python 3.12 باستخدام uv وتشغيل التطبيق مع SQLite. يتطلب ذلك Python وNode.js 22.12 أو أحدث من سلسلة 22 مع npm. يمكن تجهيز البيئات فقط عبر `.\start-dev.ps1 -PrepareOnly`. لا تحتاج إلى Redis للتشغيل المحلي. للتشغيل اليدوي استخدم الأوامر التالية مع uv.

```powershell
# 1) خدمة الذكاء الاصطناعي
cd ai-service
python -m venv .venv; .\.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --port 8100

# 2) الـ backend (نافذة ثانية)
cd backend
uv sync --locked
.\.venv\Scripts\Activate.ps1
New-Item -ItemType Directory -Force -Path var | Out-Null
$env:SADA_DATABASE_URL = "sqlite:///./var/dev.db"      # أو رابط PostgreSQL من .env.example
alembic upgrade head
python -m scripts.seed                                  # يطبع حسابات الدخول التجريبية
uvicorn app.main:app --port 8000 --reload --no-access-log

# 3) الواجهة (نافذة ثالثة)
cd frontend
npm ci
npm run dev
```

شغّل الترحيلات قبل تهيئة البيانات في SQLite وPostgreSQL.

## حسابات الدخول التجريبية

| الدور | البريد | كلمة المرور |
|---|---|---|
| عميل (أحمد المنصوري) | ahmad.mansouri@example.com | Customer#2026 |
| عميل (نورة العتيبي، مستفيد) | noura.otaibi@example.com | Customer#2026 |
| موظف مراجعة (مريم القحطاني) | maryam.review@sada.example | Reviewer#2026 |
| مدير نظام (عبدالله الشهري) | abdullah.admin@sada.example | Admin#2026 |

رمز OTP يُعرض في الواجهة في بيئة التطوير (`SADA_OTP_DEV_ECHO=true`).

## سيناريو العرض

1. دخول كعميل → الرئيسية (الرصيد المتاح 24,850، المجمّد 5,000، الحد اليومي 20,000).
2. تحويل 1,250 إلى حساب `100058329017` → OTP → **200 مكتمل** (قيد مزدوج مرحّل).
3. تحويل 5,000 → **202 معلّق**: المبلغ يُجمَّد، تُفتح حالة `REV-…`، لا قيود محاسبية بعد.
4. طلب دعم حساس «رفع حد التحويل» مع الحد المطلوب والموافقة والتسجيل المباشر أو ملف WAV أو FLAC. في Docker تظهر حالة ASSESSING أولاً ثم خدمة Sada AI تعيد درجة اشتباه + جودة + إصدار النموذج؛ محرك المخاطر يقرر `SUBMITTED` أو `PENDING_REVIEW`. إذا كانت الخدمة متوقفة، يُسجَّل `UNAVAILABLE` ويستمر الطلب.
5. دخول كموظف مراجعة → قائمة المراجعة → استلام الحالة → الاستماع للتسجيل → قبول (ينفّذ التحويل من المجمّد) أو رفض (يعيد المبلغ). كل خطوة في سجل التدقيق. قبول تذكرة الدعم يطبّق التغيير المطلوب ويغلق التذكرة.
6. دخول كمدير → الإدارة → إعدادات المخاطر والصلاحيات وسجل التدقيق ودفتر الأستاذ والتقارير ومحاكي المؤسسة.
7. للمكالمة المباشرة افتح جلستين منفصلتين للعميل والمراجع، ثم اختر الدعم المباشر في كل منهما.

## الاختبارات

```bash
cd backend && uv run --locked pytest -q  # UC-01, UC-02, UC-04، توازن القيد المزدوج، OTP، الصلاحيات
cd ../ai-service && python -m pytest -q
cd ../frontend && npm ci
npx playwright install chromium firefox webkit
npm run verify
```

## واجهة الـ API (مختصر)

| الطريقة | المسار | الوصف |
|---|---|---|
| POST | /api/v1/auth/register, /login, GET /me | المصادقة (JWT) |
| GET | /api/v1/accounts, /accounts/{id}/transfers, /accounts/lookup/{no} | الحسابات |
| POST | /api/v1/transfers/precheck → /transfers | UC-01: فحص + OTP ثم تنفيذ (200) أو تعليق (202) |
| POST/GET | /api/v1/tickets | UC-02: طلب حساس بملف صوتي |
| GET/POST | /api/v1/cases, /{id}/claim, /{id}, /{id}/audio, /{id}/decision | UC-04 (موظفون) |
| PUT | /api/v1/auth/password | تغيير كلمة المرور |
| GET/POST | /api/v1/cases/submitted, /submitted/{id}/claim | مراجعة الطلبات العادية |
| GET/POST/DELETE | /api/v1/calls | مكالمات الدعم |
| GET/PUT | /api/v1/admin/settings, /users, /users/{id}/roles | الإدارة |
| GET | /api/v1/admin/audit, /ledger, /receipts, /model-reports | المراقبة والتقارير |
| POST | /api/v1/admin/ledger/{id}/reverse | عكس القيد |
| POST | AI: /v1/assessments | UC-03: تقييم تسجيل |

التوثيق التفاعلي: http://localhost:8000/docs و http://localhost:8100/docs

## قرارات تصميم تستحق الذكر في المناقشة

- **الدفتر هو الحقيقة**: الأرصدة تُحدَّث فقط داخل `modules/ledger/application/posting.py` بقيود متوازنة وقفل صفوف بترتيب ثابت؛ التصحيح بقيد عكسي (`reversal_of_id`) لا بالتعديل.
- **الرصيد المجمّد** منفصل عن المتاح: التعليق لا يرحّل قيوداً؛ القبول يرحّلها من المجمّد، والرفض يعيده.
- **الذكاء الاصطناعي ميزة لا أساس**: `ai_client.py` يحوّل أي فشل إلى `UNAVAILABLE` وتبقى قواعد المخاطر فعّالة.
- **لا درجة لصوت رديء**: خدمة AI تعيد `INSUFFICIENT_QUALITY` بدل رقم مضلل، وتحذف الملف المؤقت في كل مسار.
- **المصنّف قابل للاستبدال**: `SADA_AI_CLASSIFIER=stub` الآن؛ `lfcc_resnet18` يحمّل checkpoint من دفتر التدريب بنفس تعريف الشبكة (`models/lfcc_resnet18.py`) ونفس خصائص LFCC (`audio/features.py`).
- **الملفات الصوتية خارج قاعدة البيانات**: نسخة مشفّرة (Fernet) في `var/evidence`، تُبث عبر الـ API بعد التحقق من الصلاحية وتُحذف عند صدور القرار.

## ما لم يُنفَّذ بعد (الدفعة القادمة)

- التحقق من الاتصال عبر شبكات فعلية مقيدة باستخدام TURN وإعداد خدمة الوسائط للإنتاج.
- تدريب النموذج الأساسي B0 ودفتر التجارب (Kaggle) وتصدير checkpoint.
- ربط إرسال رمز التحقق بمزود فعلي والتحقق من صور التفسير الحقيقية للنموذج.

## المرحلة 3.6

لمراجعة المرحلة ٣٫٦، راجع [التقرير](Docs/PHASE_3_6.md) و[كشف الحساب](Docs/STATEMENTS.md) و[الإشعارات](Docs/NOTIFICATIONS.md). بعد تحديث الحزم عبر uv sync --locked شغّل uv run alembic upgrade head من مجلد backend. يفعّل Docker Compose إشعارات Redis تلقائياً. للتحقق من الواجهة شغّل npm run verify من مجلد frontend.

## المراحل 3.7 إلى 3.10

أصبحت لوحة الإدارة تعرض [حالة المهام وإعادة المحاولة](Docs/WORKERS.md). ولتجربة [المكالمات عبر LiveKit](Docs/MEDIA.md) يمكن تفعيل خادم الوسائط الاختياري لمعالجة صوت العميل بموافقته. يبقى الاتصال المباشر هو الوضع الافتراضي محلياً.

بعد تثبيت الحزم من مجلد `backend`، شغّل `uv run --locked alembic upgrade head` للوصول إلى إصدار قاعدة البيانات `0010`. راجع [تجربة النشر المحلي عبر HTTPS واستعادة النسخ الاحتياطية](Docs/STAGING.md) و[تقرير التحقق النهائي وحدود التجربة](Docs/PHASE_3_FINAL.md).
