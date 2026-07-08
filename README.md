# Finance Tracker

Django-сайт для учёта личных расходов с категориями, автокатегоризацией и Telegram-ботом.

## Что уже есть

- Регистрация и вход пользователей.
- Личный кабинет с тратами за день, месяц, год или выбранный период.
- Категории пользователя: можно создавать свои и задавать ключевые слова.
- Автокатегоризация: `бургер 2500` попадёт в `Еда`, `такси 1200` в `Проезд`.
- Telegram-интеграция через webhook или локальный polling.
- Админ-обзор только для superuser: `/staff/overview/`.
- Секреты вынесены в `.env`, пример лежит в `.env.example`.
- Поддержка PostgreSQL через `DATABASE_URL`, с SQLite fallback для быстрой разработки.

## Запуск локально

```powershell
Copy-Item .env.example .env
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Откройте сайт: http://127.0.0.1:8000/

## PostgreSQL

Если нужен PostgreSQL локально:

```powershell
docker compose up -d
```

Потом оставьте в `.env` строку:

```env
DATABASE_URL=postgresql://finance_user:finance_password@localhost:5432/finance_tracker
```

и выполните миграции.

## Telegram

1. Создайте бота у `@BotFather`.
2. Вставьте токен и username бота в `.env`: `TELEGRAM_BOT_TOKEN=...` и `TELEGRAM_BOT_USERNAME=your_bot_username`.
3. Войдите на сайт, откройте `Профиль`, скопируйте команду `/start ...`.
4. Отправьте её боту.
5. После привязки пишите боту расходы: `такси 1200`, `бургер 2500`.

Для локальной разработки без публичного домена:

```powershell
.\.venv\Scripts\python.exe manage.py telegram_poll
```

Для production-webhook нужен HTTPS-домен:

```powershell
.\.venv\Scripts\python.exe manage.py set_telegram_webhook https://your-domain.kz
```

## Внутренний API

`POST /api/expenses/` принимает JSON и требует заголовок `X-API-Key`.

```json
{
  "username": "demo",
  "text": "плов 1800"
}
```
