require('dotenv').config();
const { spawn } = require('child_process');

// Start Express server
require('./server');

// Start bot in same process
const bot = require('./bot');
const PUBLIC_URL = (process.env.PUBLIC_URL || '').replace(/\/$/, '');
if (PUBLIC_URL && PUBLIC_URL.indexOf('https://') === 0) {
  bot.telegram.setChatMenuButton({ menuButton: { type: 'web_app', text: 'Open Zenvoria', web_app: { url: PUBLIC_URL } } })
    .then(() => console.log('Menu button set to mini app'))
    .catch(e => console.error('Menu button error:', e.message));
}
bot.launch().then(() => console.log('Bot started (polling)')).catch(e => { console.error('Bot launch error:', e); });

process.once('SIGINT', () => bot.stop('SIGINT'));
process.once('SIGTERM', () => bot.stop('SIGTERM'));