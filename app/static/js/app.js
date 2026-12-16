/* Customer page: table-session menu, cart, ordering and live tracking. */

const STATUS_LABELS = {
  PENDING: "Pending",
  PREPARING: "Preparing",
  READY: "Ready",
  COMPLETED: "Completed",
  CANCELLED: "Cancelled",
};

const TRACKED_STEPS = ["PENDING", "PREPARING", "READY", "COMPLETED"];
const STORAGE_KEY = "cafe.trackedOrder";
const CATEGORY_ICONS = {
  Coffee: "\u2615",
  Tea: "\ud83c\udf75",
  "Cold Drinks": "\ud83e\uddca",
  Bakery: "\ud83e\udd50",
  Snacks: "\ud83e\udd6a",
};

const state = {
  categories: [],
  items: [],
  activeCategory: null,
  search: "",
  cart: new Map(),
  session: null,
  sessionOrders: [],
  sessionSocket: null,
  sessionRetryTimer: null,
  order: null,
  orderNumber: null,
  socket: null,
  reconnectTimer: null,
  trackerOpen: false,
  submitting: false,
  scannerOpen: false,
  scannerStream: null,
  scanBusy: false,
};

const el = {
  categoryList: document.getElementById("category-list"),
  menuGrid: document.getElementById("menu-grid"),
  menuError: document.getElementById("menu-error"),
  search: document.getElementById("search"),
  tablePrompt: document.getElementById("table-prompt"),
  scanOpen: document.getElementById("scan-open"),
  scanner: document.getElementById("scanner"),
  scannerClose: document.getElementById("scanner-close"),
  scannerHint: document.getElementById("scanner-hint"),
  scannerLive: document.getElementById("scanner-live"),
  scannerVideo: document.getElementById("scanner-video"),
  scannerFallback: document.getElementById("scanner-fallback"),
  scannerPhoto: document.getElementById("scanner-photo"),
  scannerFile: document.getElementById("scanner-file"),
  tableCode: document.getElementById("table-code"),
  tableCodeSubmit: document.getElementById("table-code-submit"),
  scannerError: document.getElementById("scanner-error"),
  tableChip: document.getElementById("table-chip"),
  sessionBanner: document.getElementById("session-banner"),
  sessionTableLabel: document.getElementById("session-table-label"),
  sessionOrdersWrap: document.getElementById("session-orders-wrap"),
  sessionOrdersList: document.getElementById("session-orders"),
  cartList: document.getElementById("cart-list"),
  cartEmpty: document.getElementById("cart-empty"),
  cartCount: document.getElementById("cart-count"),
  cartTotal: document.getElementById("cart-total"),
  orderBar: document.getElementById("order-bar"),
  barCount: document.getElementById("bar-count"),
  barTotal: document.getElementById("bar-total"),
  form: document.getElementById("order-form"),
  customerName: document.getElementById("customer-name"),
  tableNumber: document.getElementById("table-number"),
  notes: document.getElementById("notes"),
  placeOrder: document.getElementById("place-order"),
  formError: document.getElementById("form-error"),
  tracker: document.getElementById("tracker"),
  trackerTitle: document.getElementById("tracker-title"),
  trackerStatus: document.getElementById("tracker-status"),
  trackerMeta: document.getElementById("tracker-meta"),
  trackerTimeline: document.getElementById("tracker-timeline"),
  trackerItems: document.getElementById("tracker-items"),
  trackerTotal: document.getElementById("tracker-total"),
  trackerCancelled: document.getElementById("tracker-cancelled"),
  trackerAlerts: document.getElementById("tracker-alerts"),
  trackerCancel: document.getElementById("tracker-cancel"),
  trackerClose: document.getElementById("tracker-close"),
  trackerDone: document.getElementById("tracker-done"),
  toastStack: document.getElementById("toast-stack"),
};

/* ---------- helpers ---------- */

