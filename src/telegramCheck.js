const yupay = require('./yupay');

const USERNAME_RE = /^[A-Za-z][A-Za-z0-9_]{4,31}$/;

function decodeHtml(str) {
  return String(str || '')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&#x27;/g, "'");
}

function cleanUsername(raw) {
  return String(raw || '').trim().replace(/^@+/, '');
}

async function fetchTelegramProfile(username) {
  if (!USERNAME_RE.test(username)) {
    return { status: 'invalid', reason: 'invalid_username_format', username };
  }
  const url = `https://t.me/${encodeURIComponent(username)}`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 8000);
  try {
    const res = await fetch(url, {
      method: 'GET',
      redirect: 'follow',
      headers: {
        'User-Agent': 'Mozilla/5.0 (compatible; ZenvoriaBot/1.0)',
        'Accept': 'text/html',
      },
      signal: controller.signal,
    });
    if (!res.ok) {
      return { status: 'error', reason: `telegram_http_${res.status}`, username };
    }
    const html = await res.text();

    // Real Telegram public profile page exposes tgme_page_title only for existing users/channels/bots.
    const titleMatch = html.match(/<div class="tgme_page_title"[^>]*>\s*<span dir="auto">([\s\S]*?)<\/span>/i)
      || html.match(/<div class="tgme_page_title"[^>]*>([\s\S]*?)<\/div>/i);
    const extraMatch = html.match(/<div class="tgme_page_extra"[^>]*>([\s\S]*?)<\/div>/i);

    if (titleMatch) {
      const name = decodeHtml(titleMatch[1].replace(/<[^>]+>/g, '').trim());
      const extra = extraMatch ? decodeHtml(extraMatch[1].replace(/<[^>]+>/g, '').trim()) : '';
      // Reject groups/channels if extra indicates subscribers/members rather than a user @handle
      const isChannelOrGroup = /\b(subscriber|subscribers|member|members|подписчик|участник)\b/i.test(extra);
      if (isChannelOrGroup) {
        return {
          status: 'invalid',
          reason: 'not_a_user_account',
          username,
          name,
          extra,
        };
      }
      return {
        status: 'valid',
        username,
        name: name || `@${username}`,
        extra,
        source: 'telegram',
      };
    }

    // No tgme_page_title -> username does not exist (or has no public profile)
    return {
      status: 'invalid',
      reason: 'not_found',
      username,
    };
  } catch (e) {
    return { status: 'error', reason: e.name === 'AbortError' ? 'timeout' : e.message, username };
  } finally {
    clearTimeout(timer);
  }
}

async function verifyTelegramRecipient(brandSlug, rawUsername) {
  const username = cleanUsername(rawUsername);
  if (!USERNAME_RE.test(username)) {
    return { status: 'invalid', reason: 'invalid_username_format', username };
  }

  // Try real YuPay validation first when API key is configured
  if (process.env.YUPAY_API_KEY) {
    try {
      const r = await yupay.validatePlayer({ brand: brandSlug, username: `@${username}` });
      if (r && (r.status === 'valid' || r.status === 'invalid')) {
        return { ...r, username, source: 'yupay' };
      }
    } catch (e) {
      // Fall through to real Telegram profile verification
      console.warn('[validate] YuPay check failed, falling back to t.me check:', e.message);
    }
  }

  return fetchTelegramProfile(username);
}

function isTelegramBrand(brandSlug) {
  const s = String(brandSlug || '').toLowerCase();
  return s === 'telegram-premium' || s === 'telegram-stars' || s.startsWith('telegram');
}

module.exports = { cleanUsername, isTelegramBrand, verifyTelegramRecipient, fetchTelegramProfile, USERNAME_RE };
