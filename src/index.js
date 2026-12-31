require('dotenv').config();
const { spawn } = require('child_process');

// Start Express server
require('./server');

// Start bot in same process
const bot = require('./bot');
bot.launch().then(() => console.log('Bot started (polling)')).catch(e => { console.error('Bot launch error:', e); });

process.once('SIGINT', () => bot.stop('SIGINT'));
process.once('SIGTERM', () => bot.stop('SIGTERM'));