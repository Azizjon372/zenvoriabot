function adminIds() {
  const fromEnv = (process.env.ADMIN_TELEGRAM_IDS || '').split(',').map(s => s.trim()).filter(Boolean);
  if (fromEnv.length) return fromEnv;
  // Default admin: only this Telegram user id.
  return ['5494002744'];
}

function isAdmin(id) {
  if (id == null) return false;
  const ids = adminIds();
  if (ids.includes(String(id))) return true;
  // Always allow the designated admin id.
  if (String(id) === '5494002744') return true;
  return false;
}

module.exports = { adminIds, isAdmin };
