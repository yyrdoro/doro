// 二手集市 · 简单测试前端
// 零构建：原生 ES Module + fetch，配合 `python -m http.server 5173` 使用
// 后端地址默认 http://127.0.0.1:8000/api/v1，可用 localStorage.sh_api_base 覆盖

const API_BASE = localStorage.getItem("sh_api_base") || "http://127.0.0.1:8000/api/v1";
const AUTH_KEY = "sh_auth";

const CONDITION_LABELS = { new: "全新", like_new: "准新", good: "良好", fair: "一般" };
const ITEM_STATUS = {
  on_sale: ["在售", "b-green"],
  locked: ["已锁定", "b-amber"],
  sold: ["已售出", "b-gray"],
  off_shelf: ["已下架", "b-gray"],
};
const ORDER_STATUS = {
  pending_payment: ["待付款", "b-amber"],
  pending_shipment: ["待发货", "b-blue"],
  shipped: ["已发货", "b-blue"],
  completed: ["已完成", "b-green"],
  cancelled: ["已取消", "b-gray"],
  refunded: ["已退款", "b-red"],
};

let auth = loadAuth();
let categories = [];
let debugLogs = [];
let navSeq = 0;
let editingAddressId = null;
let aiMessages = [];
let aiSending = false;

// ---------------------------------------------------------------- 基础工具
function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}
function moneyText(v) { return v === null || v === undefined ? "-" : String(v); }
function fmtDate(v) {
  if (!v) return "-";
  const d = new Date(v.endsWith?.("Z") || v.includes("+") ? v : v + "Z");
  return Number.isNaN(d.getTime()) ? String(v) : d.toLocaleString("zh-CN", { hour12: false });
}
function condLabel(c) { return CONDITION_LABELS[c] || c || "-"; }
function itemStatusBadge(s) {
  const [text, cls] = ITEM_STATUS[s] || [s || "-", "b-gray"];
  return `<span class="badge ${cls}">${esc(text)}</span>`;
}
function orderStatusBadge(s) {
  const [text, cls] = ORDER_STATUS[s] || [s || "-", "b-gray"];
  return `<span class="badge ${cls}">${esc(text)}</span>`;
}
function uuid() {
  if (crypto?.randomUUID) return crypto.randomUUID();
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 3) | 8).toString(16);
  });
}
function toast(msg, kind = "info") {
  const box = document.getElementById("toasts");
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = msg;
  box.appendChild(el);
  setTimeout(() => el.remove(), 3200);
}

// ---------------------------------------------------------------- 认证
function loadAuth() {
  try { return JSON.parse(localStorage.getItem(AUTH_KEY) || "null"); } catch { return null; }
}
function saveAuth() { localStorage.setItem(AUTH_KEY, JSON.stringify(auth)); }
function setAuth(result) {
  auth = { user: result.user, tokens: result.tokens };
  saveAuth();
  renderHeader();
}
function clearAuth() {
  auth = null;
  localStorage.removeItem(AUTH_KEY);
  renderHeader();
}
async function doLogout() {
  try {
    if (auth?.tokens?.refresh_token) {
      await request("POST", "/auth/logout", { body: { refresh_token: auth.tokens.refresh_token }, retry: false });
    }
  } catch { /* 忽略 */ }
  clearAuth();
  toast("已退出登录", "ok");
  location.hash = "#/items";
}