async function api(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const error = body && body.error ? body.error : null;
    const message = error ? error.message : `Request failed (${response.status})`;
    const failure = new Error(message);
    failure.code = error ? error.code : "REQUEST_FAILED";
    failure.status = response.status;
    throw failure;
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

function formatDateTime(iso) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString([], {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function statusBadge(status) {
  return `<span class="badge badge-${status.toLowerCase()}">${STATUS_LABELS[status] || status}</span>`;
}

function iconFor(item) {
  return CATEGORY_ICONS[item.category?.name] || "\ud83c\udf7d\ufe0f";
}

function showToast(message, variant = "") {
  const toast = document.createElement("div");
  toast.className = `toast ${variant}`.trim();
  toast.textContent = message;
  el.toastStack.append(toast);
  setTimeout(() => toast.remove(), 4200);
}

/* ---------- menu ---------- */

async function loadMenu() {
  el.menuError.textContent = "";
  try {
    const [categories, page] = await Promise.all([
      api("/menu/categories"),
      api("/menu/items?limit=100"),
    ]);
    state.categories = categories;
    state.items = page.items;
    renderCategories();
    renderMenu();
  } catch (error) {
    el.menuError.textContent = `Could not load the menu: ${error.message}`;
  }
}

function renderCategories() {
  const chips = [{ id: null, name: "All" }, ...state.categories];
  el.categoryList.replaceChildren(
    ...chips.map((category) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = `chip${state.activeCategory === category.id ? " active" : ""}`;
      button.textContent = category.name;
      button.addEventListener("click", () => {
        state.activeCategory = category.id;
        renderCategories();
        renderMenu();
      });
      return button;
    })
  );
}

function visibleItems() {
  const term = state.search.trim().toLowerCase();
  return state.items.filter((item) => {
    if (state.activeCategory !== null && item.category.id !== state.activeCategory) {
      return false;
    }
    if (term && !`${item.name} ${item.description || ""}`.toLowerCase().includes(term)) {
      return false;
    }
    return true;
  });
}

function renderMenu() {
  const items = visibleItems();
  if (!items.length) {
    const empty = document.createElement("p");
    empty.className = "muted";
    empty.textContent = "No items match your search.";
    el.menuGrid.replaceChildren(empty);
    return;
  }
  el.menuGrid.replaceChildren(...items.map(menuCard));
}

function menuCard(item) {
  const cartLine = state.cart.get(item.id);
  const card = document.createElement("article");
  card.className = `menu-card${item.is_available ? "" : " unavailable"}`;
  card.innerHTML = `
    <div class="menu-card-top">
      <span class="menu-emoji" aria-hidden="true">${iconFor(item)}</span>
      <span class="price">${money(item.price)}</span>
    </div>
    <h3>${escapeHtml(item.name)}</h3>
    <p class="muted">${escapeHtml(item.description || item.category.name)}</p>
    <div class="menu-card-bottom">
      <span class="badge ${item.is_available ? "badge-ok" : "badge-off"}">
        ${item.is_available ? "Available" : "Sold out"}
      </span>
      <button type="button" class="btn btn-small${cartLine ? " btn-primary" : ""}"
        ${item.is_available ? "" : "disabled"}>
        ${cartLine ? `In cart &middot; ${cartLine.quantity}` : "Add"}
      </button>
    </div>`;
  if (item.is_available) {
    card.querySelector("button").addEventListener("click", () => addToCart(item.id));
  }
  return card;
}

/* ---------- cart ---------- */

function addToCart(itemId) {
  const item = state.items.find((entry) => entry.id === itemId);
  if (!item || !item.is_available) return;
  const line = state.cart.get(itemId) || { item, quantity: 0 };
  if (line.quantity >= 50) {
    showToast("That is the maximum quantity for one item.", "error");
    return;
  }
  line.quantity += 1;
  state.cart.set(itemId, line);
  renderCart();
  renderMenu();
}

function changeQuantity(itemId, delta) {
  const line = state.cart.get(itemId);
  if (!line) return;
  line.quantity += delta;
  if (line.quantity <= 0) {
    state.cart.delete(itemId);
  } else {
    state.cart.set(itemId, line);
  }
  renderCart();
  renderMenu();
}

function renderCart() {
  const lines = [...state.cart.values()];
  el.cartList.replaceChildren(...lines.map(cartLine));
  el.cartEmpty.classList.toggle("hidden", lines.length > 0);

  const count = lines.reduce((sum, line) => sum + line.quantity, 0);
  const total = lines.reduce((sum, line) => sum + Number(line.item.price) * line.quantity, 0);
  const label = `${count} ${count === 1 ? "item" : "items"}`;

  el.cartCount.textContent = label;
  el.cartTotal.textContent = money(total);
  el.barCount.textContent = label;
  el.barTotal.textContent = money(total);
  el.orderBar.classList.toggle("hidden", lines.length === 0);
  document.body.classList.toggle("has-order-bar", lines.length > 0);
  el.placeOrder.disabled = state.submitting || lines.length === 0;
  el.placeOrder.textContent = state.submitting ? "Placing order..." : "Place order";
}

function cartLine(line) {
  const wrapper = document.createElement("div");
  wrapper.className = "cart-line";
  wrapper.innerHTML = `
    <span class="cart-line-name">${escapeHtml(line.item.name)}</span>
    <span class="cart-line-price">${money(line.item.price)}</span>
    <div class="cart-line-controls">
      <div class="qty">
        <button type="button" class="btn btn-icon" data-action="minus" aria-label="Remove one">-</button>
        <span class="qty-value">${line.quantity}</span>
        <button type="button" class="btn btn-icon" data-action="plus" aria-label="Add one">+</button>
      </div>
      <span class="cart-line-price">${money(Number(line.item.price) * line.quantity)}</span>
    </div>`;
  wrapper
    .querySelector('[data-action="minus"]')
    .addEventListener("click", () => changeQuantity(line.item.id, -1));
  wrapper
    .querySelector('[data-action="plus"]')
    .addEventListener("click", () => changeQuantity(line.item.id, 1));
  return wrapper;
}

/* ---------- table session ---------- */

async function loadSession() {
  try {
    const session = await api("/session");
    state.session = session.active ? session : null;
    state.sessionOrders = session.orders || [];
    applySession(session);
  } catch (error) {
    // The menu still works without a table session.
    state.session = null;
    state.sessionOrders = [];
    applySession({ active: false });
  }
}

function applySession(session) {
  const active = Boolean(session.active && session.table);
  el.tableChip.classList.toggle("hidden", !active);
  el.sessionBanner.classList.toggle("hidden", !active);
  el.tableNumber.classList.toggle("hidden", active);
  el.tablePrompt.classList.toggle("hidden", active);

  if (active) {
    el.tableChip.textContent = session.table.label;
    el.sessionTableLabel.textContent = session.table.label;
    if (session.guest_name && !el.customerName.value) {
      el.customerName.value = session.guest_name;
    }
    connectSessionSocket();
  }

  if (session.expired) {
    showToast("Table session expired. Please scan the QR code again.", "error");
  }

  renderSessionOrders();
}

function renderSessionOrders() {
  const active = Boolean(state.session);
  el.sessionOrdersWrap.classList.toggle("hidden", !active || state.sessionOrders.length === 0);
  if (!active) {
    el.sessionOrdersList.replaceChildren();
    return;
  }

  el.sessionOrdersList.replaceChildren(
    ...state.sessionOrders.map((order) => {
      const row = document.createElement("button");
      row.type = "button";
      row.className = "session-order";
      row.innerHTML = `
        <span class="session-order-number">${escapeHtml(order.order_number)}</span>
        ${statusBadge(order.status)}
        <span class="session-order-total">${money(order.total_amount)}</span>`;
      row.addEventListener("click", () => openTracker(order.order_number));
      return row;
    })
  );
}

/* ---------- placing an order ---------- */

async function submitOrder(event) {
  event.preventDefault();
  if (state.submitting || state.cart.size === 0) return;

  state.submitting = true;
  el.formError.textContent = "";
  renderCart();

  const payload = {
    customer_name: el.customerName.value.trim() || null,
    table_number: state.session ? null : el.tableNumber.value.trim() || null,
    notes: el.notes.value.trim() || null,
    items: [...state.cart.values()].map((line) => ({
      menu_item_id: line.item.id,
      quantity: line.quantity,
    })),
  };

  try {
    const order = await api("/orders", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    state.cart.clear();
    state.submitting = false;
    el.form.reset();
    renderCart();
    renderMenu();
    showToast(`Order ${order.order_number} sent to the kitchen.`, "success");
    if (state.session) {
      await loadSession();
    }
    localStorage.setItem(STORAGE_KEY, order.order_number);
    openTracker(order.order_number);
  } catch (error) {
    state.submitting = false;
    if (error.code === "TABLE_SESSION_EXPIRED") {
      el.formError.textContent = "Your table session expired. Please scan the QR code again.";
      await loadSession();
    } else {
      el.formError.textContent = error.message;
    }
    showToast(error.message, "error");
    renderCart();
  }
}

/* ---------- live session updates ---------- */

function connectSessionSocket() {
  if (!state.session || state.sessionSocket) return;
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  const socket = new WebSocket(`${protocol}://${location.host}/ws/session`);
  state.sessionSocket = socket;

  socket.addEventListener("open", () => {
    clearTimeout(state.sessionRetryTimer);
    state.sessionRetryTimer = null;
  });

  socket.addEventListener("message", (event) => {
    let message;
    try {
      message = JSON.parse(event.data);
    } catch {
      return;
    }
    if (message.event === "order.created") {
      loadSession();
    }
    if (message.event === "order.status_changed") {
      const data = message.data;
      loadSession();
      if (state.trackerOpen && data.order_number === state.orderNumber) {
        refreshTrackedOrder();
      }
      if (data.status === "READY") {
        notifyReady(data.order_number, data.table_number);
        showToast(`${data.order_number} is ready for pickup!`, "success");
      }
    }
  });

  socket.addEventListener("close", (event) => {
    state.sessionSocket = null;
    if (event.code === 4401) {
      state.session = null;
      state.sessionOrders = [];
      applySession({ active: false, expired: true });
      return;
    }
    if (state.session) {
      state.sessionRetryTimer = setTimeout(connectSessionSocket, 3000);
    }
  });
}

/* ---------- live tracking ---------- */

async function openTracker(orderNumber) {
  state.trackerOpen = true;
  state.orderNumber = orderNumber;
  el.tracker.classList.remove("hidden");
  document.body.classList.add("no-scroll");
  setupAlertsButton();
  await refreshTrackedOrder();
  if (!state.session) {
    connectTrackerSocket(orderNumber);
  }
}

async function refreshTrackedOrder() {
  if (!state.orderNumber) return;
  try {
    const order = await api(`/orders/${encodeURIComponent(state.orderNumber)}`);
    state.order = order;
    renderTracker(order);
  } catch (error) {
    el.trackerTitle.textContent = state.orderNumber;
    el.trackerStatus.textContent = "Not found";
    el.trackerStatus.className = "badge badge-cancelled";
    el.trackerTimeline.replaceChildren();
    el.trackerItems.innerHTML = `<p class="muted">${escapeHtml(error.message)}</p>`;
    el.trackerCancel.classList.add("hidden");
    localStorage.removeItem(STORAGE_KEY);
  }
}

function renderTracker(order) {
  el.trackerTitle.textContent = order.order_number;
  el.trackerStatus.textContent = STATUS_LABELS[order.status] || order.status;
  el.trackerStatus.className = `badge badge-${order.status.toLowerCase()}`;

  const meta = [];
  if (order.table_number) meta.push(escapeHtml(order.table_number));
  if (order.customer_name) meta.push(escapeHtml(order.customer_name));
  meta.push(`Placed ${formatDateTime(order.created_at)}`);
  el.trackerMeta.innerHTML = meta.map((part) => `<span>${part}</span>`).join("");

  const cancelled = order.status === "CANCELLED";
  el.trackerCancelled.classList.toggle("hidden", !cancelled);
  el.trackerTimeline.classList.toggle("hidden", cancelled);

  if (!cancelled) {
    const reached = new Map();
    for (const entry of order.status_history) {
      reached.set(entry.to_status, entry.changed_at);
    }
    const currentIndex = TRACKED_STEPS.indexOf(order.status);
    el.trackerTimeline.replaceChildren(
      ...TRACKED_STEPS.map((status, index) => {
        const item = document.createElement("li");
        const isDone = index < currentIndex || order.status === "COMPLETED";
        const isCurrent = status === order.status;
        item.className = isDone ? "done" : isCurrent ? "current" : "";
        const time = reached.get(status);
        item.innerHTML = `
          <strong>${STATUS_LABELS[status]}</strong>
          <small>${time ? formatTime(time) : status === "PENDING" ? "Confirmed" : "Waiting"}</small>`;
        return item;
      })
    );
  }

  el.trackerItems.innerHTML = order.items
    .map(
      (line) => `
      <div class="order-line">
        <span><span class="qty-label">${line.quantity}&times;</span> ${escapeHtml(line.name)}</span>
        <span>${money(line.line_total)}</span>
      </div>`
    )
    .join("");
  el.trackerTotal.textContent = money(order.total_amount);

  const cancellable =
    Boolean(state.session) &&
    ["PENDING", "PREPARING", "READY"].includes(order.status);
  el.trackerCancel.classList.toggle("hidden", !cancellable);
  el.trackerDone.textContent = order.status === "COMPLETED" ? "Done" : "Close";
}

function connectTrackerSocket(orderNumber) {
  closeTrackerSocket();
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  const socket = new WebSocket(`${protocol}://${location.host}/ws/orders/${orderNumber}`);
  state.socket = socket;

  socket.addEventListener("message", (event) => {
    let message;
    try {
      message = JSON.parse(event.data);
    } catch {
      return;
    }
    if (
      message.event === "order.status_changed" &&
      message.data.order_number === orderNumber
    ) {
      refreshTrackedOrder();
      if (message.data.status === "READY") {
        notifyReady(message.data.order_number, message.data.table_number);
        showToast("Your order is ready for pickup!", "success");
      }
    }
  });

  socket.addEventListener("close", () => {
    if (state.trackerOpen && state.orderNumber === orderNumber) {
      state.reconnectTimer = setTimeout(() => connectTrackerSocket(orderNumber), 3000);
    }
  });
}

function closeTrackerSocket() {
  clearTimeout(state.reconnectTimer);
  state.reconnectTimer = null;
  if (state.socket) {
    state.socket.onclose = null;
    state.socket.close();
    state.socket = null;
  }
}

function closeTracker() {
  state.trackerOpen = false;
  closeTrackerSocket();
  el.tracker.classList.add("hidden");
  document.body.classList.remove("no-scroll");
  localStorage.removeItem(STORAGE_KEY);
  state.order = null;
  state.orderNumber = null;
}

async function cancelOrder() {
  if (!state.orderNumber) return;
  if (!window.confirm("Cancel this order? This cannot be undone.")) return;
  el.trackerCancel.disabled = true;
  try {
    await api(`/orders/${state.orderNumber}/cancel`, { method: "POST" });
    showToast("Order cancelled.", "error");
    await refreshTrackedOrder();
    if (state.session) await loadSession();
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    el.trackerCancel.disabled = false;
  }
}

/* ---------- ready notifications ---------- */

function setupAlertsButton() {
  const supported = "Notification" in window;
  const alreadyOn = supported && Notification.permission === "granted";
  el.trackerAlerts.classList.toggle("hidden", !supported || alreadyOn);
  el.trackerAlerts.textContent = "Notify me when ready";
}

async function enableAlerts() {
  if (!("Notification" in window)) return;
  try {
    const permission = await Notification.requestPermission();
    if (permission === "granted") {
      el.trackerAlerts.classList.add("hidden");
      showToast("Ready alerts are on for this browser.", "success");
    } else if (permission === "denied") {
      el.trackerAlerts.classList.add("hidden");
      showToast("Notifications are blocked in browser settings.", "error");
    }
  } catch {
    /* older browsers */
  }
}

function notifyReady(orderNumber, tableLabel) {
  if (!("Notification" in window) || Notification.permission !== "granted") return;
  const where = tableLabel ? ` at ${tableLabel}` : "";
  try {
    new Notification("Your order is ready", {
      body: `${orderNumber} is ready for pickup${where}.`,
      tag: orderNumber,
    });
  } catch {
    /* some mobile browsers require an installed PWA */
  }
  if (navigator.vibrate) navigator.vibrate([160, 80, 160]);
}

/* ---------- QR scanner ---------- */

function scannerCanvas() {
  const canvas = document.createElement("canvas");
  return canvas;
}

function openScanner() {
  state.scannerOpen = true;
  el.scanner.classList.remove("hidden");
  document.body.classList.add("no-scroll");
  el.scannerError.textContent = "";
  el.scannerHint.textContent = "Point the camera at the QR card on your table.";
  el.scannerLive.classList.add("hidden");
  el.scannerFallback.classList.add("hidden");

  const liveSupported =
    window.isSecureContext &&
    navigator.mediaDevices &&
    typeof navigator.mediaDevices.getUserMedia === "function";

  if (liveSupported) {
    el.scannerLive.classList.remove("hidden");
    startLiveScanner();
  } else {
    el.scannerFallback.classList.remove("hidden");
    el.scannerHint.textContent = "Take a photo of the QR card, or type its code.";
  }
}

function closeScanner() {
  state.scannerOpen = false;
  stopLiveScanner();
  el.scanner.classList.add("hidden");
  document.body.classList.remove("no-scroll");
  el.scannerFile.value = "";
}

async function startLiveScanner() {
  try {
    state.scannerStream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: "environment" } },
      audio: false,
    });
    el.scannerVideo.srcObject = state.scannerStream;
    await el.scannerVideo.play();
    state.scanBusy = true;
    requestAnimationFrame(scanVideoFrame);
  } catch {
    stopLiveScanner();
    el.scannerLive.classList.add("hidden");
    el.scannerFallback.classList.remove("hidden");
    el.scannerHint.textContent = "Camera unavailable. Take a photo of the QR card instead.";
    el.scannerError.textContent =
      "Live camera could not start. Allow camera access, take a photo, or type the code.";
  }
}

