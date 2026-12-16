/* Staff board: live incoming orders, table filter and one-click updates. */

const STATUS_LABELS = {
  PENDING: "Pending",
  PREPARING: "Preparing",
  READY: "Ready",
  COMPLETED: "Completed",
  CANCELLED: "Cancelled",
};

const COLUMNS = [
  { status: "PENDING", title: "New orders", action: { to: "PREPARING", label: "Start preparing" } },
  { status: "PREPARING", title: "Preparing", action: { to: "READY", label: "Mark ready" } },
  { status: "READY", title: "Ready", action: { to: "COMPLETED", label: "Complete" } },
  { status: "COMPLETED", title: "Completed", action: null },
];

const CANCELLABLE = new Set(["PENDING", "PREPARING", "READY"]);
const REFRESH_MS = 30000;
const DEFAULT_TITLE = "ADA Corporation \u00b7 Staff board";

const el = {
  board: document.getElementById("board"),
  boardError: document.getElementById("board-error"),
  cancelledList: document.getElementById("cancelled-list"),
  cancelledEmpty: document.getElementById("cancelled-empty"),
  livePill: document.getElementById("live-pill"),
  refresh: document.getElementById("refresh"),
  tableFilter: document.getElementById("table-filter"),
  enableAlerts: document.getElementById("enable-alerts"),
  logout: document.getElementById("logout"),
  statPending: document.getElementById("stat-pending"),
  statPreparing: document.getElementById("stat-preparing"),
  statReady: document.getElementById("stat-ready"),
  statSales: document.getElementById("stat-sales"),
  toastStack: document.getElementById("toast-stack"),
};

let orders = [];
let tables = [];
let tableId = "";
let refreshTimer = null;
let socket = null;
let retryCount = 0;
let pingTimer = null;
let audioContext = null;

/* ---------- helpers ---------- */

