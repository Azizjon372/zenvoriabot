const tg = window.Telegram?.WebApp;
if (tg) { tg.ready(); tg.expand(); tg.enableClosingConfirmation?.(); }

const API = '/api';
const state = {
  user: null,
  initData: tg?.initData || '',
  route: 'home',
  catalog: null,
  brands: [],
  orders: [],
  isAdmin: false,
};

// ---------- API helpers ----------
async function api(path, opts = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (state.initData) headers['X-Telegram-Init-Data'] = state.initData;
  const res = await fetch(API + path, { ...opts, headers: { ...headers, ...(opts.headers || {}) } });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);
  return data;
}

// ---------- Utils ----------
const UZS_RATE = 12800;
function money(v) { return Math.round(Number(v) * UZS_RATE).toLocaleString('uz-UZ') + " so'm"; }
function esc(s) { return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function toast(msg, ms = 2600) {
  const t = document.getElementById('toast');
  t.textContent = msg; t.hidden = false;
  clearTimeout(t._t); t._t = setTimeout(() => t.hidden = true, ms);
}
function openModal(html) {
  document.getElementById('modal-body').innerHTML = html;
  document.getElementById('modal').hidden = false;
  document.body.style.overflow = 'hidden';
}
function closeModal() {
  document.getElementById('modal').hidden = true;
  document.body.style.overflow = '';
}
document.addEventListener('click', (e) => {
  if (e.target.matches('[data-close]')) closeModal();
});

// ---------- Routing ----------
function setRoute(route) {
  state.route = route;
  document.querySelectorAll('.navbtn').forEach(b => b.classList.toggle('active', b.dataset.route === route));
  render();
}
document.querySelectorAll('.navbtn').forEach(b => b.addEventListener('click', () => setRoute(b.dataset.route)));

function render() {
  const v = document.getElementById('view');
  v.innerHTML = '<div class="spinner"></div>';
  switch (state.route) {
    case 'home': renderHome(v); break;
    case 'catalog': renderCatalog(v); break;
    case 'orders': renderOrders(v); break;
    case 'profile': renderProfile(v); break;
    case 'admin': renderAdmin(v); break;
  }
}

// ---------- Home ----------
async function renderHome(v) {
  if (!state.catalog) {
    try { state.catalog = await api('/catalog'); }
    catch (e) { v.innerHTML = `<div class="empty"><div class="emoji">⚠️</div><p>${esc(e.message)}</p></div>`; return; }
  }
  const cats = state.catalog.categories || [];
  const popular = (state.catalog.brands || []).slice(0, 8);
  v.innerHTML = `
    <div class="hero">
      <h1>Top up your game in seconds ⚡</h1>
      <p>PUBG, Free Fire, Mobile Legends, Steam, Telegram Stars & more.</p>
      <button class="cta" onclick="setRoute('catalog')">Browse catalog →</button>
    </div>
    <div class="section">
      <div class="admin-card" style="text-align:center">
        <div class="admin-card-head" style="justify-content:center">
          <div class="admin-card-title">💳 Hamyon (Wallet)</div>
        </div>
        <div id="home-balance" style="font-size:28px;font-weight:800;color:var(--accent2);margin:6px 0 12px">$0.00</div>
        <button class="btn btn-primary" id="btn-topup">Hisobni to'ldirish</button>
      </div>
    </div>
    <div class="section">
      <div class="section-head"><div class="section-title">Categories</div></div>
      <div class="cat-row">
        <div class="cat-chip active" data-cat=""><span class="dot"></span>All</div>
        ${cats.map(c => `<div class="cat-chip" data-cat="${esc(c)}"><span class="dot"></span>${esc(c === 'top-ups' ? 'Top-Ups' : c === 'gift-cards' ? 'Gift Cards' : c)}</div>`).join('')}
      </div>
    </div>
    <div class="section">
      <div class="section-head"><div class="section-title">Popular</div><button class="section-link" onclick="setRoute('catalog')">See all</button></div>
      <div class="brand-grid" id="popular-grid"></div>
    </div>
  `;
  const grid = document.getElementById('popular-grid');
  grid.innerHTML = popular.map(brandCard).join('');
  grid.querySelectorAll('.brand-card').forEach(el => el.addEventListener('click', () => openBrand(el.dataset.slug)));
  v.querySelectorAll('.cat-chip').forEach(c => c.addEventListener('click', () => {
    const cat = c.dataset.cat;
    v.querySelectorAll('.cat-chip').forEach(x => x.classList.remove('active'));
    c.classList.add('active');
    const filtered = cat ? state.catalog.brands.filter(b => b.category_slug === cat) : state.catalog.brands;
    grid.innerHTML = filtered.slice(0, 8).map(brandCard).join('');
    grid.querySelectorAll('.brand-card').forEach(el => el.addEventListener('click', () => openBrand(el.dataset.slug)));
  }));
  // wallet balance on home
  (async () => {
    try {
      const b = await api('/balance');
      const el = document.getElementById('home-balance');
      if (el) el.textContent = money(b.balance_usd);
    } catch {}
  })();
  const topupBtn = document.getElementById('btn-topup');
  if (topupBtn) topupBtn.addEventListener('click', openTopup);
}

function brandCard(b) {
  return `<div class="brand-card" data-slug="${esc(b.slug)}">
    <div class="brand-logo">${b.logo_url ? `<img src="${esc(b.logo_url)}" alt="" loading="lazy" onerror="this.style.display='none'">` : '🎮'}</div>
    <div>
      <div class="brand-name">${esc(b.name)}</div>
      <div class="brand-meta">${esc(b.category_name)} · ${b.product_count} product${b.product_count>1?'s':''}</div>
    </div>
  </div>`;
}

// ---------- Catalog ----------
async function renderCatalog(v) {
  if (!state.catalog) {
    try { state.catalog = await api('/catalog'); }
    catch (e) { v.innerHTML = `<div class="empty"><div class="emoji">⚠️</div><p>${esc(e.message)}</p></div>`; return; }
  }
  const cats = state.catalog.categories || [];
  v.innerHTML = `
    <div class="searchbar">
      <span>🔍</span>
      <input id="search" placeholder="Search games, cards..." />
    </div>
    <div class="cat-row" id="cat-row">
      <div class="cat-chip active" data-cat="">All</div>
      ${cats.map(c => `<div class="cat-chip" data-cat="${esc(c)}">${esc(c === 'top-ups' ? 'Top-Ups' : c === 'gift-cards' ? 'Gift Cards' : c)}</div>`).join('')}
    </div>
    <div class="brand-grid" id="catalog-grid" style="margin-top:14px"></div>
    <div id="catalog-empty" class="empty" hidden><div class="emoji">🔍</div><p>No results</p></div>
  `;
  const grid = document.getElementById('catalog-grid');
  function draw(list) {
    if (!list.length) { grid.innerHTML = ''; document.getElementById('catalog-empty').hidden = false; return; }
    document.getElementById('catalog-empty').hidden = true;
    grid.innerHTML = list.map(brandCard).join('');
    grid.querySelectorAll('.brand-card').forEach(el => el.addEventListener('click', () => openBrand(el.dataset.slug)));
  }
  draw(state.catalog.brands);
  let currentCat = '';
  function filter() {
    const q = document.getElementById('search').value.toLowerCase().trim();
    let list = state.catalog.brands;
    if (currentCat) list = list.filter(b => b.category_slug === currentCat);
    if (q) list = list.filter(b => (b.name + ' ' + b.slug + ' ' + b.category_name).toLowerCase().includes(q));
    draw(list);
  }
  document.getElementById('search').addEventListener('input', filter);
  document.getElementById('cat-row').addEventListener('click', (e) => {
    const chip = e.target.closest('.cat-chip');
    if (!chip) return;
    currentCat = chip.dataset.cat;
    document.querySelectorAll('#cat-row .cat-chip').forEach(x => x.classList.remove('active'));
    chip.classList.add('active');
    filter();
  });
}

// ---------- Brand detail ----------
async function openBrand(slug) {
  openModal('<div class="spinner"></div>');
  try {
    const brand = await api('/brand/' + encodeURIComponent(slug));
    const hero = brand.hero_image_url ? `<div class="brand-hero"><img src="${esc(brand.hero_image_url)}" alt="" onerror="this.parentElement.style.display='none'"></div>` : '';
    const productsHtml = brand.products.map(p => {
      const skus = p.skus.map(s => {
        const hasPrice = !!s.has_override;
        const price = hasPrice
          ? (s.kind === 'fixed' ? money(s.price_usd) : (s.kind === 'unit' ? `${money(s.unit_price_usd)}/unit` : 'Amount'))
          : 'Narx belgilanmagan';
        const retail = s.retail_price_usd ? `<span class="sku-retail">${money(s.retail_price_usd)}</span>` : '';
        return `<div class="sku" data-sku='${esc(JSON.stringify({sku:s,product:p,brand}))}'>
          <div>
            <div class="sku-name">${esc(s.name)}</div>
            ${s.kind !== 'fixed' ? `<div class="sku-meta" style="font-size:11px;color:var(--muted)">${s.kind === 'unit' ? `min ${s.min_qty} max ${s.max_qty}` : `min $${s.min_amount_usd} max $${s.max_amount_usd}`}</div>` : ''}
          </div>
          <div><span class="sku-price">${price}</span>${retail}</div>
        </div>`;
      }).join('');
      return `<div class="product">
        <div class="product-head">
          <div class="product-img">${p.skus[0]?.image_url ? `<img src="${esc(p.skus[0].image_url)}" alt="">` : '🎮'}</div>
          <div><div class="product-title">${esc(p.name)}</div><div class="product-sub">${esc(p.kind.replace('_',' '))}</div></div>
        </div>
        <div class="sku-list">${skus}</div>
      </div>`;
    }).join('');
    openModal(`
      ${hero}
      <div style="display:flex;align-items:center;gap:12px;margin-bottom:14px">
        <div class="product-img" style="width:48px;height:48px">${brand.logo_url ? `<img src="${esc(brand.logo_url)}" alt="">` : '🎮'}</div>
        <div><div class="product-title" style="font-size:18px">${esc(brand.name)}</div><div class="product-sub">${esc(brand.category_name)}${brand.region ? ' · ' + esc(brand.region) : ''}</div></div>
      </div>
      ${productsHtml || '<div class="empty"><p>No products available</p></div>'}
    `);
    document.querySelectorAll('#modal-body .sku').forEach(el => {
      el.addEventListener('click', () => {
        const d = JSON.parse(el.dataset.sku);
        openOrder(d.brand, d.product, d.sku);
      });
    });
  } catch (e) {
    openModal(`<div class="empty"><div class="emoji">⚠️</div><p>${esc(e.message)}</p></div>`);
  }
}

// ---------- Order flow ----------
function openOrder(brand, product, sku) {
  const fields = product.required_fields || [];
  const fieldsHtml = fields.map(f => {
    const ph = f.placeholder?.en || f.placeholder?.uz || '';
    const label = f.label?.en || f.label?.uz || f.key;
    return `<div class="field">
      <label>${esc(label)}${f.required ? ' *' : ''}</label>
      <input name="${esc(f.key)}" placeholder="${esc(ph)}" ${f.pattern ? `pattern="${esc(f.pattern)}"` : ''} ${f.required ? 'required' : ''} />
    </div>`;
  }).join('');

  let amountField = '';
  if (sku.kind === 'unit') {
    amountField = `<div class="field"><label>Quantity (${sku.min_qty}–${sku.max_qty})</label><input name="quantity" type="number" min="${sku.min_qty}" max="${sku.max_qty}" value="${sku.min_qty || 1}" required /></div>`;
  } else if (sku.kind === 'amount') {
    amountField = `<div class="field"><label>Amount (USD, ${sku.min_amount_usd}–${sku.max_amount_usd})</label><input name="amount_usd" type="number" step="0.01" min="${sku.min_amount_usd}" max="${sku.max_amount_usd}" value="${sku.min_amount_usd}" required /></div>`;
  }

  const hasPrice = !!sku.has_override;
  const expectedPrice = hasPrice ? (sku.kind === 'fixed' ? sku.price_usd
    : sku.kind === 'unit' ? (Number(sku.unit_price_usd) * (sku.min_qty || 1)).toFixed(2)
    : (Number(sku.unit_price_usd) * Number(sku.min_amount_usd)).toFixed(2)) : null;

  openModal(`
    <div class="product-title" style="font-size:18px;margin-bottom:4px">${esc(sku.name)}</div>
    <div class="product-sub" style="margin-bottom:14px">${esc(brand.name)} · ${esc(product.name)}</div>
    <div class="field"><label>Price</label><input value="${hasPrice ? money(expectedPrice) : 'Narx belgilanmagan'}" disabled /></div>
    ${fieldsHtml}
    ${amountField}
    <div id="validate-box"></div>
    <div style="display:flex;gap:10px;margin-top:6px">
      ${fields.length ? '<button class="btn btn-secondary" id="btn-validate">Check ID</button>' : ''}
      <button class="btn btn-primary" id="btn-order" ${hasPrice ? '' : 'disabled'}>${hasPrice ? 'Order now' : 'Narx belgilanmagan'}</button>
    </div>
  `);

  const modalBody = document.getElementById('modal-body');
  // validate
  const btnValidate = modalBody.querySelector('#btn-validate');
  if (btnValidate) {
    btnValidate.addEventListener('click', async () => {
      const fd = collectFields(modalBody, fields);
      if (!fd.player_id && fields.find(f=>f.key==='player_id')) { toast('Enter player ID'); return; }
      btnValidate.disabled = true; btnValidate.textContent = 'Checking...';
      try {
        const r = await api('/validate', { method: 'POST', body: JSON.stringify({ brand: brand.slug, ...fd }) });
        const box = document.getElementById('validate-box');
        const name = r.name ? ` — ${esc(r.name)}` : '';
        const cls = r.status;
        let msg = '';
        if (r.status === 'valid') msg = `✅ Valid${name}`;
        else if (r.status === 'invalid') msg = `❌ Invalid${r.reason ? ' (' + r.reason + ')' : ''}`;
        else if (r.status === 'error') msg = '⚠️ Could not check (retry or order anyway)';
        else if (r.status === 'unsupported') msg = 'ℹ️ This game has no ID check';
        box.innerHTML = `<div class="validate-result ${cls}">${msg}</div>`;
        if (r.suggested_brands?.length) box.innerHTML += `<div class="validate-result error">Try: ${r.suggested_brands.join(', ')}</div>`;
      } catch (e) { toast(e.message); }
      finally { btnValidate.disabled = false; btnValidate.textContent = 'Check ID'; }
    });
  }

  modalBody.querySelector('#btn-order').addEventListener('click', async () => {
    const fd = collectFields(modalBody, fields);
    // validate required
    for (const f of fields) if (f.required && !fd[f.key]) { toast(`Enter ${f.label?.en || f.key}`); return; }
    const body = {
      sku_id: sku.sku_id,
      brand_slug: brand.slug,
      product_name: product.name,
      sku_name: sku.name,
      expected_price: Number(expectedPrice),
      fulfillment_data: fd,
    };
    const qInput = modalBody.querySelector('input[name="quantity"]');
    const aInput = modalBody.querySelector('input[name="amount_usd"]');
    if (qInput) body.quantity = Number(qInput.value);
    if (aInput) body.amount_usd = Number(aInput.value);
    // recompute expected price for unit/amount
    if (sku.kind === 'unit' && qInput) body.expected_price = Number((Number(sku.unit_price_usd) * Number(qInput.value)).toFixed(2));
    if (sku.kind === 'amount' && aInput) body.expected_price = Number((Number(sku.unit_price_usd) * Number(aInput.value)).toFixed(2));

    const btn = modalBody.querySelector('#btn-order');
    btn.disabled = true; btn.textContent = 'Placing order...';
    try {
      const r = await api('/order', { method: 'POST', body: JSON.stringify(body) });
      closeModal();
      toast('Order placed! 🎉');
      state.orders = [];
      if (state.route === 'orders') renderOrders(document.getElementById('view'));
      // show result modal
      openModal(`
        <div style="text-align:center;padding:10px 0">
          <div style="font-size:48px;margin-bottom:8px">🎉</div>
          <div class="product-title" style="font-size:18px">Order placed</div>
          <div class="product-sub" style="margin:8px 0 14px">Status: ${esc(r.status)} · $${esc(r.price_usd)}</div>
          <div class="order-meta">Order ID: ${esc(r.merchant_order_id)}</div>
          <button class="btn btn-primary" style="margin-top:14px" onclick="closeModal();setRoute('orders')">View orders</button>
        </div>
      `);
    } catch (e) {
      toast(e.message);
    } finally {
      btn.disabled = false; btn.textContent = 'Order now';
    }
  });
}

function collectFields(root, fields) {
  const fd = {};
  fields.forEach(f => {
    const el = root.querySelector(`[name="${f.key}"]`);
    if (el) fd[f.key] = el.value.trim();
  });
  return fd;
}

// ---------- Orders ----------
async function renderOrders(v) {
  const user = state.user;
  if (!user) {
    // try fetch anyway (dev)
  }
  v.innerHTML = '<div class="spinner"></div>';
  try {
    const rows = await api('/orders');
    state.orders = rows;
    if (!rows.length) {
      v.innerHTML = `<div class="empty"><div class="emoji">📦</div><p>No orders yet.<br>Buy something from the catalog!</p></div>`;
      return;
    }
    v.innerHTML = rows.map(orderCard).join('');
    v.querySelectorAll('.order-card').forEach(card => {
      card.addEventListener('click', async () => {
        const id = card.dataset.id;
        try {
          const r = await api('/order/' + encodeURIComponent(id));
          showOrderDetail(r);
        } catch (e) { toast(e.message); }
      });
    });
  } catch (e) {
    v.innerHTML = `<div class="empty"><div class="emoji">⚠️</div><p>${esc(e.message)}</p><p style="font-size:11px;margin-top:8px">Open this app from Telegram to see your orders.</p></div>`;
  }
}

function orderCard(r) {
  const status = r.status || 'paid';
  const cls = status === 'delivered' ? 'status-delivered' : (status.includes('fail') ? 'status-failed' : 'status-paid');
  const delivery = r.delivery || (r.delivery_json ? JSON.parse(r.delivery_json) : null);
  let codeHtml = '';
  if (delivery && delivery.code) codeHtml = `<div class="order-code">Code: ${esc(delivery.code)}</div>`;
  else if (delivery && delivery.url) codeHtml = `<div class="order-code"><a href="${esc(delivery.url)}" target="_blank" style="color:var(--accent2)">Open delivery link</a></div>`;
  return `<div class="order-card" data-id="${esc(r.merchant_order_id)}">
    <div class="order-head">
      <div class="order-title">${esc(r.sku_name || r.sku_id)}</div>
      <div class="order-status ${cls}">${esc(status)}</div>
    </div>
    <div class="order-meta">${esc(r.product_name || '')} · ${money(r.price_usd)} · ${new Date(r.created_at).toLocaleString()}</div>
    ${r.failure_reason ? `<div class="order-meta" style="color:var(--bad);margin-top:4px">⚠️ ${esc(r.failure_reason)}</div>` : ''}
    ${codeHtml}
  </div>`;
}

function showOrderDetail(r) {
  const delivery = r.delivery;
  let codeHtml = '';
  if (delivery?.code) codeHtml = `<div class="order-code">Code: ${esc(delivery.code)}</div>`;
  else if (delivery?.url) codeHtml = `<div class="order-code"><a href="${esc(delivery.url)}" target="_blank" style="color:var(--accent2)">Open delivery link</a></div>`;
  openModal(`
    <div class="product-title" style="font-size:18px;margin-bottom:8px">${esc(r.sku_id)}</div>
    <div class="order-meta">Status: <b>${esc(r.status)}</b></div>
    <div class="order-meta">Price: ${money(r.price_usd)}</div>
    <div class="order-meta">Created: ${new Date(r.created_at).toLocaleString()}</div>
    ${r.delivered_at ? `<div class="order-meta">Delivered: ${new Date(r.delivered_at).toLocaleString()}</div>` : ''}
    ${r.failure_reason ? `<div class="order-meta" style="color:var(--bad)">Reason: ${esc(r.failure_reason)}</div>` : ''}
    ${codeHtml}
    <button class="btn btn-secondary" style="margin-top:14px" onclick="closeModal()">Close</button>
  `);
}

// ---------- Admin ----------
async function renderAdmin(v) {
  if (!state.isAdmin) {
    v.innerHTML = `<div class="empty"><div class="emoji">🔒</div><p>Admin access required.</p></div>`;
    return;
  }
  v.innerHTML = '<div class="spinner"></div>';
  try {
    const [stats, users, orders, products] = await Promise.all([
      api('/admin/stats'),
      api('/admin/users'),
      api('/admin/orders'),
      api('/admin/products'),
    ]);
    const byStatus = (stats.by_status || []).map(s => `${esc(s.status || 'unknown')}: ${s.c}`).join(' · ');
    v.innerHTML = `
      <div class="admin-hero">
        <h2>🛠 Admin Panel</h2>
        <p>Manage users, balances, prices and orders</p>
      </div>
      <div class="stat-grid">
        <div class="stat-card"><div class="stat-label">👥 Users</div><div class="stat-value">${stats.users}</div></div>
        <div class="stat-card"><div class="stat-label">📦 Orders</div><div class="stat-value">${stats.orders}</div></div>
        <div class="stat-card"><div class="stat-label">💵 Revenue</div><div class="stat-value">${money(stats.revenue_usd)}</div></div>
        <div class="stat-card"><div class="stat-label">📊 Status</div><div class="stat-sub">${byStatus || '—'}</div></div>
      </div>
      <div class="admin-card">
        <div class="admin-card-head"><div class="admin-card-title">💰 Top up balance</div><span class="admin-badge">by Telegram ID</span></div>
        <div class="field"><label>Telegram ID</label><input class="admin-input" id="bal-tid" type="number" placeholder="5494002744" /></div>
        <div class="field"><label>Amount (USD)</label><input class="admin-input" id="bal-amt" type="number" step="0.01" placeholder="10" /></div>
        <button class="admin-btn admin-btn-primary" id="bal-btn" style="width:100%">Add balance</button>
      </div>
      <div class="admin-card">
        <div class="admin-card-head"><div class="admin-card-title">🏷 Product prices</div><span class="admin-badge">editable</span></div>
        <div id="prod-list" class="admin-list"></div>
      </div>
      <div class="admin-card">
        <div class="admin-card-head"><div class="admin-card-title">👥 Recent users</div></div>
        <div class="admin-list">
          ${(users || []).slice(0, 15).map(u => `<div class="admin-item"><span>#${esc(u.telegram_id)} ${esc(u.first_name || '')}</span><span class="meta">@${esc(u.username || '-')}</span></div>`).join('') || '<div class="empty">No users</div>'}
        </div>
      </div>
      <div class="admin-card">
        <div class="admin-card-head"><div class="admin-card-title">📦 Recent orders</div></div>
        ${(orders || []).slice(0, 20).map(orderCard).join('') || '<div class="empty"><p>No orders</p></div>'}
      </div>
    `;
    // balance topup handler
    const balBtn = v.querySelector('#bal-btn');
    if (balBtn) {
      balBtn.addEventListener('click', async () => {
        const tid = Number(v.querySelector('#bal-tid').value);
        const amt = Number(v.querySelector('#bal-amt').value);
        if (!tid || !isFinite(amt)) { toast('Enter telegram id and amount'); return; }
        balBtn.disabled = true;
        try {
          const r = await api('/admin/balance/add', { method: 'POST', body: JSON.stringify({ telegram_id: tid, amount: amt }) });
          toast(`Balance updated: $${Number(r.balance_usd).toFixed(2)}`);
        } catch (e) { toast(e.message); }
        finally { balBtn.disabled = false; }
      });
    }
    // products price editor
    const prodList = v.querySelector('#prod-list');
    if (prodList) {
      prodList.innerHTML = (products || []).map(p => {
        const val = p.sku_kind === 'unit' || p.sku_kind === 'amount' ? (p.unit_price_usd || '') : (p.price_usd || '');
        const label = p.sku_kind === 'unit' || p.sku_kind === 'amount' ? 'Unit price (USD)' : 'Price (USD)';
        return `<div class="admin-item" style="flex-direction:column;align-items:stretch;gap:8px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
            <span style="font-weight:600">${esc(p.brand_name)} · ${esc(p.product_name)}</span>
            ${p.has_override ? '<span class="admin-badge">edited</span>' : ''}
          </div>
          <div style="font-size:11px;color:var(--muted)">${esc(p.sku_name)} · ${esc(p.sku_kind)}</div>
          <div class="admin-row">
            <input class="admin-input" type="number" step="0.000001" data-sku="${esc(p.sku_id)}" data-kind="${esc(p.sku_kind)}" value="${esc(val)}" placeholder="${label}" />
            <button class="admin-btn admin-btn-primary" data-save="${esc(p.sku_id)}">Save</button>
          </div>
        </div>`;
      }).join('');
      prodList.querySelectorAll('[data-save]').forEach(btn => {
        btn.addEventListener('click', async () => {
          const skuId = btn.dataset.save;
          const input = prodList.querySelector(`input[data-sku="${skuId}"]`);
          const kind = input.dataset.kind;
          const v = input.value;
          const body = { sku_id: skuId };
          if (kind === 'unit' || kind === 'amount') body.unit_price_usd = Number(v);
          else body.price_usd = Number(v);
          btn.disabled = true;
          try {
            await api('/admin/product/price', { method: 'POST', body: JSON.stringify(body) });
            toast('Price saved');
          } catch (e) { toast(e.message); }
          finally { btn.disabled = false; }
        });
      });
    }
    v.querySelectorAll('.order-card').forEach(card => {
      card.addEventListener('click', async () => {
        const id = card.dataset.id;
        try {
          const r = await api('/admin/order/' + encodeURIComponent(id) + '/refresh', { method: 'POST' });
          showOrderDetail(r);
        } catch (e) { toast(e.message); }
      });
    });
  } catch (e) {
    v.innerHTML = `<div class="empty"><div class="emoji">⚠️</div><p>${esc(e.message)}</p></div>`;
  }
}

// ---------- Top up ----------
function openTopup() {
  openModal(`
    <div class="product-title" style="font-size:18px;margin-bottom:4px">Hisobni to'ldirish</div>
    <div class="product-sub" style="margin-bottom:14px">Karta orqali to'lov</div>
    <div class="field"><label>Summa (so'm)</label><input id="topup-amount" type="number" step="1000" min="1000" placeholder="10000" /></div>
    <button class="btn btn-primary" id="topup-pay">To'lash</button>
    <div id="topup-result" style="margin-top:12px"></div>
  `);
  const btn = document.getElementById('topup-pay');
  if (btn) {
    btn.addEventListener('click', () => {
      const amt = Number(document.getElementById('topup-amount').value);
      if (!isFinite(amt) || amt <= 0) { toast('Summa kiriting'); return; }
      const res = document.getElementById('topup-result');
      if (res) res.innerHTML = `
        <div class="order-code">
          Summa: ${Number(amt).toLocaleString('uz-UZ')} so'm<br/>
          Karta: 9860170130162846<br/>
          Ism: Azizjon Ravshanov
        </div>
        <p style="font-size:12px;color:var(--muted);margin-top:8px">To'lov qilgach chek rasmini yuklang.</p>
        <div style="margin-top:10px">
          <input type="file" id="topup-file" accept="image/*" />
          <div id="topup-preview"></div>
          <button class="btn btn-secondary" id="topup-upload" style="margin-top:8px">Rasm yuklash</button>
        </div>
      `;
      const fileInput = document.getElementById('topup-file');
      const preview = document.getElementById('topup-preview');
      if (fileInput && preview) {
        fileInput.addEventListener('change', () => {
          const f = fileInput.files && fileInput.files[0];
          if (!f) return;
          if (f.size > 2 * 1024 * 1024) { toast('Rasm 2MB dan kichik bo\'lsin'); fileInput.value = ''; return; }
          const reader = new FileReader();
          reader.onload = () => { preview.innerHTML = `<img src="${reader.result}" style="max-width:100%;border-radius:12px;margin-top:8px" />`; preview.dataset.base64 = reader.result; };
          reader.readAsDataURL(f);
        });
      }
      const uploadBtn = document.getElementById('topup-upload');
      if (uploadBtn) {
        uploadBtn.addEventListener('click', async () => {
          const base64 = preview ? preview.dataset.base64 : '';
          if (!base64) { toast('Rasm tanlang'); return; }
          uploadBtn.disabled = true; uploadBtn.textContent = 'Yuklanmoqda...';
          try {
            await api('/topup/receipt', { method: 'POST', body: JSON.stringify({ amount: amt, image_base64: base64 }) });
            toast('Rasm yuborildi ✅');
          } catch (e) { toast(e.message); }
          finally { uploadBtn.disabled = false; uploadBtn.textContent = 'Rasm yuklash'; }
        });
      }
    });
  }
}

// ---------- Profile ----------
async function renderProfile(v) {
  const u = state.user;
  const avatar = u?.photo_url ? `<img src="${esc(u.photo_url)}" alt="">` : (u?.first_name?.[0] || 'U');
  v.innerHTML = `
    <div class="profile-card">
      <div class="profile-avatar">${avatar}</div>
      <div class="profile-name">${esc(u?.first_name || 'Guest')}${u?.last_name ? ' ' + esc(u.last_name) : ''}</div>
      <div class="profile-username">${u?.username ? '@' + esc(u.username) : ''}</div>
      <div class="profile-meta">
        <div class="profile-row"><span class="label">Telegram ID</span><span class="value">${esc(u?.id ?? '-')}</span></div>
        <div class="profile-row"><span class="label">Hamyon</span><span class="value" id="user-balance">0 so'm</span></div>
      </div>
      <button class="btn btn-primary" style="margin-top:14px" onclick="openTopup()">Hisobni to'ldirish</button>
    </div>
    <div class="section">
      <div class="section-title" style="margin-bottom:10px">About Zenvoria</div>
      <div class="product" style="font-size:13px;color:var(--muted);line-height:1.6">
        Zenvoria — fast and secure game top-ups, gift cards and Telegram Stars/Premium.
        Powered by YuPay. All prices in USD.
      </div>
    </div>
    <button class="btn btn-secondary" onclick="window.Telegram?.WebApp?.close()">Close app</button>
  `;
  // wallet balance
  try {
    const b = await api('/balance');
    const el = document.getElementById('user-balance');
    if (el) el.textContent = money(b.balance_usd);
    const chip = document.getElementById('balance');
    if (chip) { chip.textContent = money(b.balance_usd); chip.hidden = false; }
  } catch {}
}

// ---------- Init ----------
function initUser() {
  if (tg?.initDataUnsafe?.user) {
    state.user = tg.initDataUnsafe.user;
    const av = document.getElementById('user-avatar');
    if (state.user.photo_url) av.innerHTML = `<img src="${esc(state.user.photo_url)}" alt="">`;
    else av.textContent = (state.user.first_name || 'U')[0];
  } else {
    // dev fallback
    state.user = { id: 1, first_name: 'Dev', username: 'dev' };
    document.getElementById('user-avatar').textContent = 'D';
  }
  state.initData = tg?.initData || '';
}

initUser();
async function loadWallet() {
  try {
    const b = await api('/balance');
    const chip = document.getElementById('balance');
    if (chip) { chip.textContent = money(b.balance_usd); chip.hidden = false; }
  } catch {}
}
async function checkAdmin() {
  try {
    const r = await api('/admin/check');
    state.isAdmin = !!r.is_admin;
    const nav = document.getElementById('nav-admin');
    if (nav) nav.hidden = !state.isAdmin;
  } catch { state.isAdmin = false; }
}
checkAdmin();
loadWallet();
render();

// expose for inline handlers
window.setRoute = setRoute;
window.closeModal = closeModal;
window.openBrand = openBrand;
window.openTopup = openTopup;