// ---------------------------------------------------------------- API
class ApiError extends Error {
  constructor(message, status, body) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

function redact(value) {
  if (!value || typeof value !== "object") return value;
  const copy = Array.isArray(value) ? [...value] : { ...value };
  for (const key of ["password", "old_password", "new_password", "refresh_token", "access_token"]) {
    if (key in copy) copy[key] = "***";
  }
  return copy;
}

function logDebug(entry) {
  entry.req = redact(entry.req);
  debugLogs.unshift(entry);
  if (debugLogs.length > 40) debugLogs.pop();
  renderDebug();
}
function renderDebug() {
  const panel = document.getElementById("debug-panel");
  if (!panel || panel.hidden) return;
  document.getElementById("debug-body").textContent = debugLogs
    .map((e) => {
      const req = e.req ? JSON.stringify(e.req) : "";
      const res = e.res ? JSON.stringify(e.res) : "";
      return `[${e.time}] ${e.method} ${e.path} -> ${e.status} (${e.ms}ms)\n请求: ${req}\n响应: ${res}\n`;
    })
    .join("\n");
}

async function tryRefresh() {
  if (!auth?.tokens?.refresh_token) return false;
  try {
    const res = await fetch(`${API_BASE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: auth.tokens.refresh_token }),
    });
    const json = await res.json();
    if (res.ok && json.code === 0) {
      auth.tokens = json.data; // 新的 access + refresh（旧 refresh 已作废）
      saveAuth();
      return true;
    }
  } catch { /* 网络错误 */ }
  return false;
}

async function request(method, path, { body, headers = {}, retry = true } = {}) {
  const started = performance.now();
  const h = { Accept: "application/json", ...headers };
  if (body !== undefined) h["Content-Type"] = "application/json";
  if (auth?.tokens?.access_token) h.Authorization = `Bearer ${auth.tokens.access_token}`;

  let res;
  try {
    res = await fetch(API_BASE + path, {
      method,
      headers: h,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (e) {
    logDebug({ time: new Date().toLocaleTimeString(), method, path, req: body, status: 0, ms: 0, res: { error: e.message } });
    throw new ApiError(`网络错误：${e.message}（后端是否已启动？）`, 0, null);
  }

  const text = await res.text();
  let json;
  try { json = text ? JSON.parse(text) : null; } catch { json = { code: -1, message: text }; }
  logDebug({ time: new Date().toLocaleTimeString(), method, path, req: body, status: res.status, ms: Math.round(performance.now() - started), res: json });

  if (res.status === 401 && retry && auth?.tokens?.refresh_token && path !== "/auth/refresh") {
    if (await tryRefresh()) return request(method, path, { body, headers, retry: false });
    clearAuth();
    toast("登录已过期，请重新登录");
    location.hash = "#/login";
    throw new ApiError(json?.message || "登录已过期", 401, json);
  }
  if (!res.ok || (json && json.code !== 0)) {
    throw new ApiError(json?.message || json?.detail || `请求失败（${res.status}）`, res.status, json);
  }
  return json?.data;
}

// ---------------------------------------------------------------- 顶栏 / 路由
function renderHeader() {
  const nav = document.getElementById("nav");
  const links = [
    ["#/items", "商品"],
    ["#/publish", "发布"],
    ["#/mine", "我的发布"],
    ["#/favorites", "收藏"],
    ["#/orders", "订单"],
    ["#/wallet", "钱包"],
    ["#/addresses", "地址"],
    ["#/ai", "AI助手"],
  ];
  nav.innerHTML = links.map(([href, label]) => `<a href="${href}" data-href="${href}">${label}</a>`).join("");

  const box = document.getElementById("userbox");
  if (auth?.user) {
    box.innerHTML = `<a href="#/profile" class="me">${esc(auth.user.nickname || auth.user.username)}</a>
      <button class="btn btn-sm" id="logout-btn">退出</button>`;
    document.getElementById("logout-btn").onclick = doLogout;
  } else {
    box.innerHTML = `<a href="#/login" class="btn btn-primary btn-sm">登录 / 注册</a>`;
  }
  highlightNav();
}
function highlightNav() {
  const hash = location.hash || "#/items";
  document.querySelectorAll("#nav a").forEach((a) => {
    const key = a.dataset.href;
    const active = hash === key || (key === "#/items" && (hash.startsWith("#/item/") || hash.startsWith("#/items")));
    a.classList.toggle("active", active);
  });
}
function requireLogin() {
  if (auth?.user) return true;
  toast("请先登录");
  location.hash = "#/login";
  return false;
}

async function render() {
  const hash = (location.hash || "#/items").slice(1);
  const [pathPart, queryPart] = hash.split("?");
  const parts = pathPart.split("/").filter(Boolean);
  const q = Object.fromEntries(new URLSearchParams(queryPart || ""));
  const seq = ++navSeq;
  const app = document.getElementById("app");

  const guard = () => seq === navSeq; // 防止慢请求覆盖新页面
  try {
    switch (parts[0]) {
      case "items": await pageItems(app, q, guard); break;
      case "item": await pageItemDetail(app, parts[1], guard); break;
      case "publish": await pagePublish(app, parts[1], guard); break;
      case "mine": await pageMyItems(app, q, guard); break;
      case "favorites": await pageFavorites(app, q, guard); break;
      case "orders": await pageOrders(app, q, guard); break;
      case "order": await pageOrderDetail(app, parts[1], guard); break;
      case "wallet": await pageWallet(app, guard); break;
      case "addresses": await pageAddresses(app, guard); break;
      case "ai": await pageAi(app, guard); break;
      case "profile": await pageProfile(app, guard); break;
      case "login": await pageLogin(app, guard); break;
      default: location.hash = "#/items";
    }
  } catch (e) {
    if (guard()) app.innerHTML = `<div class="card"><h2>出错了</h2><p class="muted">${esc(e.message || e)}</p></div>`;
  }
  highlightNav();
}

// ---------------------------------------------------------------- 商品
async function loadCategories() {
  if (!categories.length) categories = await request("GET", "/categories");
  return categories;
}
function categoryName(id) {
  return categories.find((c) => c.id === Number(id))?.name || (id ? `分类${id}` : "-");
}

async function pageItems(app, q, guard) {
  await loadCategories();
  const filters = {
    keyword: q.keyword || "",
    category_id: q.category_id || "",
    sort: q.sort || "latest",
    min_price: q.min_price || "",
    max_price: q.max_price || "",
    page: Math.max(1, Number(q.page || 1)),
    page_size: 12,
  };
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(filters)) {
    if (v !== "" && v !== null && k !== "page") qs.set(k, v);
  }
  if (filters.page > 1) qs.set("page", filters.page);

  const data = await request("GET", `/items?${qs.toString()}`);
  if (!guard()) return;

  const catOptions = categories
    .map((c) => `<option value="${c.id}" ${String(c.id) === String(filters.category_id) ? "selected" : ""}>${esc(c.name)}</option>`)
    .join("");
  const sortOptions = [
    ["latest", "最新发布"],
    ["price_asc", "价格从低到高"],
    ["price_desc", "价格从高到低"],
    ["popular", "最热门"],
  ]
    .map(([v, label]) => `<option value="${v}" ${filters.sort === v ? "selected" : ""}>${label}</option>`)
    .join("");

  const cards = (data.items || [])
    .map((it) => {
      const thumb = it.cover_image
        ? `<img src="${esc(it.cover_image)}" alt="" loading="lazy" onerror="this.style.display='none'">`
        : "📦";
      const orig = it.original_price ? `<span class="orig">${moneyText(it.original_price)}</span>` : "";
      return `<a class="item-card" href="#/item/${it.id}">
        <div class="item-thumb">${thumb}</div>
        <div class="item-body">
          <div class="item-title" title="${esc(it.title)}">${esc(it.title)}</div>
          <div class="item-price">¥${moneyText(it.price)}${orig}</div>
          <div class="small muted">${esc(categoryName(it.category_id))} · ${esc(it.seller_nickname || "卖家")}</div>
          <div class="small muted">浏览 ${it.view_count ?? 0} · 收藏 ${it.favorite_count ?? 0}</div>
        </div>
      </a>`;
    })
    .join("");

  app.innerHTML = `
    <div class="card">
      <form id="filter-form" class="form-grid">
        <label class="field full">关键词
          <input name="keyword" value="${esc(filters.keyword)}" placeholder="搜索商品标题" maxlength="50">
        </label>
        <label class="field">分类
          <select name="category_id"><option value="">全部</option>${catOptions}</select>
        </label>
        <label class="field">排序
          <select name="sort">${sortOptions}</select>
        </label>
        <label class="field">最低价
          <input name="min_price" type="number" step="0.01" min="0" value="${esc(filters.min_price)}">
        </label>
        <label class="field">最高价
          <input name="max_price" type="number" step="0.01" min="0" value="${esc(filters.max_price)}">
        </label>
        <div class="field" style="align-self:end; display:flex; gap:8px; margin-bottom:10px;">
          <button class="btn btn-primary" type="submit">搜索</button>
          <a class="btn" href="#/items">重置</a>
        </div>
      </form>
    </div>

    <div class="spread" style="margin-bottom:10px;">
      <div><strong>商品列表</strong> <span class="muted small">共 ${data.total ?? 0} 件</span></div>
      <a class="btn btn-primary btn-sm" href="#/publish">+ 发布商品</a>
    </div>

    ${cards ? `<div class="grid">${cards}</div>` : `<div class="card empty">还没有商品，去发布第一件吧</div>`}

    <div class="pager">
      <button class="btn btn-sm" id="prev-page" ${filters.page <= 1 ? "disabled" : ""}>上一页</button>
      <span class="muted small">第 ${data.page ?? filters.page} 页</span>
      <button class="btn btn-sm" id="next-page" ${data.has_more ? "" : "disabled"}>下一页</button>
    </div>`;

  const go = (patch) => {
    const next = { ...filters, ...patch };
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(next)) {
      if (v !== "" && v !== null && k !== "page_size" && !(k === "page" && Number(v) <= 1)) p.set(k, v);
    }
    location.hash = `#/items?${p.toString()}`;
  };
  document.getElementById("filter-form").onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    go({
      keyword: fd.get("keyword")?.trim() || "",
      category_id: fd.get("category_id") || "",
      sort: fd.get("sort") || "latest",
      min_price: fd.get("min_price") || "",
      max_price: fd.get("max_price") || "",
      page: 1,
    });
  };
  document.getElementById("prev-page").onclick = () => go({ page: filters.page - 1 });
  document.getElementById("next-page").onclick = () => go({ page: filters.page + 1 });
}

async function pageItemDetail(app, id, guard) {
  await loadCategories();
  const item = await request("GET", `/items/${id}`);
  if (!guard()) return;

  const mine = auth?.user && auth.user.id === item.seller_id;
  let addresses = [];
  if (auth?.user && !mine && item.status === "on_sale") {
    try { addresses = await request("GET", "/addresses"); } catch { addresses = []; }
  }

  const addressOptions = addresses
    .map(
      (a) =>
        `<option value="${a.id}" ${a.is_default ? "selected" : ""}>${esc(a.receiver)} ${esc(a.province)}${esc(a.city)}${esc(a.district)}${esc(a.detail)}${a.is_default ? "（默认）" : ""}</option>`,
    )
    .join("");

  let buyBox = "";
  if (item.status !== "on_sale") {
    buyBox = `<p class="muted">该商品当前不可购买（${esc(itemStatusBadge(item.status).replace(/<[^>]+>/g, ""))}）</p>`;
  } else if (!auth?.user) {
    buyBox = `<a class="btn btn-primary" href="#/login">登录后购买</a>`;
  } else if (mine) {
    buyBox = `<p class="muted">这是你发布的商品，不能购买自己的商品。</p>`;
  } else if (!addresses.length) {
    buyBox = `<p class="muted">还没有收货地址。</p><a class="btn" href="#/addresses">去添加收货地址</a>`;
  } else {
    buyBox = `<form id="buy-form" class="row">
      <select name="address_id" style="min-width:260px; flex:1;">${addressOptions}</select>
      <button class="btn btn-primary" type="submit">立即购买</button>
    </form>`;
  }

  app.innerHTML = `
    <div class="card">
      <div class="spread" style="align-items:flex-start;">
        <div style="flex:1; min-width:260px;">
          <h2 style="margin-bottom:6px;">${esc(item.title)} ${itemStatusBadge(item.status)}</h2>
          <div class="item-price" style="font-size:24px; margin-bottom:6px;">¥${moneyText(item.price)}</div>
          <dl class="kv">
            <dt>原价</dt><dd>${item.original_price ? "¥" + moneyText(item.original_price) : "-"}</dd>
            <dt>成色</dt><dd>${esc(condLabel(item.condition_level))}</dd>
            <dt>分类</dt><dd>${esc(categoryName(item.category_id))}</dd>
            <dt>卖家</dt><dd>${esc(item.seller_nickname || "卖家")}</dd>
            <dt>浏览 / 收藏</dt><dd>${item.view_count ?? 0} / ${item.favorite_count ?? 0}</dd>
            <dt>发布时间</dt><dd>${esc(fmtDate(item.publish_at))}</dd>
          </dl>
          <p style="white-space:pre-wrap; margin:12px 0 0;">${esc(item.description || "（卖家没有填写描述）")}</p>
          <div class="row" style="margin-top:14px;">
            ${auth?.user ? `<button class="btn ${item.is_favorited ? "" : "btn-primary"}" id="fav-btn">${item.is_favorited ? "取消收藏" : "收藏"}</button>` : ""}
            ${mine && item.status === "on_sale" ? `<a class="btn" href="#/publish/${item.id}">编辑</a><button class="btn" id="shelf-btn">下架</button>` : ""}
            ${mine && item.status === "off_shelf" ? `<button class="btn btn-primary" id="shelf-btn">重新上架</button>` : ""}
            ${mine && ["on_sale", "off_shelf"].includes(item.status) ? `<button class="btn btn-danger" id="del-btn">删除</button>` : ""}
          </div>
        </div>
        <div style="width:min(420px,100%);">
          ${item.cover_image ? `<img class="detail-image" src="${esc(item.cover_image)}" alt="">` : `<div class="item-thumb" style="border-radius:10px;">📦</div>`}
        </div>
      </div>
    </div>

    <div class="card">
      <h3>购买</h3>
      ${buyBox}
    </div>`;

  document.getElementById("fav-btn")?.addEventListener("click", async () => {
    try {
      if (item.is_favorited) await request("DELETE", `/items/${item.id}/favorite`);
      else await request("POST", `/items/${item.id}/favorite`);
      toast("操作成功", "ok");
      render();
    } catch (e) { toast(e.message, "error"); }
  });
  document.getElementById("shelf-btn")?.addEventListener("click", async () => {
    const action = item.status === "on_sale" ? "off-shelf" : "on-shelf";
    try {
      const res = await request("POST", `/items/${item.id}/${action}`);
      toast(res?.message || "操作成功", "ok");
      render();
    } catch (e) { toast(e.message, "error"); }
  });
  document.getElementById("del-btn")?.addEventListener("click", async () => {
    if (!confirm("确定删除这个商品吗？")) return;
    try {
      await request("DELETE", `/items/${item.id}`);
      toast("已删除", "ok");
      location.hash = "#/items";
    } catch (e) { toast(e.message, "error"); }
  });
  document.getElementById("buy-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const addressId = Number(new FormData(e.target).get("address_id"));
    try {
      const order = await request("POST", "/orders", {
        body: { item_id: item.id, address_id: addressId },
        headers: { "Idempotency-Key": uuid() },
      });
      toast("下单成功", "ok");
      location.hash = `#/order/${order.id}`;
    } catch (err) { toast(err.message, "error"); }
  });
}

