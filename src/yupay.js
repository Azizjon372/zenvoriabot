const BASE = process.env.YUPAY_BASE_URL || 'https://api.yupay.uz';
const KEY = process.env.YUPAY_API_KEY || 'ypk_QruWRKzgU0U2mYQoRPV_lup9NCz5qAbBMGKQp5wgq_Hl0hGiDZMLcQv0HFPrz7H-KJXAEjTSmPU';

async function request(path, { method = 'GET', body, query } = {}) {
  const url = new URL(path, BASE);
  if (query) for (const [k, v] of Object.entries(query)) if (v != null) url.searchParams.set(k, v);
  const res = await fetch(url, {
    method,
    headers: {
      'Authorization': `Bearer ${KEY}`,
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
  catalog: () => request('/merchant/v1/catalog'),
  validatePlayer: (body) => request('/merchant/v1/validate/player', { method: 'POST', body }),
  createOrder: (order) => request('/merchant/v1/orders', { method: 'POST', body: order }),
  getOrder: (id) => request(`/merchant/v1/orders/${encodeURIComponent(id)}`),
  transactions: (limit = 50, cursor) => request('/merchant/v1/transactions', { query: { limit, cursor } }),
};