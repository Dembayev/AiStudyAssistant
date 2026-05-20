#!/usr/bin/env bash
# ============================================================================
# Локальная инициализация git и push в GitHub.
# Запускается на твоём Mac в папке ~/AiStudyAssistant.
#
# Перед запуском:
#   - убедись, что у тебя настроена авторизация к GitHub
#     (gh auth login  ИЛИ  GitHub CLI / SSH-ключ / Personal Access Token в keychain)
# ============================================================================
set -euo pipefail

REPO_URL="https://github.com/Dembayev/AiStudyAssistant.git"

# Если был сломанный .git от прошлой попытки — удаляем
if [ -d .git ]; then
  echo "==> найден существующий .git — удаляю (был сломанный)"
  rm -rf .git
fi

echo "==> git init"
git init -b main
git config user.name  "Dembayev"
git config user.email "mastaok02@gmail.com"

echo "==> first commit"
git add .
git commit -m "feat: Phase 1 — vertical slice (Telegram + Claude + SQLite)

Структура:
- Telegram bot (aiogram 3, HTML parse mode)
- Intent classifier (Haiku 4.5) + tutor pipeline (Sonnet 4.6)
- Storage: SQLAlchemy async + aiosqlite
- 6 commands: /start /help /hint /solve /explain /check /reset
- Markdown→Telegram HTML formatter с auto-split
- VPS deploy script (systemd)
- Smoke test без Telegram
- README с roadmap фаз 1-7"

echo "==> добавляю remote"
git remote add origin "$REPO_URL" 2>/dev/null || git remote set-url origin "$REPO_URL"

echo "==> push"
git push -u origin main

echo ""
echo "✅ Готово. Открой https://github.com/Dembayev/AiStudyAssistant"
