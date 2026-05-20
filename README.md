# AI Study Assistant — Telegram Tutor Bot

Персональный AI-репетитор в Telegram для университетских студентов (фокус: CS-факультет, но поддержка математики, английского, физики и других предметов).

**Основной принцип:** учить пониманию, а не выдавать готовые ответы.

---

## Архитектура (целевая)

```
Telegram (aiogram)
    │
    ▼
  Bot Layer  ──────► Formatters (HTML / LaTeX→PNG)
    │
    ▼
Intent Classifier  (Haiku, JSON)
    │
    ▼
Pipeline Orchestrator
    │  ┌──► Math Module      ─► SymPy verifier
    │  ├──► Code Module      ─► Python sandbox
    │  ├──► English Module
    │  ├──► Tutor Module     (Socratic)
    │  └──► Exam Module
    │
    ▼
LLM Core (Sonnet 4.6 — solver/explainer; Haiku 4.5 — classifier/verifier)
    │
    ▼
Self-Check Layer (separate LLM cold-start verification)
    │
    ▼
Response Formatter ─► Telegram
    │
    ▼
Storage (SQLite → Postgres later)
   • users   • sessions   • interactions
   • mastery (BKT)   • misconceptions
```

---

## Roadmap по фазам

### Phase 1 — Vertical slice (текущая)
- [x] Скелет проекта, конфиги, dependency management
- [x] Anthropic клиент с retry и моделями Sonnet/Haiku
- [x] SQLite + SQLAlchemy async, базовые модели
- [x] Intent classifier (Haiku, structured JSON)
- [x] Tutor system prompt с structured response
- [x] Aiogram бот: `/start`, `/help`, `/hint`, `/solve`, `/explain`, `/reset`
- [x] Logging, error handling, graceful fallbacks
- [x] Smoke test без Telegram

### Phase 2 — External verifiers (качество ответов)
- [ ] Multi-agent: отдельный verifier-вызов на холодном старте
- [ ] SymPy verifier для математики (символьная проверка)
- [ ] Python sandbox (Docker / subprocess + resource limits) для проверки кода
- [ ] LaTeX → PNG рендеринг для математических формул в Telegram
- [ ] Uncertainty calibration: ответ маркируется как verified / unverified

### Phase 3 — Multimodal input
- [ ] OCR через Claude Vision (фолбэк на Mathpix для тяжёлой математики)
- [ ] PDF processing (PyMuPDF)
- [ ] Disambiguation: «вот что я распознал — подтверди?» перед решением

### Phase 4 — Source grounding (RAG)
- [ ] Индексация учебников (CLRS, SICP, Tanenbaum, Murphy, Goodfellow и т.д.) через FAISS + embeddings
- [ ] Цитаты в ответе со ссылками на главу/раздел
- [ ] Запрет на «теоремы из воздуха»

### Phase 5 — Adaptive learning
- [ ] Knowledge graph тем + prerequisites
- [ ] Bayesian Knowledge Tracing: трекинг владения каждой темой
- [ ] Spaced repetition: бот сам поднимает слабые темы
- [ ] Mastery-aware adaptive verbosity

### Phase 6 — Exam mode
- [ ] Генератор задач по теме (controlled difficulty)
- [ ] Тренажёр под ЕНТ / IELTS / университетский экзамен
- [ ] Подробная обратная связь с разбором ошибок
- [ ] Прогресс-отчёты («где у тебя слабо, что повторить»)

### Phase 7 — Production hardening
- [ ] Migration на Postgres + Redis для сессий
- [ ] Rate limiting, abuse protection
- [ ] Observability: traces, metrics, eval dashboard
- [ ] Gold-set + LLM-as-judge regression tests

---

## Установка и запуск (Phase 1)

### 1. Зависимости

```bash
cd AiStudyAssistant
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Получить токены

- **Telegram бот:** напиши [@BotFather](https://t.me/BotFather) в Telegram → `/newbot` → скопируй токен
- **Anthropic API ключ:** https://console.anthropic.com/ → API Keys → Create

### 3. Конфигурация

```bash
cp .env.example .env
# Открой .env и заполни TELEGRAM_BOT_TOKEN и ANTHROPIC_API_KEY
```

### 4. Smoke-тест (без Telegram)

```bash
python -m tests.smoke
```

Этот скрипт прогоняет несколько типовых запросов через pipeline и печатает результаты в консоль — чтобы проверить, что LLM и БД работают.

### 5. Запуск бота

```bash
python main.py
```

Найди бота в Telegram (имя ты задал в BotFather) и напиши ему любой учебный вопрос.

---

## Команды бота

| Команда      | Что делает                                                          |
|--------------|---------------------------------------------------------------------|
| `/start`     | Приветствие, краткий гайд                                           |
| `/help`      | Список команд и философия бота                                      |
| `/hint`      | Сократический режим: только подсказка, не решение                   |
| `/solve`     | Полное решение со всеми шагами (используй экономно)                 |
| `/explain <тема>` | Объяснение концепции с нуля + примеры                          |
| `/reset`     | Очистить контекст сессии                                            |

Без префикса — бот сам определяет, что нужно (intent classifier).

---

## Структура каталогов

```
AiStudyAssistant/
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── main.py                     # Точка входа
├── src/
│   ├── bot/                    # Telegram слой (aiogram)
│   │   ├── handlers.py
│   │   └── formatters.py
│   ├── core/                   # Orchestration + промпты
│   │   ├── pipeline.py
│   │   ├── intent.py
│   │   └── prompts.py
│   ├── llm/                    # Anthropic client wrapper
│   │   └── client.py
│   ├── modules/                # Subject-specific (stubs в Phase 1)
│   ├── storage/                # БД
│   │   ├── db.py
│   │   ├── models.py
│   │   └── repository.py
│   ├── verification/           # Phase 2: SymPy / sandbox
│   ├── ocr/                    # Phase 3
│   ├── rag/                    # Phase 4
│   ├── rendering/              # Phase 2: LaTeX → PNG
│   └── utils/
│       ├── config.py
│       └── logging.py
└── tests/
    └── smoke.py
```

---

## Принципы качества (важно!)

1. **Никаких уверенных неправильных ответов.** Если бот не уверен — он *должен* это сказать.
2. **Адаптивная verbosity.** Простой вопрос → короткий ответ. Сложная задача → полная структура.
3. **Teach-first.** По умолчанию hint, не solve. `/solve` доступен, но с мягким напоминанием попробовать самому.
4. **Source-grounding** (Phase 4): никаких теорем «из воздуха», только проверенные учебники.
5. **External verification** (Phase 2): математика проверяется SymPy, код — реальным запуском.
