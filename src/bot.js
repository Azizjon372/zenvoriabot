require('dotenv').config();
const { Telegraf, Markup } = require('telegraf');
const db = require('./db');

const bot = new Telegraf(process.env.TELEGRAM_BOT_TOKEN);
const admin = require('./admin');
const PUBLIC_URL = (process.env.PUBLIC_URL || '').replace(/\/$/, '');

function miniAppKeyboard() {
  if (!PUBLIC_URL || PUBLIC_URL.indexOf('https://') !== 0) return Markup.inlineKeyboard([[Markup.button.callback('Open app', 'open_app')]]);
  return Markup.inlineKeyboard([[Markup.button.webApp('🎮 Open Zenvoria', PUBLIC_URL)]]);
}

bot.start(async (ctx) => {
  db.upsertUser({ id: ctx.from.id, username: ctx.from.username, first_name: ctx.from.first_name, last_name: ctx.from.last_name });
  await ctx.reply(
    `Welcome to Zenvoria, ${ctx.from.first_name || 'friend'}! 🎮\n\nTop up your favorite games, buy gift cards and Telegram Stars/Premium — fast and secure.\n\nTap the button below to open the mini app.`,
    miniAppKeyboard()
  );
});

bot.command('app', async (ctx) => {
  await ctx.reply('Open the Zenvoria mini app:', miniAppKeyboard());
});

