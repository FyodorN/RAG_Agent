#!/bin/bash
# test_manual.sh - smoke-тест работоспособности /chat
#
# Решает Windows/Git Bash проблему с экранированием JSON в командной строке:
# JSON пишется во временный файл и передаётся в curl через --data-binary @file.
# Это делает скрипт переносимым между Linux, macOS и Git Bash на Windows.
#
# Запуск: chmod +x test_manual.sh && ./test_manual.sh

BASE="http://localhost:8000/chat"

# Цвета (работают в Git Bash и обычном bash)
G='\033[0;32m'
Y='\033[1;33m'
R='\033[0;31m'
N='\033[0m'

# Временный файл для JSON-payload
PAYLOAD_FILE="$(mktemp)"
trap 'rm -f "$PAYLOAD_FILE"' EXIT   # удалить при выходе из скрипта

# Определяем какой curl использовать.
# В Git Bash curl.exe гарантированно настоящий, в Linux/macOS - просто curl.
if command -v curl.exe >/dev/null 2>&1; then
    CURL="curl.exe"
else
    CURL="curl"
fi

run_test() {
    local title="$1"
    local payload="$2"

    echo ""
    echo -e "${Y}==================================================${N}"
    echo -e "${Y}$title${N}"
    echo -e "${Y}==================================================${N}"

    # Пишем JSON в файл (bash здесь работает корректно - нет проблем с экранированием)
    printf '%s' "$payload" > "$PAYLOAD_FILE"

    # curl читает payload из файла → нет проблем с кавычками/spaces/non-ASCII
    response=$("$CURL" -s -X POST "$BASE" \
        -H "Content-Type: application/json; charset=utf-8" \
        --data-binary "@$PAYLOAD_FILE")

    # Проверяем что ответ непустой
    if [ -z "$response" ]; then
        echo -e "${R}ОШИБКА: пустой ответ от сервера${N}"
        return
    fi

    echo "$response"
}

# ─── Smoke-test: сервис вообще отвечает? ─────────────────────────────────────
echo -e "${Y}Проверка /health...${N}"
health=$("$CURL" -s http://localhost:8000/health)
if [ "$health" != '{"status":"ok"}' ]; then
    echo -e "${R}/health не отвечает корректно. Получено: $health${N}"
    echo -e "${R}Убедись, что сервис запущен (docker-compose up).${N}"
    exit 1
fi
echo -e "${G}/health OK${N}"

# ─── Тесты ────────────────────────────────────────────────────────────────────

run_test "ТЕСТ 1: Стипендия без страны → ожидается needs_clarification" \
    '{"session_id":"t1","message":"Какая стипендия?"}'

run_test "ТЕСТ 2: Стипендия Германии → ожидается answered + 1200" \
    '{"session_id":"t2","message":"Какая стипендия в Германии?"}'

run_test "ТЕСТ 3: Стипендия Франции → ожидается answered + 1300" \
    '{"session_id":"t3","message":"Какая стипендия во Франции?"}'

run_test "ТЕСТ 4: Дедлайн → ожидается answered + '25'" \
    '{"session_id":"t4","message":"Когда дедлайн?"}'

run_test "ТЕСТ 5: Испания → ожидается not_found" \
    '{"session_id":"t5","message":"Есть ли стажировка в Испании?"}'

run_test "ТЕСТ 6: Налог без страны → ожидается needs_clarification" \
    '{"session_id":"t6","message":"Сколько налог?"}'

run_test "ТЕСТ 7а: Multi-turn - устанавливаем Германию" \
    '{"session_id":"multi","message":"Какая стипендия в Германии?"}'

run_test "ТЕСТ 7б: Multi-turn - follow-up БЕЗ страны (ожидается answered + 1200)" \
    '{"session_id":"multi","message":"Какая там стипендия?"}'

echo ""
echo -e "${G}==================================================${N}"
echo -e "${G}  Все запросы выполнены.${N}"
echo -e "${G}  Проверь поле 'status' и 'answer' в каждом ответе.${N}"
echo -e "${G}==================================================${N}"