async function pagePublish(app, editId, guard) {
  if (!requireLogin()) return;
  await loadCategories();
  let item = null;
  if (editId) {
    item = await request("GET", `/items/${editId}`);
    if (!guard()) return;
    if (item.seller_id !== auth.user.id) {
      app.innerHTML = `<div class="card"><h2>无权编辑</h2><p class="muted">只能编辑自己发布的商品。</p></div>`;
      return;
    }
  }
  const catOptions = categories
    .map((c) => `<option value="${c.id}" ${item && Number(item.category_id) === c.id ? "selected" : ""}>${esc(c.name)}</option>`)
    .join("");
  const condOptions = Object.entries(CONDITION_LABELS)
    .map(([v, label]) => `<option value="${v}" ${(item?.condition_level || "good") === v ? "selected" : ""}>${label}</option>`)
    .join("");

  app.innerHTML = `
    <div class="card">
      <h2>${item ? "编辑商品" : "发布商品"}</h2>
      <form id="publish-form" class="form-grid">
        <label class="field full">标题 *
          <input name="title" required minlength="2" maxlength="120" value="${esc(item?.title || "")}" placeholder="例如：九成新 iPad">
        </label>
        <label class="field full">描述
          <textarea name="description" maxlength="2000" placeholder="成色、瑕疵、配件等">${esc(item?.description || "")}</textarea>
        </label>
        <label class="field">售价（元）*
          <input name="price" type="number" step="0.01" min="0.01" required value="${esc(item?.price || "")}">
        </label>
        <label class="field">原价（可选）
          <input name="original_price" type="number" step="0.01" min="0.01" value="${esc(item?.original_price || "")}">
        </label>
        <label class="field">分类 *
          <select name="category_id">${catOptions}</select>
        </label>
        <label class="field">成色
          <select name="condition_level">${condOptions}</select>
        </label>
        <div class="full row" style="margin-left:0;">
          <button class="btn btn-primary" type="submit">${item ? "保存修改" : "发布"}</button>
          <a class="btn" href="${item ? `#/item/${item.id}` : "#/items"}">取消</a>
        </div>
      </form>
    </div>`;

  document.getElementById("publish-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const payload = {
      title: fd.get("title").trim(),
      description: fd.get("description").trim() || null,
      price: fd.get("price"),
      original_price: fd.get("original_price") || null,
      category_id: Number(fd.get("category_id")),
      condition_level: fd.get("condition_level"),
    };
    try {
      if (item) {
        const saved = await request("PUT", `/items/${item.id}`, { body: payload });
        toast("已保存", "ok");
        location.hash = `#/item/${saved.id}`;
      } else {
        const created = await request("POST", "/items", { body: payload });
        toast("发布成功", "ok");
        location.hash = `#/item/${created.id}`;
      }
    } catch (err) { toast(err.message, "error"); }
  };
}

