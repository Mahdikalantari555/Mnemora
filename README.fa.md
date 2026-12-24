<div dir="rtl">

# Mnemora

**زیرساخت حافظه محلی و مستقل از مدل برای Agentها**

Mnemora هسته‌ای تراکنشی بر پایه SQLite، API مستقیم Python، CLI و سرور اختیاری MCP روی stdio دارد. حافظه‌ها با منشأ و هویت Agent ذخیره می‌شوند، جست‌وجوی متنی بدون مدل فعال است و نوشته‌های غیرقابل‌اعتماد به‌صورت پیش‌فرض برای بازبینی باقی می‌مانند. برای عملیات اصلی به LLM، مدل Embedding، دیتابیس خارجی، GPU یا اینترنت نیاز نیست.

[English](README.md) · [تغییر OpenSpec](openspec/changes/offline-agent-memory-platform/) · [راهنمای MCP](docs/mcp.md) · [مهاجرت](docs/migration.md) · [عملیات و امنیت](docs/operations.md) · [تصمیم‌های ادغام](docs/decisions.md) · [بنچمارک](docs/benchmarks/README.md)

## شروع سریع

Python 3.11 یا جدیدتر کافی است. هسته هیچ وابستگی زمان‌اجرای اجباری ندارد.

```bash
python -m pip install -e .
python -m mnemora init --db ./memory.sqlite3
python -m mnemora append 'Alice works at Acme' --db ./memory.sqlite3
python -m mnemora search Alice --db ./memory.sqlite3
python -m mnemora status --db ./memory.sqlite3
```

مسیر پیش‌فرض دیتابیس `~/.local/share/mnemora/memory.sqlite3` است؛ با `MNEMORA_DB` یا `--db` قابل تغییر است. هویت محلی اولیه `owner` است و برای هسته به کلید API نیاز نیست.

## API مستقیم

```python
from mnemora import Database, MemoryService

with Database("./memory.sqlite3") as db:
    owner = MemoryService(db)
    memory = owner.append("یادداشت آزمایشی", source_ref="conversation:42")
    print(owner.read(memory["memory_id"]))
    print(owner.search("آزمایشی")["items"])
```

## MCP

```bash
python -m pip install -e '.[mcp]'
python -m mnemora namespace create team --db ./memory.sqlite3
python -m mnemora agent create reader-a --role reader --namespace team --db ./memory.sqlite3
python -m mnemora agent create writer-b --role writer --namespace team --db ./memory.sqlite3
python -m mnemora serve --db ./memory.sqlite3
```

توکن فقط یک بار نمایش داده می‌شود؛ آن را در محیط Client با نام `MNEMORA_CREDENTIAL` نگه دارید و در مخزن Commit نکنید. سرور از SDK رسمی MCP استفاده می‌کند و stdout فقط برای پروتکل است. نمونه دو Agent در [راهنمای MCP](docs/mcp.md) موجود است.

## قابلیت‌های پیاده‌سازی‌شده

- SQLite نسخه ۱، WAL، Foreign Key، تراکنش صریح، زمان انتظار محدود، رد نسخه آینده Schema، پشتیبان‌گیری/بازیابی و بررسی یکپارچگی.
- قراردادهای نسخه‌بندی‌شده حافظه، Entity و Relation؛ منشأ، زمان UTC، metadata، وضعیت بازبینی و کلید idempotency.
- جداسازی namespace و نقش‌های reader، writer، curator و owner؛ توکن هش‌شده، انقضا، چرخش و لغو؛ Audit فقط‌افزایشی.
- Ruleهای قطعی انگلیسی و فارسی با span و شواهد؛ تاریخ ISO، عدد، کمیت و مدت؛ حفظ متن خام اگر قاعده‌ای تشخیص ندهد.
- FTS5/BM25 در صورت موجود بودن و fallback قطعی در نبود آن؛ جست‌وجوی ID و Alias؛ فیلتر و امتیازهای قابل توضیح.
- پیشنهاد تکرار و تناقض بدون بازنویسی خودکار؛ وضعیت pending پیش‌فرض؛ بازبینی، بایگانی و حذف فیزیکی فقط برای owner.
- بررسی و dry-run مهاجرت CortexKG، import تکرارناپذیر، backup قبل از اعمال، گزارش خطا/تبدیل و export/import بومی.
- CLI، API Python، MCP stdio و رابط مدیریتی اختیاری Streamlit که همگی از یک سرویس استفاده می‌کنند.
- تست آفلاین، امنیت/RBAC، مهاجرت، هم‌زمانی و بنچمارک ۱هزار، ۱۰هزار و ۱۰۰هزار رکورد.