function scanVideoFrame() {
  if (!state.scannerOpen || !state.scanBusy) return;
  const video = el.scannerVideo;

  if (video.readyState >= 2 && video.videoWidth) {
    if (typeof window.jsQR !== "function") {
      el.scannerError.textContent = "QR decoder did not load. Type the table code instead.";
      state.scanBusy = false;
      return;
    }

    const scale = Math.min(1, 720 / video.videoWidth);
    const canvas = scannerCanvas();
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    const context = canvas.getContext("2d", { willReadFrequently: true });
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height);
    const result = window.jsQR(pixels.data, pixels.width, pixels.height, {
      inversionAttempts: "dontInvert",
    });
    if (result && result.data) {
      const matched = handleScanResult(result.data);
      if (matched) return;
    }
  }

  requestAnimationFrame(scanVideoFrame);
}

function stopLiveScanner() {
  state.scanBusy = false;
  if (state.scannerStream) {
    state.scannerStream.getTracks().forEach((track) => track.stop());
    state.scannerStream = null;
  }
  el.scannerVideo.srcObject = null;
}

function scanPhoto(file) {
  if (!file) return;
  el.scannerError.textContent = "";

  if (typeof window.jsQR !== "function") {
    el.scannerError.textContent = "QR decoder did not load. Type the table code instead.";
    return;
  }

  const objectUrl = URL.createObjectURL(file);
  const image = new Image();

  image.onload = () => {
    const scale = Math.min(1, 1400 / Math.max(image.width, image.height));
    const canvas = scannerCanvas();
    canvas.width = Math.round(image.width * scale);
    canvas.height = Math.round(image.height * scale);
    const context = canvas.getContext("2d", { willReadFrequently: true });
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height);
    URL.revokeObjectURL(objectUrl);

    const result = window.jsQR(pixels.data, pixels.width, pixels.height);
    if (result && result.data) {
      handleScanResult(result.data);
    } else {
      el.scannerError.textContent =
        "No QR code found in that photo. Try again, or type the code.";
    }
    el.scannerFile.value = "";
  };

  image.onerror = () => {
    URL.revokeObjectURL(objectUrl);
    el.scannerFile.value = "";
    el.scannerError.textContent = "Could not read that photo. Try again.";
  };

  image.src = objectUrl;
}