// ---------------------------------------------------------------- 我的发布
async function pageMyItems(app, q, guard) {
  if (!requireLogin()) return;
  const page = Math.max(1, Number(q.page || 1));
  const data = await request("GET", `/items/mine?page=${page}&page_size=10`);
  if (!guard()) return;

  const rows = (data.items || [])
    .map((it) => {
      const acts = [`<a class="btn btn-sm" href="#/item/${it.id}">详情</a>`];
      if (it.status === "on_sale") {
        acts.push(`<a class="btn btn-sm" href="#/publish/${it.id}">编辑</a>`);
        acts.push(`<button class="btn btn-sm" data-shelf="off-shelf" data-id="${it.id}">下架</button>`);
      }
      if (it.status === "off_shelf") {
        acts.push(`<button class="btn btn-sm btn-primary" data-shelf="on-shelf" data-id="${it.id}">上架</button>`);
      }
      if (["on_sale", "off_shelf"].includes(it.status)) {
        acts.push(`<button class="btn btn-sm btn-danger" data-mine-del="${it.id}">删除</button>`);
      }
      return `<tr>
        <td><a href="#/item/${it.id}">${esc(it.title)}</a></td>
        <td>¥${moneyText(it.price)}</td>
        <td>${itemStatusBadge(it.status)}</td>
        <td class="small muted">${esc(fmtDate(it.publish_at))}</td>
        <td class="td-actions">${acts.join("")}</td>
      </tr>`;
    })
    .join("");

  app.innerHTML = `
    <div class="card">
      <div class="spread">
        <h2 style="margin:0;">我的发布 <span class="muted small">共 ${data.total ?? 0} 件</span></h2>
        <a class="btn btn-primary btn-sm" href="#/publish">+ 发布商品</a>
      </div>
      ${rows ? `<table class="list" style="margin-top:12px;"><thead><tr><th>标题</th><th>价格</th><th>状态</th><th>发布时间</th><th>操作</th></tr></thead><tbody>${rows}</tbody></table>`
             : `<div class="empty">还没有发布过商品</div>`}
      <div class="pager">
        <button class="btn btn-sm" id="mine-prev" ${page <= 1 ? "disabled" : ""}>上一页</button>
        <span class="muted small">第 ${data.page ?? page} 页</span>
        <button class="btn btn-sm" id="mine-next" ${data.has_more ? "" : "disabled"}>下一页</button>
      </div>
    </div>`;

  document.getElementById("mine-prev").onclick = () => { location.hash = `#/mine?page=${page - 1}`; };
  document.getElementById("mine-next").onclick = () => { location.hash = `#/mine?page=${page + 1}`; };
  app.querySelectorAll("[data-shelf]").forEach((btn) => {
    btn.onclick = async () => {
      try {
        const res = await request("POST", `/items/${btn.dataset.id}/${btn.dataset.shelf}`);
        toast(res?.message || "操作成功", "ok");
        render();
      } catch (e) { toast(e.message, "error"); }
    };
  });
  app.querySelectorAll("[data-mine-del]").forEach((btn) => {
    btn.onclick = async () => {
      if (!confirm("确定删除这个商品吗？")) return;
      try {
        await request("DELETE", `/items/${btn.dataset.mineDel}`);
        toast("已删除", "ok");
        render();
      } catch (e) { toast(e.message, "error"); }
    };
  });
}