async function api(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (response.status === 401) {
    window.location.href = "/staff/login";
    throw new Error("Staff login required.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const error = body && body.error ? body.error : null;
    throw new Error(error ? error.message : `Request failed (${response.status})`);
  }
  return body;
}

function money(value) {
  return `Rs ${Number(value).toFixed(2)}`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatTime(iso) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function showToast(message, variant = "") {
  const toast = document.createElement("div");
  toast.className = `toast ${variant}`.trim();
  toast.textContent = message;
  el.toastStack.append(toast);
  setTimeout(() => toast.remove(), 4200);
}

/* ---------- notifications ---------- */

function unlockAudio() {
  const AudioCtor = window.AudioContext || window.webkitAudioContext;
  if (!AudioCtor) return;
  if (!audioContext) audioContext = new AudioCtor();
  if (audioContext.state === "suspended") audioContext.resume();
}

function playChime() {
  if (!audioContext) return;
  const start = audioContext.currentTime;
  [880, 1174.66].forEach((frequency, index) => {
    const oscillator = audioContext.createOscillator();
    const gain = audioContext.createGain();
    const at = start + index * 0.16;
    oscillator.type = "sine";
    oscillator.frequency.value = frequency;
    gain.gain.setValueAtTime(0.0001, at);
    gain.gain.exponentialRampToValueAtTime(0.16, at + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.24);
    oscillator.connect(gain);
    gain.connect(audioContext.destination);
    oscillator.start(at);
    oscillator.stop(at + 0.26);
  });
}

function setupAlertButton() {
  const supported = "Notification" in window;
  const granted = supported && Notification.permission === "granted";
  el.enableAlerts.classList.toggle("hidden", !supported || granted);
}

async function enableAlerts() {
  if (!("Notification" in window)) return;
  unlockAudio();
  try {
    const permission = await Notification.requestPermission();
    setupAlertButton();
    if (permission === "granted") {
      showToast("Order alerts are on.", "success");
      playChime();
    } else if (permission === "denied") {
      showToast("Notifications are blocked in browser settings.", "error");
    }
  } catch {
    /* older browsers */
  }
}

function notifyNewOrder(order) {
  playChime();
  if (!("Notification" in window) || Notification.permission !== "granted") return;
  const where = order.table_number ? ` \u00b7 ${order.table_number}` : "";
  try {
    new Notification(`New order${where}`, {
      body: `${order.order_number} \u00b7 ${money(order.total_amount)}`,
      tag: order.order_number,
    });
  } catch {
    /* some browsers require an installed PWA */
  }
}

function updateTitle() {
  const pending = orders.filter((order) => order.status === "PENDING").length;
  document.title = pending ? `(${pending}) Staff board \u00b7 ADA Corporation` : DEFAULT_TITLE;
}

/* ---------- data ---------- */

async function loadTables() {
  try {
    tables = await api("/tables");
    const current = tableId;
    el.tableFilter.innerHTML =
      '<option value="">All tables</option>' +
      tables
        .map(
          (table) =>
            `<option value="${table.id}">${escapeHtml(table.label)}</option>`
        )
        .join("");
    el.tableFilter.value = current;
  } catch (error) {
    el.boardError.textContent = `Could not load tables: ${error.message}`;
  }
}

async function loadOrders() {
  try {
    const query = new URLSearchParams({ limit: "100" });
    if (tableId) query.set("table_id", tableId);
    const page = await api(`/orders?${query.toString()}`);
    orders = page.items;
    el.boardError.textContent = "";
    render();
  } catch (error) {
    el.boardError.textContent = `Could not load orders: ${error.message}`;
  }
}

function scheduleRefresh(delay = 180) {
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(loadOrders, delay);
}

/* ---------- rendering ---------- */

function render() {
  const groups = { PENDING: [], PREPARING: [], READY: [], COMPLETED: [] };
  const cancelled = [];
  for (const order of orders) {
    if (order.status === "CANCELLED") {
      cancelled.push(order);
    } else if (groups[order.status]) {
      groups[order.status].push(order);
    }
  }

  el.statPending.textContent = String(groups.PENDING.length);
  el.statPreparing.textContent = String(groups.PREPARING.length);
  el.statReady.textContent = String(groups.READY.length);
  const sales = groups.COMPLETED.reduce((sum, order) => sum + Number(order.total_amount), 0);
  el.statSales.textContent = money(sales);

  el.board.innerHTML = COLUMNS.map((column) => {
    const columnOrders = groups[column.status];
    return `
      <section class="column" aria-label="${column.title}">
        <div class="column-head">
          <h2>${column.title}</h2>
          <span class="count">${columnOrders.length}</span>
        </div>
        ${
          columnOrders.length
            ? columnOrders.map((order) => orderCard(order, column.action)).join("")
            : '<p class="column-empty">Nothing here yet.</p>'
        }
      </section>`;
  }).join("");

  el.cancelledList.innerHTML = cancelled.map((order) => cancelledCard(order)).join("");
  el.cancelledEmpty.classList.toggle("hidden", cancelled.length > 0);
  updateTitle();
}

function orderCard(order, action) {
  const notes = order.notes
    ? `<p class="order-note">&#128221; ${escapeHtml(order.notes)}</p>`
    : "";
  const tableLabel = order.table ? order.table.label : order.table_number;
  const meta = [formatTime(order.created_at)];
  if (tableLabel) meta.push(`<strong>${escapeHtml(tableLabel)}</strong>`);
  if (order.customer_name) meta.push(escapeHtml(order.customer_name));

  const buttons = [];
  if (action) {
    buttons.push(
      `<button class="btn btn-small btn-primary" data-order="${escapeHtml(order.order_number)}" data-status="${action.to}">${action.label}</button>`
    );
  }
  if (CANCELLABLE.has(order.status)) {
    buttons.push(
      `<button class="btn btn-small btn-danger" data-order="${escapeHtml(order.order_number)}" data-status="CANCELLED">Cancel</button>`
    );
  }

  return `
    <article class="order-card is-${order.status.toLowerCase()}">
      <div class="order-card-head">
        <strong>${escapeHtml(order.order_number)}</strong>
        <span class="badge badge-${order.status.toLowerCase()}">${STATUS_LABELS[order.status]}</span>
      </div>
      <p class="order-card-meta">${meta.join(" &middot; ")}</p>
      <div class="order-card-items">
        <ul>
          ${order.items
            .map(
              (line) =>
                `<li><span class="order-qty">${line.quantity}&times;</span> ${escapeHtml(line.name)}</li>`
            )
            .join("")}
        </ul>
      </div>
      ${notes}
      <div class="order-card-foot">
        <span class="order-total">${money(order.total_amount)}</span>
        <div class="order-actions">${buttons.join("")}</div>
      </div>
    </article>`;
}

function cancelledCard(order) {
  const tableLabel = order.table ? order.table.label : order.table_number;
  const where = tableLabel ? ` &middot; ${escapeHtml(tableLabel)}` : "";
  return `
    <article class="order-card is-cancelled">
      <div class="order-card-head">
        <strong>${escapeHtml(order.order_number)}</strong>
        <span class="badge badge-cancelled">Cancelled</span>
      </div>
      <p class="order-card-meta">${formatTime(order.created_at)}${where} &middot; ${money(order.total_amount)}</p>
    </article>`;
}

/* ---------- actions ---------- */

async function updateStatus(button) {
  const orderNumber = button.dataset.order;
  const newStatus = button.dataset.status;
  if (!orderNumber || !newStatus) return;

  if (newStatus === "CANCELLED" && !window.confirm(`Cancel ${orderNumber}?`)) return;

  button.disabled = true;
  try {
    await api(`/orders/${encodeURIComponent(orderNumber)}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status: newStatus }),
    });
    showToast(`${orderNumber} \u2192 ${STATUS_LABELS[newStatus]}`);
    await loadOrders();
  } catch (error) {
    showToast(error.message, "error");
    scheduleRefresh(0);
  } finally {
    button.disabled = false;
  }
}

el.board.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-order][data-status]");
  if (button) updateStatus(button);
});

/* ---------- live updates ---------- */

function setLive(connected) {
  el.livePill.classList.toggle("offline", !connected);
  el.livePill.innerHTML = `<span class="live-dot"></span>${connected ? "Live" : "Reconnecting"}`;
}

function connectSocket() {
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  socket = new WebSocket(`${protocol}://${location.host}/ws/staff`);

  socket.addEventListener("open", () => {
    retryCount = 0;
    setLive(true);
    scheduleRefresh(0);
    clearInterval(pingTimer);
    pingTimer = setInterval(() => {
      if (socket && socket.readyState === WebSocket.OPEN) socket.send("ping");
    }, 25000);
  });

  socket.addEventListener("message", (event) => {
    let message;
    try {
      message = JSON.parse(event.data);
    } catch {
      return;
    }
    if (message.event === "order.created") {
      const data = message.data;
      const where = data.table_number ? ` \u00b7 ${data.table_number}` : "";
      showToast(`New order ${data.order_number}${where}`, "success");
      notifyNewOrder(data);
      scheduleRefresh();
    } else if (message.event === "order.status_changed") {
      scheduleRefresh();
    } else if (message.event === "error" && message.data.code === "STAFF_AUTH_REQUIRED") {
      window.location.href = "/staff/login";
    }
  });

  socket.addEventListener("close", (event) => {
    clearInterval(pingTimer);
    setLive(false);
    if (event.code === 4401) {
      window.location.href = "/staff/login";
      return;
    }
    const delay = Math.min(1000 * 2 ** retryCount, 15000);
    retryCount += 1;
    setTimeout(connectSocket, delay);
  });
}

/* ---------- wiring ---------- */

el.refresh.addEventListener("click", () => loadOrders());
el.tableFilter.addEventListener("change", () => {
  tableId = el.tableFilter.value;
  loadOrders();
});
el.enableAlerts.addEventListener("click", enableAlerts);
el.logout.addEventListener("click", async () => {
  try {
    await api("/staff/logout", { method: "POST" });
  } finally {
    window.location.href = "/staff/login";
  }
});
document.addEventListener("click", unlockAudio, { once: true });

setupAlertButton();
setLive(false);
loadTables();
loadOrders();
connectSocket();
setInterval(loadOrders, REFRESH_MS);
