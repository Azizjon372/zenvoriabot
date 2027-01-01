require('dotenv').config();

const db = require('./db');

// Start Express server
require('./server');

// Start User Bot
const bot = require('./bot');
const { createAdminBot } = require('./adminBot');

const PUBLIC_URL = (process.env.PUBLIC_URL || '').replace(/\/$/, '');
const DISABLE_POLLING = String(process.env.DISABLE_POLLING || '').toLowerCase() === 'true';
const adminBot = createAdminBot();
const runningBots = new Set();

function isConflictError(err) {
  return err?.response?.error_code === 409 || /409:?\s*Conflict/i.test(String(err?.message || ''));
}

async function launchBotSafely(label, instance, attempt = 1) {
  try {
    await instance.telegram.deleteWebhook({ drop_pending_updates: true });
    runningBots.add(instance);
    await instance.launch();
    console.log(`${label} started (polling)`);
  } catch (err) {
    runningBots.delete(instance);
    try { instance.stop('conflict'); } catch {}
    if (isConflictError(err)) {
      if (attempt === 1) {
        console.warn(`${label}: 409 Conflict on startup, retrying once after 3s...`);
        await new Promise((r) => setTimeout(r, 3000));
        return launchBotSafely(label, instance, 2);
      }
      console.warn(
        `${label}: polling skipped (another bot instance is already active with this token — 409 Conflict). Web API and outbound messages remain active.`
      );
      return;
    }
    console.error(`${label} launch error:`, err?.message || err);
  }
}

(async () => {
  await db.initMongo();

  if (DISABLE_POLLING) {
    console.log('Bot polling disabled via DISABLE_POLLING=true (Web API remains active).');
    return;
  }

  if (bot.enabled) {
    if (PUBLIC_URL && PUBLIC_URL.indexOf('https://') === 0) {
      bot.telegram
        .setChatMenuButton({
          menuButton: { type: 'web_app', text: 'Open Zenvoria', web_app: { url: PUBLIC_URL } },
        })
        .then(() => console.log('Menu button set to mini app'))
        .catch((e) => console.error('Menu button error:', e.message));
    }
    launchBotSafely('User bot', bot);
  }

  // Start Dedicated Admin Bot (only when ADMIN_BOT_TOKEN differs from TELEGRAM_BOT_TOKEN)
  if (adminBot.enabled) {
    launchBotSafely('Admin bot', adminBot);
  }
})();

const shutdown = async (sig) => {
  for (const instance of runningBots) {
    try { instance.stop(sig); } catch {}
  }
  runningBots.clear();
  try { await db.closeMongo(); } catch {}
  process.exit(0);
};
process.once('SIGINT', () => shutdown('SIGINT'));
process.once('SIGTERM', () => shutdown('SIGTERM'));