const TOPUP_INFO = `Hisobni to'ldirish uchun:\nKarta: 9860170130162846\nIsm: Azizjon Ravshanov`;
bot.command('hisobni', async (ctx) => ctx.reply(TOPUP_INFO));
bot.command('hisobni_toldirish', async (ctx) => ctx.reply(TOPUP_INFO));
bot.hears(/^\/hisobni\s*to['’]?ldirish/i, async (ctx) => ctx.reply(TOPUP_INFO));

function isAdminCtx(ctx) { return admin.isAdmin(ctx.from?.id); }

function adminMenuKeyboard() {
  return Markup.inlineKeyboard([
    [Markup.button.callback('💰 Balance', 'adm_balance'), Markup.button.callback('📦 Orders', 'adm_orders')],
    [Markup.button.callback('📊 Stats', 'adm_stats'), Markup.button.callback('👥 Users', 'adm_users')],
    [Markup.button.callback('🔄 Refresh order', 'adm_refresh'), Markup.button.callback('📣 Broadcast', 'adm_broadcast')],
  ]);
}

bot.command('balance', async (ctx) => {
  const admins = (process.env.ADMIN_TELEGRAM_IDS || '').split(',').map(s => s.trim()).filter(Boolean);
  if (!admins.includes(String(ctx.from.id))) return ctx.reply('Sizga taqiqlangan.');
  try {
    const axios = null;
    const yupay = require('./yupay');
    const m = await yupay.me();
    await ctx.reply(`Merchant: ${m.title}\nStatus: ${m.status}\nBalance: $${m.balance_usd}\nID: ${m.merchant_id}`);
  } catch (e) { await ctx.reply('Error: ' + e.message); }
});

bot.command('orders', async (ctx) => {
  const admins = (process.env.ADMIN_TELEGRAM_IDS || '').split(',').map(s => s.trim()).filter(Boolean);
  if (!admins.includes(String(ctx.from.id))) return ctx.reply('Sizga taqiqlangan.');
  const rows = db.getAllOrders(20);
  if (!rows.length) return ctx.reply('No orders yet.');
  const lines = rows.map(r => `#${r.id} ${r.sku_name || r.sku_id} — ${r.status} — $${r.price_usd} (user ${r.telegram_user_id})`);
  await ctx.reply(lines.join('\n'));
});

bot.command('admin', async (ctx) => {
  // Only the admin id may open the admin panel; others get no reply.
  if (!isAdminCtx(ctx)) return;
  await ctx.reply('🛠 Admin panel', adminMenuKeyboard());
});

// Top up a user's balance by Telegram id: /addbalance <telegram_id> <amount>
bot.command('addbalance', async (ctx) => {
  if (!isAdminCtx(ctx)) return ctx.reply('Sizga taqiqlangan.');
  const parts = (ctx.message.text || '').trim().split(/\s+/);
  const tid = Number(parts[1]);
  const amt = Number(parts[2]);
  if (!tid || !isFinite(amt)) return ctx.reply('Usage: /addbalance <telegram_id> <amount>');
  const bal = db.addUserBalance(tid, amt);
  await ctx.reply(`Balance updated. User ${tid} new balance: $${Number(bal).toFixed(2)}`);
});

bot.command('stats', async (ctx) => {
  if (!isAdminCtx(ctx)) return ctx.reply('Sizga taqiqlangan.');
  const users = db.countUsers();
  const orders = db.countOrders();
  const byStatus = db.ordersByStatus();
  const rev = db.revenueUsd();
  const lines = [
    `👥 Users: ${users}`,
    `📦 Orders: ${orders}`,
    `💵 Revenue (delivered/paid): $${Number(rev).toFixed(2)}`,
    '',
    'By status:',
    ...byStatus.map(s => `  ${s.status || 'unknown'}: ${s.c}`),
  ];
  await ctx.reply(lines.join('\n'));
});

bot.command('users', async (ctx) => {
  if (!isAdminCtx(ctx)) return ctx.reply('Sizga taqiqlangan.');
  const rows = db.getAllUsers(20);
  if (!rows.length) return ctx.reply('No users yet.');
  const lines = rows.map(r => `#${r.telegram_id} ${r.first_name || ''} ${r.last_name || ''} @${r.username || '-'} (${r.created_at})`);
  await ctx.reply(lines.join('\n'));
});

bot.command('orderinfo', async (ctx) => {
  if (!isAdminCtx(ctx)) return ctx.reply('Sizga taqiqlangan.');
  const arg = (ctx.message.text || '').split(/\s+/)[1];
  if (!arg) return ctx.reply('Usage: /orderinfo <merchant_order_id>');
  const local = db.getOrderByMerchantId(arg);
  if (!local) return ctx.reply('Order not found in DB.');
  let remote = null;
  try { remote = await require('./yupay').getOrder(arg); } catch (e) { remote = { error: e.message }; }
  if (remote && !remote.error) {
    db.updateOrder(arg, { status: remote.status, failure_reason: remote.failure_reason || null, delivery_json: remote.delivery ? JSON.stringify(remote.delivery) : null });
  }
  const fresh = db.getOrderByMerchantId(arg);
  const delivery = fresh.delivery_json ? JSON.parse(fresh.delivery_json) : null;
  const lines = [
    `Order #${fresh.id}`,
    `Merchant: ${fresh.merchant_order_id}`,
    `YuPay: ${fresh.order_id || '-'}`,
    `User: ${fresh.telegram_user_id}`,
    `SKU: ${fresh.sku_name || fresh.sku_id}`,
    `Brand: ${fresh.brand_slug}`,
    `Price: $${fresh.price_usd}`,
    `Status: ${fresh.status}`,
    fresh.failure_reason ? `Reason: ${fresh.failure_reason}` : '',
    delivery ? `Delivery: ${JSON.stringify(delivery)}` : '',
    `Created: ${fresh.created_at}`,
  ].filter(Boolean);
  await ctx.reply(lines.join('\n'));
});

// Broadcast: /broadcast <text>
bot.command('broadcast', async (ctx) => {
  if (!isAdminCtx(ctx)) return ctx.reply('Sizga taqiqlangan.');
  const text = (ctx.message.text || '').replace(/^\/broadcast\s*/i, '').trim();
  if (!text) return ctx.reply('Usage: /broadcast <message>');
  const users = db.getAllUsers(10000);
  let ok = 0, fail = 0;
  for (const u of users) {
    try { await bot.telegram.sendMessage(u.telegram_id, text); ok++; } catch { fail++; }
    await new Promise(r => setTimeout(r, 40));
  }
  await ctx.reply(`Broadcast done. Sent: ${ok}, failed: ${fail}`);
});

// Admin menu callbacks
bot.action('adm_balance', async (ctx) => {
  if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
  try {
    const yupay = require('./yupay');
    const m = await yupay.me();
    await ctx.answerCbQuery();
    await ctx.reply(`Merchant: ${m.title}\nStatus: ${m.status}\nBalance: $${m.balance_usd}\nID: ${m.merchant_id}`);
  } catch (e) { await ctx.answerCbQuery('Error', { show_alert: true }); await ctx.reply('Error: ' + e.message); }
});
bot.action('adm_orders', async (ctx) => {
  if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
  const rows = db.getAllOrders(20);
  await ctx.answerCbQuery();
  if (!rows.length) return ctx.reply('No orders yet.');
  const lines = rows.map(r => `#${r.id} ${r.sku_name || r.sku_id} — ${r.status} — $${r.price_usd} (user ${r.telegram_user_id})`);
  await ctx.reply(lines.join('\n'));
});
bot.action('adm_stats', async (ctx) => {
  if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
  const users = db.countUsers();
  const orders = db.countOrders();
  const byStatus = db.ordersByStatus();
  const rev = db.revenueUsd();
  const lines = [`👥 Users: ${users}`, `📦 Orders: ${orders}`, `💵 Revenue: $${Number(rev).toFixed(2)}`, '', 'By status:', ...byStatus.map(s => `  ${s.status || 'unknown'}: ${s.c}`)];
  await ctx.answerCbQuery();
  await ctx.reply(lines.join('\n'));
});
bot.action('adm_users', async (ctx) => {
  if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
  const rows = db.getAllUsers(20);
  await ctx.answerCbQuery();
  if (!rows.length) return ctx.reply('No users yet.');
  const lines = rows.map(r => `#${r.telegram_id} ${r.first_name || ''} @${r.username || '-'} (${r.created_at})`);
  await ctx.reply(lines.join('\n'));
});
bot.action('adm_refresh', async (ctx) => {
  if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
  await ctx.answerCbQuery('Use /orderinfo <id>');
  await ctx.reply('Send: /orderinfo <merchant_order_id>');
});
bot.action('adm_broadcast', async (ctx) => {
  if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
  await ctx.answerCbQuery();
  await ctx.reply('Send: /broadcast <your message>');
});

bot.action('open_app', (ctx) => ctx.answerCbQuery('Set PUBLIC_URL in .env to enable the mini app.'));

bot.catch((err, ctx) => {
  console.error('Bot error:', err);
  try { ctx.reply('Something went wrong.'); } catch {}
});

module.exports = bot;

if (require.main === module) {
  bot.launch().then(() => console.log('Bot started (polling)')).catch(e => { console.error(e); process.exit(1); });
  process.once('SIGINT', () => bot.stop('SIGINT'));
  process.once('SIGTERM', () => bot.stop('SIGTERM'));
}