## قابلیت‌های اختیاری

| قابلیت | وضعیت |
|---|---|
| MCP | پیاده‌سازی‌شده با SDK رسمی؛ `.[mcp]` |
| ONNX CPU | Adapter و نصب صریح فایل محلی با SHA-256؛ `.[onnx]`. فایل MiniLM همراه پروژه نیست و کیفیت آن ادعا نشده است. |
| جست‌وجوی ترکیبی | RRF قطعی؛ اگر semantic در دسترس نباشد، lexical ادامه می‌دهد. |
| Duckling | Adapter HTTP اختیاری با `MNEMORA_DUCKLING_URL`؛ در خطا به Rule داخلی برمی‌گردد. پشتیبانی فارسی ادعا نمی‌شود. |
| LLM | Endpoint سازگار با OpenAI فقط با تنظیم صریح؛ خروجی Proposal است و پیش‌فرض خاموش است. |
| Cactus / Needle | فعال نشده؛ دانلود خودکار موتور/وزن در اولین اجرا و نبود شواهد آفلاین/کیفیت/منابع. |
| RecaMem | موتور کامل و RTU وارد نشده؛ تصمیم‌ها در سند جدا ثبت شده‌اند. |
| HTTP MCP | عرضه نشده؛ فقط stdio. |
| UI | اختیاری `.[ui]`؛ `python -m mnemora ui`؛ پیش‌فرض loopback. |

## مهاجرت و عملیات

```bash
python -m mnemora inspect graph_memory.json --db ./memory.sqlite3
python -m mnemora import graph_memory.json --dry-run --db ./memory.sqlite3
python -m mnemora import graph_memory.json --db ./memory.sqlite3
python -m mnemora export memory.json --db ./memory.sqlite3
python -m mnemora backup backup.sqlite3 --db ./memory.sqlite3
python -m mnemora restore backup.sqlite3 --db ./memory.sqlite3
```

فایل اصلی تغییر نمی‌کند. مسیر import به `--import-root` محدود است (پیش‌فرض `.`). راهنمای کامل در [مهاجرت](docs/migration.md) و [عملیات](docs/operations.md) است.

## تست و توسعه

```bash
python -m pip install -e '.[dev,mcp,onnx]'
python -m unittest discover -s tests -v
python -m pytest -q
ruff check mnemora tests scripts
ruff format --check mnemora tests scripts
mypy mnemora --ignore-missing-imports
npx --yes @fission-ai/openspec@2.4.2 validate offline-agent-memory-platform --strict
python -m scripts.benchmark --output docs/benchmarks/offline-core.json
```

تست هسته بدون بسته اختیاری اجرا می‌شود و تست‌های اختیاری ناموجود به‌صورت skip گزارش می‌شوند. UI قدیمی CortexKG برای مرجع مهاجرت در `app/legacy_app.py` باقی مانده و مسیر پیش‌فرض نیست. [گزارش baseline](docs/architecture/current-state.md) وضعیت نمونه اولیه قبلی است، نه ادعای قابلیت فعلی.

## مجوز

MIT؛ [LICENSE](LICENSE). مجوز وابستگی‌ها و مدل‌های اختیاری در [تصمیم‌های ادغام](docs/decisions.md) ثبت شده است.

</div>
