const fs = require('fs');
const path = require('path');

const BASE = process.env.YUPAY_BASE_URL || 'https://api.yupay.uz';
const LOCAL_CATALOG_PATH = path.join(__dirname, '..', 'catalog.json');

let localCatalogCache = null;
function loadLocalCatalog() {
  if (localCatalogCache) return localCatalogCache;
  const raw = fs.readFileSync(LOCAL_CATALOG_PATH, 'utf8');
  localCatalogCache = JSON.parse(raw);
  return localCatalogCache;
}

function getApiKey() {
  return process.env.YUPAY_API_KEY || '';
}

async function request(reqPath, { method = 'GET', body, query } = {}) {
  const key = getApiKey();
  if (!key) {
    const err = new Error('YUPAY_API_KEY is not configured');
    err.status = 503;
    throw err;
  }
  const url = new URL(reqPath, BASE);
  if (query) {
    for (const [k, v] of Object.entries(query)) {
      if (v != null) url.searchParams.set(k, v);
    }
  }
  const res = await fetch(url, {
    method,
    headers: {
      'Authorization': `Bearer ${key}`,
      'Content-Type': 'application/json',
      'Accept': 'application/json',
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  let data;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (!res.ok) {
    const err = new Error((data && (data.detail || data.title)) || `YUPAY ${res.status}`);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

module.exports = {
  me: () => request('/merchant/v1/me'),
  catalog: async () => {
    if (!getApiKey() && fs.existsSync(LOCAL_CATALOG_PATH)) {
      console.warn('[AI Studio] YUPAY_API_KEY not set — serving bundled catalog.json.');
      return loadLocalCatalog();
    }
    return request('/merchant/v1/catalog');
  },
  validatePlayer: (body) => request('/merchant/v1/validate/player', { method: 'POST', body }),
  createOrder: (order) => request('/merchant/v1/orders', { method: 'POST', body: order }),
  getOrder: (id) => request(`/merchant/v1/orders/${encodeURIComponent(id)}`),
  transactions: (limit = 50, cursor) => request('/merchant/v1/transactions', { query: { limit, cursor } }),
};