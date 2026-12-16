/* Staff QR page: list tables, add/toggle, clear sessions and print. */

const el = {
  grid: document.getElementById("qr-grid"),
  form: document.getElementById("add-table-form"),
  label: document.getElementById("new-table-label"),
  print: document.getElementById("print"),
  logout: document.getElementById("logout"),
  error: document.getElementById("tables-error"),
  toastStack: document.getElementById("toast-stack"),
};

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

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function showToast(message, variant = "") {
  const toast = document.createElement("div");
  toast.className = `toast ${variant}`.trim();
  toast.textContent = message;
  el.toastStack.append(toast);
  setTimeout(() => toast.remove(), 4200);
}

function tableCard(table) {
  const qr = `/api/tables/${encodeURIComponent(table.code)}/qr.png`;
  return `
    <article class="qr-card${table.is_active ? "" : " inactive"}">
      <div class="qr-card-head">
        <h3>${escapeHtml(table.label)}</h3>
        <span class="badge ${table.is_active ? "badge-ok" : "badge-off"}">
          ${table.is_active ? "Active" : "Inactive"}
        </span>
      </div>
      <img class="qr-image" src="${qr}" alt="QR code for ${escapeHtml(table.label)}" />
      <p class="qr-url">${escapeHtml(table.scan_url || "")}</p>
      <p class="qr-code">Table code: <strong>${escapeHtml(table.code)}</strong></p>
      <div class="qr-actions no-print">
        <button class="btn btn-small" data-action="toggle" data-code="${table.code}">
          ${table.is_active ? "Deactivate" : "Activate"}
        </button>
        <button class="btn btn-small btn-danger" data-action="clear" data-code="${table.code}">
          Clear sessions
        </button>
      </div>
    </article>`;
}

async function loadTables() {
  el.error.textContent = "";
  try {
    const tables = await api("/tables");
    el.grid.innerHTML = tables.map(tableCard).join("");
  } catch (error) {
    el.error.textContent = `Could not load tables: ${error.message}`;
  }
}

async function toggleTable(code, button) {
  button.disabled = true;
  try {
    const tables = await api("/tables");
    const table = tables.find((entry) => entry.code === code);
    await api(`/tables/${encodeURIComponent(code)}`, {
      method: "PATCH",
      body: JSON.stringify({ is_active: !table.is_active }),
    });
    await loadTables();
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    button.disabled = false;
  }
}

async function clearSessions(code) {
  if (!window.confirm("Close all open customer sessions at this table?")) return;
  try {
    const result = await api(`/tables/${encodeURIComponent(code)}/clear`, {
      method: "POST",
    });
    showToast(`Closed ${result.closed_sessions} session(s).`, "success");
  } catch (error) {
    showToast(error.message, "error");
  }
}

el.grid.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const code = button.dataset.code;
  if (button.dataset.action === "toggle") toggleTable(code, button);
  if (button.dataset.action === "clear") clearSessions(code);
});

el.form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const label = el.label.value.trim();
  if (!label) return;
  try {
    await api("/tables", {
      method: "POST",
      body: JSON.stringify({ label }),
    });
    el.form.reset();
    showToast(`${label} added.`, "success");
    await loadTables();
  } catch (error) {
    el.error.textContent = error.message;
  }
});

el.print.addEventListener("click", () => window.print());

el.logout.addEventListener("click", async () => {
  try {
    await api("/staff/logout", { method: "POST" });
  } finally {
    window.location.href = "/staff/login";
  }
});

loadTables();
