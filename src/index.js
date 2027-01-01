require('dotenv').config();

// Start Express server
require('./server');

// Start User Bot
const bot = require('./bot');
const { createAdminBot } = require('./adminBot');

const PUBLIC_URL = (process.env.PUBLIC_URL || '').replace(/\/$/, '');

if (bot.enabled) {
  if (PUBLIC_URL && PUBLIC_URL.indexOf('https://') === 0) {
    bot.telegram
      .setChatMenuButton({
        menuButton: { type: 'web_app', text: 'Open Zenvoria', web_app: { url: PUBLIC_URL } },
      })
      .then(() => console.log('Menu button set to mini app'))
      .catch((e) => console.error('Menu button error:', e.message));
  }
  bot.telegram.deleteWebhook({ drop_pending_updates: true })
    .then(() => bot.launch())
    .then(() => console.log('User bot started (polling)'))
    .catch((e) => {
      console.error('User bot launch error:', e.message);
    });
}

// Start Dedicated Admin Bot (only when ADMIN_BOT_TOKEN differs from TELEGRAM_BOT_TOKEN)
const adminBot = createAdminBot();
if (adminBot.enabled) {
  adminBot.telegram.deleteWebhook({ drop_pending_updates: true })
    .then(() => adminBot.launch())
    .then(() => console.log('Admin bot started (polling)'))
    .catch((e) => {
      console.error('Admin bot launch error:', e.message);
    });
}

const shutdown = (sig) => {
  if (bot.enabled) bot.stop(sig);
  if (adminBot.enabled) adminBot.stop(sig);
};
process.once('SIGINT', () => shutdown('SIGINT'));
process.once('SIGTERM', () => shutdown('SIGTERM'));