// ---------------------------------------------------------------- 收藏
async function pageFavorites(app, q, guard) {
  if (!requireLogin()) return;
  const page = Math.max(1, Number(q.page || 1));
  const data = await request("GET", `/favorites?page=${page}&page_size=10`);
  if (!guard()) return;

  const rows = (data.items || [])
    .map(
      (f) => `<tr>
        <td><a href="#/item/${f.item_id}">${esc(f.title || "（已删除）")}</a> ${f.is_deleted ? '<span class="badge b-gray">已删除</span>' : ""}</td>
        <td>¥${moneyText(f.price)}</td>
        <td>${esc(f.seller_nickname || "-")}</td>
        <td class="small muted">${esc(fmtDate(f.favorite_time))}</td>
        <td><button class="btn btn-sm" data-unfav="${f.item_id}">取消收藏</button></td>
      </tr>`,
    )
    .join("");

  app.innerHTML = `
    <div class="card">
      <h2>我的收藏 <span class="muted small">共 ${data.total ?? 0} 条</span></h2>
      ${rows ? `<table class="list"><thead><tr><th>商品</th><th>价格</th><th>卖家</th><th>收藏时间</th><th></th></tr></thead><tbody>${rows}</tbody></table>`
             : `<div class="empty">还没有收藏任何商品</div>`}
    </div>`;

  app.querySelectorAll("[data-unfav]").forEach((btn) => {
    btn.onclick = async () => {
      try {
        await request("DELETE", `/items/${btn.dataset.unfav}/favorite`);
        toast("已取消收藏", "ok");
        render();
      } catch (e) { toast(e.message, "error"); }
    };
  });
}

// ---------------------------------------------------------------- 订单
async function pageOrders(app, q, guard) {
  if (!requireLogin()) return;
  const tab = q.tab === "sell" ? "sell" : "buy";
  const status = q.status || "";
  const page = Math.max(1, Number(q.page || 1));
  const params = new URLSearchParams({ page: String(page), page_size: "10" });
  if (status) params.set("status", status);
  const path = (tab === "sell" ? "/orders/sold" : "/orders") + `?${params}`;
  const data = await request("GET", path);
  if (!guard()) return;

  const statusOptions = [["", "全部状态"], ...Object.entries(ORDER_STATUS).map(([v, [t]]) => [v, t])]
    .map(([v, label]) => `<option value="${v}" ${status === v ? "selected" : ""}>${label}</option>`)
    .join("");

  const rows = (data.items || [])
    .map((o) => {
      const actions = orderActions(o, tab);
      return `<tr>
        <td><a href="#/order/${o.id}">${esc(o.order_no)}</a></td>
        <td>${esc(o.item_title || "-")}</td>
        <td>¥${moneyText(o.amount)}</td>
        <td>${orderStatusBadge(o.status)}</td>
        <td class="small muted">${esc(fmtDate(o.created_at))}</td>
        <td class="td-actions">${actions}</td>
      </tr>`;
    })
    .join("");

  const tabLink = (value, label) =>
    `<a class="btn btn-sm ${tab === value ? "btn-primary" : ""}" href="#/orders?tab=${value}${status ? "&status=" + status : ""}">${label}</a>`;

  app.innerHTML = `
    <div class="card">
      <div class="spread">
        <div class="row">
          ${tabLink("buy", "我买到的")}
          ${tabLink("sell", "我卖出的")}
        </div>
        <select id="status-filter" style="min-width:130px;">${statusOptions}</select>
      </div>
      ${rows ? `<table class="list" style="margin-top:12px;"><thead><tr><th>订单号</th><th>商品</th><th>金额</th><th>状态</th><th>下单时间</th><th>操作</th></tr></thead><tbody>${rows}</tbody></table>`
             : `<div class="empty">没有订单</div>`}
      <div class="pager">
        <button class="btn btn-sm" id="o-prev" ${page <= 1 ? "disabled" : ""}>上一页</button>
        <span class="muted small">第 ${data.page ?? page} 页 · 共 ${data.total ?? 0} 单</span>
        <button class="btn btn-sm" id="o-next" ${data.has_more ? "" : "disabled"}>下一页</button>
      </div>
    </div>`;

  document.getElementById("status-filter").onchange = (e) => {
    location.hash = `#/orders?tab=${tab}&status=${e.target.value}`;
  };
  document.getElementById("o-prev").onclick = () => {
    location.hash = `#/orders?tab=${tab}${status ? "&status=" + status : ""}&page=${page - 1}`;
  };
  document.getElementById("o-next").onclick = () => {
    location.hash = `#/orders?tab=${tab}${status ? "&status=" + status : ""}&page=${page + 1}`;
  };
  bindOrderActions(app);
}

function orderActions(o, tab) {
  const id = o.id;
  const btns = [];
  if (o.status === "pending_payment") {
    if (tab === "buy") btns.push(`<button class="btn btn-sm btn-primary" data-order-action="pay" data-id="${id}">支付</button>`);
    btns.push(`<button class="btn btn-sm" data-order-action="cancel" data-id="${id}">取消</button>`);
  }
  if (o.status === "pending_shipment") {
    if (tab === "sell") btns.push(`<button class="btn btn-sm btn-ok" data-order-action="ship" data-id="${id}">发货</button>`);
    btns.push(`<button class="btn btn-sm" data-order-action="cancel" data-id="${id}">${tab === "buy" ? "取消/退款" : "取消订单"}</button>`);
  }
  if (o.status === "shipped" && tab === "buy") {
    btns.push(`<button class="btn btn-sm btn-ok" data-order-action="confirm" data-id="${id}">确认收货</button>`);
  }
  btns.push(`<a class="btn btn-sm" href="#/order/${id}">详情</a>`);
  return btns.join("");
}

function bindOrderActions(scope) {
  scope.querySelectorAll("[data-order-action]").forEach((btn) => {
    btn.onclick = async () => {
      const action = btn.dataset.orderAction;
      const id = btn.dataset.id;
      if (action === "cancel" && !confirm("确定取消这个订单吗？")) return;
      if (action === "confirm" && !confirm("确认已经收到货了吗？确认后货款会打给卖家。")) return;
      if (action === "pay" && !confirm("确定使用钱包余额支付这个订单吗？")) return;
      let body;
      if (action === "cancel") {
        const reason = prompt("取消原因（可留空）", "") || undefined;
        body = reason ? { reason } : {};
      }
      if (action === "ship") {
        const tracking = prompt("物流单号（可留空）", "");
        if (tracking === null) return;
        body = tracking.trim() ? { tracking_no: tracking.trim() } : {};
      }
      try {
        const res = await request("POST", `/orders/${id}/${action}`, body === undefined ? {} : { body });
        toast(res?.message || "操作成功", "ok");
        render();
      } catch (e) { toast(e.message, "error"); }
    };
  });
}

