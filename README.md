# Zenvoria — Telegram Bot + Mini App

A Telegram bot with a mini app for game top-ups, gift cards, Steam wallet and Telegram Stars/Premium, powered by the YuPay Merchant API.

## Setup

1. Copy `.env.example` to `.env` and fill in values (already filled).
2. Install dependencies: `npm install`
3. Start: `npm start`

The Express server (mini app + API proxy) and the Telegram bot (polling) run together.

## Environment

- `TELEGRAM_BOT_TOKEN` — bot token
- `YUPAY_BASE_URL` — https://api.yupay.uz
- `YUPAY_API_KEY` — ypk_...
- `PORT` — server port (default 3000)
- `PUBLIC_URL` — public HTTPS URL of the mini app (for Telegram Web App button)
- `ADMIN_TELEGRAM_IDS` — comma-separated admin Telegram user ids

## Public URL / Mini App

Telegram mini apps need a public HTTPS URL. For local dev use a tunnel:

```
npx localtunnel --port 3000
```

Then set `PUBLIC_URL` to the tunnel URL and restart. To register the mini app in BotFather, use `/newapp` or set the menu button via the bot.

## Notes

- The API key stays on the server; the mini app calls our `/api/*` proxy.
- Orders are charged to the YuPay deposit balance. Top up the deposit in the YuPay cabinet first.