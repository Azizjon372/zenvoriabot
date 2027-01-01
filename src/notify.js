const admin = require('./admin');
const db = require('./db');
const { t } = require('./i18n');

const UZS_RATE = 12800;

let userBotRef = null;
let adminBotRef = null;

function registerUserBot(bot) {
  userBotRef = bot;
}

function registerAdminBot(bot) {
  adminBotRef = bot;
}

function getUserBot() {
  return userBotRef;
}

function getAdminBot() {
  return (adminBotRef && adminBotRef.enabled) ? adminBotRef : userBotRef;
}

function fmtUzs(v) {
  return Math.round(Number(v) || 0).toLocaleString('uz-UZ');
}

function fmtUsd(v) {
  return (Number(v) || 0).toFixed(2);
}

function receiptKeyboard(lang, receiptId) {
  return {
    inline_keyboard: [
      [
        { text: t(lang, 'admin_btn_approve'), callback_data: `rcpt_ok:${receiptId}` },
        { text: t(lang, 'admin_btn_reject'), callback_data: `rcpt_no:${receiptId}` },
      ],
    ],
  };
}

async function notifyAdminsNewReceipt({ receipt, photoBuffer, fileId }) {
  const targetBot = getAdminBot();
  if (!targetBot || !targetBot.enabled) {
    console.warn('[notify] No bot configured to deliver receipt #' + receipt.id);
    return { delivered: 0, failed: 0 };
  }
  const ids = admin.adminIds();
  let delivered = 0;
  let failed = 0;
  for (const aid of ids) {
    const lang = db.getUserLang(aid);
    const caption = t(lang, 'admin_receipt_caption', {
      id: receipt.id,
      user_name: receipt.user_name || 'User',
      user_id: receipt.telegram_user_id,
      uzs: fmtUzs(receipt.amount_uzs),
      usd: fmtUsd(receipt.amount_usd),
    });
    const extra = {
      caption,
      reply_markup: receiptKeyboard(lang, receipt.id),
    };
    try {
      if (photoBuffer) {
        await targetBot.telegram.sendPhoto(Number(aid), { source: photoBuffer }, extra);
      } else if (fileId && targetBot === userBotRef) {
        // file_id is only valid for the same bot token that received the photo
        await targetBot.telegram.sendPhoto(Number(aid), fileId, extra);
      } else {
        await targetBot.telegram.sendMessage(Number(aid), caption, { reply_markup: receiptKeyboard(lang, receipt.id) });
      }
      delivered++;
    } catch (e) {
      console.error(`[notify] Failed to send receipt #${receipt.id} to admin ${aid}:`, e.message);
      failed++;
    }
  }
  return { delivered, failed };
}

const USERNAME_RE = /^[A-Za-z][A-Za-z0-9_]{4,31}$/;

async function notifyAdminsTopupRequest({ receipt, username }) {
  const targetBot = getAdminBot();
  if (!targetBot || !targetBot.enabled) {
    console.warn('[notify] No bot configured to deliver top-up request #' + receipt.id);
    return { delivered: 0, failed: 0 };
  }
  const cleanUser = String(username || '').trim().replace(/^@+/, '');
  const validUser = USERNAME_RE.test(cleanUser) ? cleanUser : '';
  const ids = admin.adminIds();
  let delivered = 0;
  let failed = 0;
  for (const aid of ids) {
    const lang = db.getUserLang(aid);
    const caption = t(lang, 'admin_topup_req_caption', {
      id: receipt.id,
      user_name: receipt.user_name || 'User',
      user_handle: validUser ? `(@${validUser})` : '',
      user_id: receipt.telegram_user_id,
      uzs: fmtUzs(receipt.amount_uzs),
      usd: fmtUsd(receipt.amount_usd),
    });
    const rows = [
      [
        { text: t(lang, 'admin_btn_approve'), callback_data: `rcpt_ok:${receipt.id}` },
        { text: t(lang, 'admin_btn_reject'), callback_data: `rcpt_no:${receipt.id}` },
      ],
    ];
    if (validUser) {
      rows.push([{ text: t(lang, 'admin_btn_msg_user'), url: `https://t.me/${validUser}` }]);
    }
    try {
      await targetBot.telegram.sendMessage(Number(aid), caption, {
        reply_markup: { inline_keyboard: rows },
      });
      delivered++;
    } catch (e) {
      console.error(`[notify] Failed to send top-up request #${receipt.id} to admin ${aid}:`, e.message);
      failed++;
    }
  }
  return { delivered, failed };
}

async function notifyAdminsChatMessage({ message, username }) {
  const targetBot = getAdminBot();
  if (!targetBot || !targetBot.enabled) {
    console.warn('[notify] No bot configured to deliver chat message #' + message.id);
    return { delivered: 0, failed: 0 };
  }
  const cleanUser = String(username || message.username || '').trim().replace(/^@+/, '');
  const validUser = USERNAME_RE.test(cleanUser) ? cleanUser : '';
  const ids = admin.adminIds();
  let delivered = 0;
  let failed = 0;
  for (const aid of ids) {
    const lang = db.getUserLang(aid);
    const caption = t(lang, 'admin_chat_msg', {
      id: message.id,
      user_name: message.user_name || 'User',
      user_handle: validUser ? `(@${validUser})` : '',
      user_id: message.telegram_user_id,
      text: message.text || '',
    });
    const rows = [
      [{ text: t(lang, 'admin_btn_reply'), callback_data: `chat_reply:${message.telegram_user_id}` }],
    ];
    if (validUser) {
      rows.push([{ text: t(lang, 'admin_btn_msg_user'), url: `https://t.me/${validUser}` }]);
    }
    try {
      await targetBot.telegram.sendMessage(Number(aid), caption, {
        reply_markup: { inline_keyboard: rows },
      });
      delivered++;
    } catch (e) {
      console.error(`[notify] Failed to send chat message #${message.id} to admin ${aid}:`, e.message);
      failed++;
    }
  }
  return { delivered, failed };
}

async function notifyUser(telegramId, text) {
  const bot = getUserBot();
  if (!bot || !bot.enabled) return false;
  try {
    await bot.telegram.sendMessage(Number(telegramId), text);
    return true;
  } catch (e) {
    console.error(`[notify] Failed to message user ${telegramId}:`, e.message);
    return false;
  }
}

module.exports = {
  UZS_RATE,
  fmtUzs,
  fmtUsd,
  registerUserBot,
  registerAdminBot,
  getUserBot,
  getAdminBot,
  receiptKeyboard,
  notifyAdminsNewReceipt,
  notifyAdminsTopupRequest,
  notifyAdminsChatMessage,
  notifyUser,
};