async function pageOrderDetail(app, id, guard) {
  if (!requireLogin()) return;
  const o = await request("GET", `/orders/${id}`);
  if (!guard()) return;
  const isBuyer = o.buyer_id === auth.user.id;
  const tab = isBuyer ? "buy" : "sell";
  const snap = o.item_snapshot || {};
  const addr = o.address_snapshot || {};

  app.innerHTML = `
    <div class="card">
      <div class="spread">
        <h2 style="margin:0;">订单 ${esc(o.order_no)} ${orderStatusBadge(o.status)}</h2>
        <a class="btn btn-sm" href="#/orders?tab=${tab}">返回订单列表</a>
      </div>
      <dl class="kv" style="margin-top:14px;">
        <dt>金额</dt><dd><strong style="color:var(--danger);">¥${moneyText(o.amount)}</strong></dd>
        <dt>商品</dt><dd>${esc(snap.title || "-")}（快照价 ¥${moneyText(snap.price ?? "-")}）</dd>
        <dt>收货信息</dt><dd>${addr.receiver ? `${esc(addr.receiver)} ${esc(addr.phone)}<br>${esc(addr.province)}${esc(addr.city)}${esc(addr.district)}${esc(addr.detail)}` : "-"}</dd>
        <dt>下单时间</dt><dd>${esc(fmtDate(o.created_at))}</dd>
        <dt>支付截止</dt><dd>${esc(fmtDate(o.expire_at))}</dd>
        <dt>支付时间</dt><dd>${esc(fmtDate(o.paid_at))}</dd>
        <dt>发货时间</dt><dd>${esc(fmtDate(o.shipped_at))}</dd>
        <dt>物流单号</dt><dd>${esc(o.tracking_no || "-")}</dd>
        <dt>完成时间</dt><dd>${esc(fmtDate(o.completed_at))}</dd>
        <dt>取消时间</dt><dd>${esc(fmtDate(o.cancelled_at))}${o.cancel_reason ? "（" + esc(o.cancel_reason) + "）" : ""}</dd>
      </dl>
      <div class="row" style="margin-top:14px;" id="order-actions">
        ${orderActions(o, tab)}
      </div>
    </div>`;
  bindOrderActions(document.getElementById("order-actions"));
}

