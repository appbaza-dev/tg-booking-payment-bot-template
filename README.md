# Telegram Booking & Payment Bot Template

A clean, production-structured starter template for a business booking bot built with **Python**, **aiogram 3**, and **SQLite**.

## Features
- Step-by-step booking flow using FSM (`Service -> Date/Time -> Contact -> Confirmation`)
- Persistent booking storage in local **SQLite** database (`bookings.db`)
- Instant **admin notifications** in Telegram when a client submits a booking
- **YooKassa payment integration stub** showing safe amount validation and webhook payload structure (ready to connect to your backend)
- Strict environment variable configuration via `.env` (no hardcoded secrets)

## Architecture
```text
Client (Telegram)
   │
   ▼
aiogram 3 Dispatcher + FSM
   ├──► SQLite (services & bookings)
   ├──► Admin Telegram Chat (instant alert)
   └──► Payment Service Stub (YooKassa webhook / confirmation)
```

## Quick Start

1. **Clone or download this repository** and create a virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Windows: .venv\Scripts\activate
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Fill in `BOT_TOKEN` (from `@BotFather`) and `ADMIN_CHAT_ID`.

4. **Run the bot:**
   ```bash
   python bot.py
   ```

## Production Notes
- Never trust client-supplied prices: always resolve `amount` server-side from your service catalog before creating a payment.
- Store sensitive files and databases outside the web root if deploying alongside a PHP/Python web app.
- Verify incoming YooKassa webhook notifications by checking payment status directly via the YooKassa API.

## Author
**Nadezhda Cheboksarova** — Full-Stack & AI Automation Developer  
Portfolio: https://app-baza.ru/en/ | Google Developer Profile: https://g.dev/appbaza