function handleScanResult(text) {
  let path = null;
  try {
    const url = new URL(text, window.location.origin);
    const match = url.pathname.match(/^\/t\/([a-z0-9]{4,16})\/?$/i);
    if (match) path = `/t/${match[1].toLowerCase()}`;
  } catch {
    path = null;
  }

  if (!path) {
    el.scannerError.textContent = "That QR code is not an ADA Corporation table code.";
    return false;
  }

  stopLiveScanner();
  state.scannerOpen = false;
  window.location.assign(path);
  return true;
}

function submitTableCode() {
  const code = el.tableCode.value.trim().toLowerCase();
  if (!/^[a-z0-9]{4,16}$/.test(code)) {
    el.scannerError.textContent = "Enter the 6-character code printed under the QR.";
    return;
  }
  window.location.assign(`/t/${code}`);
}

/* ---------- wiring ---------- */

el.search.addEventListener("input", () => {
  state.search = el.search.value;
  renderMenu();
});

el.scanOpen.addEventListener("click", openScanner);
el.scannerClose.addEventListener("click", closeScanner);
el.scanner.addEventListener("click", (event) => {
  if (event.target === el.scanner) closeScanner();
});
el.scannerPhoto.addEventListener("click", () => el.scannerFile.click());
el.scannerFile.addEventListener("change", () => scanPhoto(el.scannerFile.files[0]));
el.tableCodeSubmit.addEventListener("click", submitTableCode);
el.tableCode.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    submitTableCode();
  }
});

el.form.addEventListener("submit", submitOrder);
el.customerName.addEventListener("input", () => (el.formError.textContent = ""));
el.tableNumber.addEventListener("input", () => (el.formError.textContent = ""));
el.notes.addEventListener("input", () => (el.formError.textContent = ""));
el.trackerAlerts.addEventListener("click", enableAlerts);
el.trackerClose.addEventListener("click", closeTracker);
el.trackerDone.addEventListener("click", closeTracker);
el.trackerCancel.addEventListener("click", cancelOrder);
el.tracker.addEventListener("click", (event) => {
  if (event.target === el.tracker) closeTracker();
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (state.scannerOpen) closeScanner();
  else if (state.trackerOpen) closeTracker();
});

renderCart();
Promise.all([loadMenu(), loadSession()]).then(() => {
  const remembered = localStorage.getItem(STORAGE_KEY);
  if (remembered) openTracker(remembered);
});