// ---------------------------------------------------------------- 钱包
async function pageWallet(app, guard) {
  if (!requireLogin()) return;
  const [w, txs] = await Promise.all([
    request("GET", "/wallet"),
    request("GET", "/wallet/transactions?page=1&page_size=10"),
  ]);
  if (!guard()) return;

  const TX_LABEL = { recharge: "充值", payment: "支付", income: "收入", refund: "退款", withdraw: "提现" };
  const txRows = (txs.items || [])
    .map(
      (tx) => `<tr>
        <td>${esc(TX_LABEL[tx.type] || tx.type)}</td>
        <td>${moneyText(tx.amount)}</td>
        <td>${moneyText(tx.balance_after)}</td>
        <td class="small muted">${tx.biz_id ? `${esc(tx.biz_type || "")} #${tx.biz_id}` : "-"}</td>
        <td class="small muted">${esc(fmtDate(tx.created_at))}</td>
      </tr>`,
    )
    .join("");

  app.innerHTML = `
    <div class="card">
      <h2>我的钱包</h2>
      <dl class="kv">
        <dt>可用余额</dt><dd><strong style="font-size:20px; color:var(--danger);">¥${moneyText(w.balance)}</strong></dd>
        <dt>冻结金额</dt><dd>¥${moneyText(w.frozen)}</dd>
      </dl>
    </div>
    <div class="card">
      <h3>充值（模拟）</h3>
      <form id="recharge-form" class="row">
        <input name="amount" type="number" step="0.01" min="0.01" max="50000" placeholder="金额，如 100.00" required style="width:200px;">
        <button class="btn btn-primary" type="submit">充值</button>
      </form>
      <p class="small muted" style="margin-top:8px;">单笔 0.01 ~ 50000 元，最多两位小数；同一幂等键不会重复入账。</p>
    </div>
    <div class="card">
      <div class="spread">
        <h3 style="margin:0;">最近流水</h3>
        <span class="muted small">共 ${txs.total ?? 0} 条</span>
      </div>
      ${txRows ? `<table class="list"><thead><tr><th>类型</th><th>金额</th><th>变动后余额</th><th>关联业务</th><th>时间</th></tr></thead><tbody>${txRows}</tbody></table>` : `<div class="empty">暂无流水</div>`}
    </div>`;

  document.getElementById("recharge-form").onsubmit = async (e) => {
    e.preventDefault();
    const amount = new FormData(e.target).get("amount");
    try {
      const res = await request("POST", "/wallet/recharge", {
        body: { amount },
        headers: { "Idempotency-Key": uuid() },
      });
      toast(`充值成功，余额 ¥${res.balance}`, "ok");
      render();
    } catch (err) { toast(err.message, "error"); }
  };
}

// ---------------------------------------------------------------- 地址
function addressFormHtml(addr) {
  return `
    <form id="address-form" class="form-grid">
      <label class="field">收货人 *
        <input name="receiver" required minlength="2" maxlength="32" value="${esc(addr?.receiver || "")}">
      </label>
      <label class="field">手机号 *
        <input name="phone" required pattern="^1[3-9]\\d{9}$" maxlength="11" value="${esc(addr?.phone || "")}" placeholder="11 位手机号">
      </label>
      <label class="field">省 *
        <input name="province" required maxlength="32" value="${esc(addr?.province || "")}">
      </label>
      <label class="field">市 *
        <input name="city" required maxlength="32" value="${esc(addr?.city || "")}">
      </label>
      <label class="field">区 *
        <input name="district" required maxlength="32" value="${esc(addr?.district || "")}">
      </label>
      <label class="field">详细地址 *
        <input name="detail" required minlength="5" maxlength="200" value="${esc(addr?.detail || "")}">
      </label>
      <label class="row" style="margin-bottom:10px;">
        <input type="checkbox" name="is_default" ${addr?.is_default ? "checked" : ""}> 设为默认地址
      </label>
      <div class="full row">
        <button class="btn btn-primary" type="submit">${addr ? "保存修改" : "新增地址"}</button>
        ${addr ? `<button class="btn" type="button" id="cancel-edit-address">取消编辑</button>` : ""}
      </div>
    </form>`;
}

async function pageAddresses(app, guard) {
  if (!requireLogin()) return;
  const list = await request("GET", "/addresses");
  if (!guard()) return;
  const editing = editingAddressId ? list.find((a) => a.id === editingAddressId) : null;

  const rows = list
    .map(
      (a) => `<tr>
        <td>${esc(a.receiver)}${a.is_default ? ' <span class="badge b-green">默认</span>' : ""}</td>
        <td>${esc(a.phone)}</td>
        <td>${esc(a.province)}${esc(a.city)}${esc(a.district)}${esc(a.detail)}</td>
        <td class="td-actions">
          ${a.is_default ? "" : `<button class="btn btn-sm" data-set-default="${a.id}">设默认</button>`}
          <button class="btn btn-sm" data-edit-addr="${a.id}">编辑</button>
          <button class="btn btn-sm btn-danger" data-del-addr="${a.id}">删除</button>
        </td>
      </tr>`,
    )
    .join("");

  app.innerHTML = `
    <div class="card">
      <h2>收货地址 <span class="muted small">${list.length} / 5</span></h2>
      ${rows ? `<table class="list"><thead><tr><th>收货人</th><th>手机号</th><th>地址</th><th>操作</th></tr></thead><tbody>${rows}</tbody></table>`
             : `<div class="empty">还没有收货地址</div>`}
    </div>
    <div class="card">
      <h3>${editing ? "编辑地址" : "新增地址"}</h3>
      ${list.length >= 5 && !editing ? `<p class="muted">地址已达上限（5 个），请先删除一个再新增。</p>` : addressFormHtml(editing)}
    </div>`;

  const form = document.getElementById("address-form");
  if (form) {
    form.onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(form);
      const payload = {
        receiver: fd.get("receiver").trim(),
        phone: fd.get("phone").trim(),
        province: fd.get("province").trim(),
        city: fd.get("city").trim(),
        district: fd.get("district").trim(),
        detail: fd.get("detail").trim(),
        is_default: fd.get("is_default") === "on",
      };
      try {
        if (editing) await request("PUT", `/addresses/${editing.id}`, { body: payload });
        else await request("POST", "/addresses", { body: payload });
        editingAddressId = null;
        toast("保存成功", "ok");
        render();
      } catch (err) { toast(err.message, "error"); }
    };
  }
  document.getElementById("cancel-edit-address")?.addEventListener("click", () => {
    editingAddressId = null;
    render();
  });
  app.querySelectorAll("[data-edit-addr]").forEach((btn) => {
    btn.onclick = () => {
      editingAddressId = Number(btn.dataset.editAddr);
      render();
      window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
    };
  });
  app.querySelectorAll("[data-del-addr]").forEach((btn) => {
    btn.onclick = async () => {
      if (!confirm("确定删除这个地址吗？")) return;
      try {
        await request("DELETE", `/addresses/${btn.dataset.delAddr}`);
        if (editingAddressId === Number(btn.dataset.delAddr)) editingAddressId = null;
        toast("已删除", "ok");
        render();
      } catch (err) { toast(err.message, "error"); }
    };
  });
  app.querySelectorAll("[data-set-default]").forEach((btn) => {
    btn.onclick = async () => {
      try {
        await request("PUT", `/addresses/${btn.dataset.setDefault}/default`);
        toast("已设为默认", "ok");
        render();
      } catch (err) { toast(err.message, "error"); }
    };
  });
}

// ---------------------------------------------------------------- AI 助手
function aiStorageKey() {
  return `sh_ai_chat_${auth?.user?.id ?? "0"}`;
}
function loadAiMessages() {
  try { aiMessages = JSON.parse(sessionStorage.getItem(aiStorageKey()) || "[]"); }
  catch { aiMessages = []; }
}
function saveAiMessages() {
  try { sessionStorage.setItem(aiStorageKey(), JSON.stringify(aiMessages.slice(-100))); } catch { /* 忽略 */ }
}
function aiContentText(content) {
  if (typeof content === "string") return content;
  if (Array.isArray(content)) {
    return content.map((b) => (typeof b === "string" ? b : (b?.text || ""))).join("");
  }
  return content == null ? "" : JSON.stringify(content);
}
function renderAiMessages() {
  const box = document.getElementById("ai-messages");
  if (!box) return;
  if (!aiMessages.length && !aiSending) {
    box.innerHTML = `<div class="empty">可以问我：我的订单到哪了、我卖出了什么……</div>`;
    return;
  }
  const html = aiMessages.map((m) => {
    const role = m.role === "user" ? "user" : "assistant";
    const orders = (m.orders || [])
      .map((o) => `<div class="ai-order-card">
        <div class="spread"><strong>${esc(o.order_no || "")}</strong>${orderStatusBadge(o.status)}</div>
        <div>${esc(o.item_title || "")}</div>
        <div class="small muted">¥${moneyText(o.amount)}${o.tracking_no ? " · 物流 " + esc(o.tracking_no) : ""}</div>
      </div>`)
      .join("");
    return `<div class="ai-msg ${role}">
      <div class="ai-msg-text">${esc(aiContentText(m.content))}</div>
      ${orders ? `<div class="ai-orders">${orders}</div>` : ""}
    </div>`;
  }).join("");
  box.innerHTML = html + (aiSending ? `<div class="ai-typing">AI 正在思考…</div>` : "");
  box.scrollTop = box.scrollHeight;
}
async function pageAi(app, guard) {
  if (!requireLogin()) return;
  if (!guard()) return;
  loadAiMessages();

  app.innerHTML = `
    <div class="card">
      <div class="spread">
        <h2 style="margin:0;">AI 助手</h2>
        <button class="btn btn-sm" id="ai-clear">清空显示</button>
      </div>
      <p class="small muted">按当前账号保留短期上下文；页面只显示本浏览器标签页里的记录。</p>
      <div id="ai-messages" class="ai-messages"></div>
      <form id="ai-form" class="ai-input-row">
        <textarea id="ai-input" name="message" maxlength="500" placeholder="例如：我的订单到哪了" required></textarea>
        <button class="btn btn-primary" type="submit" id="ai-send">发送</button>
      </form>
    </div>`;

  renderAiMessages();
  const input = document.getElementById("ai-input");
  const send = document.getElementById("ai-send");
  const refreshState = () => {
    const box = document.getElementById("ai-messages");
    if (box) renderAiMessages();
    send.disabled = aiSending;
    input.disabled = aiSending;
  };

  document.getElementById("ai-clear").onclick = () => {
    aiMessages = [];
    saveAiMessages();
    refreshState();
  };
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      document.getElementById("ai-form").requestSubmit();
    }
  });
  document.getElementById("ai-form").onsubmit = async (e) => {
    e.preventDefault();
    const message = input.value.trim();
    if (!message || aiSending) return;
    aiMessages.push({ role: "user", content: message });
    saveAiMessages();
    input.value = "";
    aiSending = true;
    refreshState();
    try {
      const res = await request("POST", "/ai/chat", { body: { message } });
      aiMessages.push({ role: "assistant", content: res?.reply || "", orders: res?.orders || [] });
    } catch (err) {
      aiMessages.push({ role: "assistant", content: `出错了：${err.message}` });
      toast(err.message, "error");
    } finally {
      aiSending = false;
      if (guard()) {
        saveAiMessages();
        refreshState();
      }
    }
  };
  refreshState();
}

// ---------------------------------------------------------------- 个人中心
async function pageProfile(app, guard) {
  if (!requireLogin()) return;
  const me = await request("GET", "/auth/me"); // 拿最新资料
  if (!guard()) return;
  auth.user = me;
  saveAuth();
  renderHeader();

  app.innerHTML = `
    <div class="card">
      <h2>个人中心</h2>
      <dl class="kv">
        <dt>用户名</dt><dd>${esc(me.username)}</dd>
        <dt>用户 ID</dt><dd>${me.id}</dd>
        <dt>状态</dt><dd>${esc(me.status)}</dd>
        <dt>注册时间</dt><dd>${esc(fmtDate(me.created_at))}</dd>
      </dl>
    </div>
    <div class="card">
      <h3>修改资料</h3>
      <form id="profile-form" class="form-grid">
        <label class="field">昵称
          <input name="nickname" maxlength="32" value="${esc(me.nickname || "")}">
        </label>
        <label class="field">头像链接
          <input name="avatar" maxlength="255" value="${esc(me.avatar || "")}" placeholder="https://...">
        </label>
        <label class="field full">个人简介
          <textarea name="bio" maxlength="200">${esc(me.bio || "")}</textarea>
        </label>
        <div class="full"><button class="btn btn-primary" type="submit">保存</button></div>
      </form>
    </div>
    <div class="card">
      <h3>修改密码</h3>
      <form id="pwd-form" class="form-grid">
        <label class="field">旧密码
          <input name="old_password" type="password" required>
        </label>
        <label class="field">新密码（8-24 位，仅字母/数字/英文符号）
          <input name="new_password" type="password" required minlength="8" maxlength="24">
        </label>
        <div class="full"><button class="btn btn-primary" type="submit">修改密码</button></div>
      </form>
      <p class="small muted">改密后会撤销所有设备的 refresh token，需要重新登录。</p>
    </div>`;

  document.getElementById("profile-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      const saved = await request("PUT", "/users/me", {
        body: {
          nickname: fd.get("nickname").trim() || null,
          avatar: fd.get("avatar").trim() || null,
          bio: fd.get("bio").trim() || null,
        },
      });
      auth.user = saved;
      saveAuth();
      renderHeader();
      toast("资料已更新", "ok");
    } catch (err) { toast(err.message, "error"); }
  };
  document.getElementById("pwd-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await request("PUT", "/users/me/password", {
        body: { old_password: fd.get("old_password"), new_password: fd.get("new_password") },
      });
      toast("密码已修改，请重新登录", "ok");
      clearAuth();
      location.hash = "#/login";
    } catch (err) { toast(err.message, "error"); }
  };
}

// ---------------------------------------------------------------- 登录 / 注册
async function pageLogin(app, guard) {
  const tab = (new URLSearchParams(location.hash.split("?")[1] || "")).get("tab") === "register" ? "register" : "login";
  const formHtml = tab === "login"
    ? `<form id="login-form" class="form-grid">
        <label class="field full">用户名<input name="username" required autocomplete="username"></label>
        <label class="field full">密码<input name="password" type="password" required autocomplete="current-password"></label>
        <div class="full"><button class="btn btn-primary" type="submit">登录</button></div>
      </form>`
    : `<form id="register-form" class="form-grid">
        <label class="field full">用户名（3-32 位，字母开头，仅字母数字下划线）
          <input name="username" required pattern="[a-zA-Z][a-zA-Z0-9_]{2,31}">
        </label>
        <label class="field full">密码（8-24 位，仅字母、数字、英文符号）
          <input name="password" type="password" required minlength="8" maxlength="24">
        </label>
        <label class="field full">昵称（可选）
          <input name="nickname" maxlength="32">
        </label>
        <div class="full"><button class="btn btn-primary" type="submit">注册并登录</button></div>
      </form>`;

  if (!guard()) return;
  app.innerHTML = `
    <div class="card" style="max-width:460px; margin:20px auto;">
      <div class="row" style="margin-bottom:12px;">
        <a class="btn btn-sm ${tab === "login" ? "btn-primary" : ""}" href="#/login">登录</a>
        <a class="btn btn-sm ${tab === "register" ? "btn-primary" : ""}" href="#/login?tab=register">注册</a>
      </div>
      ${formHtml}
      <p class="small muted">接口地址：<code>${esc(API_BASE)}</code></p>
    </div>`;

  const afterAuth = (result) => {
    setAuth(result);
    toast("欢迎，" + (result.user.nickname || result.user.username), "ok");
    location.hash = "#/items";
  };
  if (tab === "login") {
    document.getElementById("login-form").onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        afterAuth(await request("POST", "/auth/login", {
          body: { username: fd.get("username").trim(), password: fd.get("password") },
          retry: false,
        }));
      } catch (err) { toast(err.message, "error"); }
    };
  } else {
    document.getElementById("register-form").onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const body = { username: fd.get("username").trim(), password: fd.get("password") };
      const nickname = fd.get("nickname").trim();
      if (nickname) body.nickname = nickname;
      try {
        afterAuth(await request("POST", "/auth/register", { body, retry: false }));
      } catch (err) { toast(err.message, "error"); }
    };
  }
}

// ---------------------------------------------------------------- 启动
function initDebug() {
  const panel = document.getElementById("debug-panel");
  document.getElementById("debug-toggle").onclick = () => {
    panel.hidden = !panel.hidden;
    renderDebug();
  };
  document.getElementById("debug-close").onclick = () => { panel.hidden = true; };
  document.getElementById("debug-clear").onclick = () => { debugLogs = []; renderDebug(); };
}

window.addEventListener("hashchange", render);
initDebug();
renderHeader();
render();
