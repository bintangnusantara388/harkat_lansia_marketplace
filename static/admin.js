let adminOrders = [];
let adminProducts = [];
let adminPartners = [];
let activeStatusFilter = "Semua";
let toastTimer = null;

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function rupiah(n) {
  return new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    maximumFractionDigits: 0,
  }).format(Number(n) || 0);
}

function statusClass(status) {
  if (status === "Selesai") return "s-done";
  if (status === "Dibatalkan") return "s-cancel";
  if (status === "Mitra ditugaskan" || status === "Sedang diproses") return "s-progress";
  return "";
}

function toast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("visible"), 3000);
}

function openModal(id) {
  const el = document.getElementById(id);
  if (el) {
    el.classList.add("show");
    document.body.classList.add("modal-open");
  }
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove("show");
  const anyOpen = ["product-modal", "partner-modal"].some((mid) => {
    const m = document.getElementById(mid);
    return m && m.classList.contains("show");
  });
  if (!anyOpen) document.body.classList.remove("modal-open");
}

function backdropClose(event, id) {
  if (event.target.id === id) closeModal(id);
}

/* ---------- Auth ---------- */

async function checkAuth() {
  const res = await fetch("/api/auth/me");
  const data = await res.json();
  if (data.authenticated) {
    showDashboard(data.full_name);
  } else {
    showLogin();
  }
}

function showLogin() {
  document.getElementById("login-view").style.display = "block";
  document.getElementById("dashboard-view").style.display = "none";
  document.getElementById("logout-btn").style.display = "none";
}

function showDashboard(name) {
  document.getElementById("login-view").style.display = "none";
  document.getElementById("dashboard-view").style.display = "block";
  document.getElementById("logout-btn").style.display = "inline-flex";
  document.getElementById("operator-greeting").textContent = `Halo, ${name || "Operator"}`;
  refreshAll();
}

async function parseJsonSafe(res) {
  try {
    return await res.json();
  } catch {
    return {};
  }
}

function setLoginError(msg) {
  const el = document.getElementById("login-error");
  if (!el) return;
  if (msg) {
    el.textContent = msg;
    el.classList.add("show");
  } else {
    el.textContent = "";
    el.classList.remove("show");
  }
}

async function login(event) {
  event.preventDefault();
  setLoginError("");
  const username = document.getElementById("login-user").value.trim();
  const password = document.getElementById("login-pass").value;

  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const data = await parseJsonSafe(res);
    if (!res.ok) {
      const msg = data.error || "Gagal masuk. Periksa username dan kata sandi.";
      setLoginError(msg);
      toast(msg);
      return;
    }
    toast("Berhasil masuk sebagai operator");
    showDashboard(data.full_name);
  } catch {
    setLoginError("Gagal terhubung ke server.");
  }
}

async function logout() {
  await fetch("/api/auth/logout", { method: "POST" });
  toast("Anda telah keluar");
  showLogin();
}

/* ---------- Tabs ---------- */

function switchTab(tab) {
  document.querySelectorAll(".tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tab);
  });
  document.querySelectorAll(".admin-panel").forEach((p) => {
    p.classList.toggle("active", p.id === "tab-" + tab);
  });
}

/* ---------- Data Loading ---------- */

async function refreshAll() {
  await Promise.all([loadStats(), loadPartners(), loadCatalog()]);
  await loadOrders();
}

async function loadStats() {
  const res = await fetch("/api/admin/stats");
  if (res.status === 401) return showLogin();
  const s = await res.json();
  document.getElementById("kpi-total").textContent = s.total_orders;
  document.getElementById("kpi-active").textContent = s.active_orders;
  document.getElementById("kpi-revenue").textContent = rupiah(s.revenue);
  document.getElementById("kpi-partners").textContent = s.available_partners;
}

async function loadPartners() {
  const res = await fetch("/api/partners");
  adminPartners = await res.json();
  const tbody = document.getElementById("partners-tbody");
  tbody.innerHTML = adminPartners
    .map(
      (m) => `
      <tr>
        <td><b>${escapeHtml(m.name)}</b></td>
        <td>${escapeHtml(m.specialty)}</td>
        <td>${escapeHtml(m.area)}</td>
        <td>${escapeHtml(m.phone)}</td>
        <td><span class="status-badge ${m.status === "tersedia" ? "s-done" : "s-progress"}">${escapeHtml(m.status)}</span></td>
        <td>
          <button type="button" class="secondary" style="padding:6px 10px;font-size:12px" onclick="togglePartnerStatus(${m.id}, '${m.status === "tersedia" ? "bertugas" : "tersedia"}')">
            Ubah ke ${m.status === "tersedia" ? "Bertugas" : "Tersedia"}
          </button>
        </td>
      </tr>`
    )
    .join("");
}

async function loadOrders() {
  const params = new URLSearchParams();
  if (activeStatusFilter !== "Semua") {
    params.set("status", activeStatusFilter);
  }
  const qInput = document.getElementById("admin-order-search");
  const q = qInput ? qInput.value.trim() : "";
  if (q) {
    params.set("q", q);
  }
  const qs = params.toString();
  const url = qs ? `/api/orders?${qs}` : "/api/orders";
  const res = await fetch(url);
  adminOrders = await parseJsonSafe(res);
  if (!Array.isArray(adminOrders)) adminOrders = [];

  const container = document.getElementById("admin-orders-list");
  if (!adminOrders.length) {
    container.innerHTML = '<div class="empty">Belum ada pesanan pada kategori status ini.</div>';
    return;
  }

  container.innerHTML = adminOrders
    .map((o) => {
      const statusOptions = (window.ORDER_STATUSES || [])
        .map(
          (st) =>
            `<option value="${escapeHtml(st)}" ${st === o.status ? "selected" : ""}>${escapeHtml(st)}</option>`
        )
        .join("");

      const partnerOptions = [
        '<option value="">-- Belum ditugaskan --</option>',
        ...adminPartners.map(
          (m) =>
            `<option value="${m.id}" ${o.partner_id === m.id ? "selected" : ""}>${escapeHtml(m.name)} (${escapeHtml(m.status)})</option>`
        ),
      ].join("");

      const itemsHtml = (o.items || [])
        .map((it) => `${escapeHtml(it.name)} &times; ${it.qty} (${rupiah(it.subtotal)})`)
        .join(" &bull; ");

      return `
        <article class="order">
          <div class="order-top">
            <div>
              <b>${escapeHtml(o.code)}</b>
              <small style="margin-left:8px;color:var(--muted)">${escapeHtml(o.created)}</small>
            </div>
            <span class="status-badge ${statusClass(o.status)}">${escapeHtml(o.status)}</span>
          </div>
          <div class="order-meta">
            <div>👤 Pemesan: <b>${escapeHtml(o.name)}</b> (${escapeHtml(o.phone)}) ${o.elderly_name ? `| 👵 Lansia: <b>${escapeHtml(o.elderly_name)}</b>` : ""}</div>
            <div>📍 ${escapeHtml(o.address)}</div>
            <div>🛍️ ${itemsHtml} &mdash; <b>Total: ${rupiah(o.total)}</b> (${escapeHtml(o.payment_label)})</div>
            ${o.service_date || o.service_time ? `<div>📅 Jadwal: <b>${escapeHtml(o.service_date)} ${escapeHtml(o.service_time)}</b></div>` : ""}
            ${o.notes ? `<div>📝 Catatan: ${escapeHtml(o.notes)}</div>` : ""}
          </div>
          <div class="admin-order-controls">
            <label>
              Status Pesanan
              <select id="st-${escapeHtml(o.code)}">${statusOptions}</select>
            </label>
            <label>
              Tugaskan Mitra
              <select id="pt-${escapeHtml(o.code)}">${partnerOptions}</select>
            </label>
            <label>
              Catatan Progres (opsional)
              <input id="nt-${escapeHtml(o.code)}" placeholder="Contoh: Mitra dalam perjalanan ke lokasi">
            </label>
            <button type="button" class="primary" onclick="updateOrder('${escapeHtml(o.code)}')">Simpan</button>
          </div>
        </article>`;
    })
    .join("");
}

function filterAdminOrders(status, btn) {
  activeStatusFilter = status;
  document.querySelectorAll("#status-chips .chip").forEach((c) => c.classList.remove("selected"));
  if (btn) btn.classList.add("selected");
  loadOrders();
}

async function updateOrder(code) {
  const status = document.getElementById("st-" + code).value;
  const partnerId = document.getElementById("pt-" + code).value;
  const note = document.getElementById("nt-" + code).value.trim();

  const res = await fetch(`/api/admin/orders/${encodeURIComponent(code)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      status,
      partner_id: partnerId ? Number(partnerId) : null,
      note,
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    toast(data.error || "Gagal memperbarui pesanan");
    return;
  }
  toast(`Pesanan ${code} diperbarui`);
  await Promise.all([loadStats(), loadOrders()]);
}

/* ---------- Catalog CRUD ---------- */

async function loadCatalog() {
  const res = await fetch("/api/products?include_inactive=1");
  adminProducts = await res.json();
  const tbody = document.getElementById("catalog-tbody");
  tbody.innerHTML = adminProducts
    .map(
      (p) => `
      <tr>
        <td><b>${escapeHtml(p.icon)} ${escapeHtml(p.name)}</b></td>
        <td>${p.kind === "service" ? "Jasa" : "Produk"}</td>
        <td>${escapeHtml(p.category)}</td>
        <td>${rupiah(p.price)} / ${escapeHtml(p.unit)}</td>
        <td>${escapeHtml(p.stock_status)}</td>
        <td><span class="status-badge ${p.is_active ? "s-done" : "s-cancel"}">${p.is_active ? "Aktif" : "Nonaktif"}</span></td>
        <td>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="secondary" style="padding:6px 10px;font-size:12px" onclick="openProductModal(${p.id})">Edit</button>
            <button type="button" class="danger-btn" style="padding:6px 10px;font-size:12px" onclick="toggleProductActive(${p.id}, ${!p.is_active})">
              ${p.is_active ? "Nonaktifkan" : "Aktifkan"}
            </button>
          </div>
        </td>
      </tr>`
    )
    .join("");
}

async function toggleProductActive(id, nextActive) {
  const res = await fetch(`/api/admin/products/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ is_active: nextActive }),
  });
  if (res.status === 401) return showLogin();
  if (!res.ok) {
    toast("Gagal mengubah status produk");
    return;
  }
  toast(nextActive ? "Item diaktifkan kembali" : "Item disembunyikan dari katalog");
  await Promise.all([loadStats(), loadCatalog()]);
}

function openProductModal(id = null) {
  const form = document.getElementById("product-form");
  form.reset();
  document.getElementById("prod-id").value = "";

  if (id) {
    const p = adminProducts.find((x) => x.id === id);
    if (!p) return;
    document.getElementById("product-modal-title").textContent = "Edit Produk / Jasa";
    document.getElementById("prod-id").value = p.id;
    document.getElementById("prod-name").value = p.name;
    document.getElementById("prod-category").value = p.category;
    document.getElementById("prod-kind").value = p.kind;
    document.getElementById("prod-icon").value = p.icon;
    document.getElementById("prod-price").value = p.price;
    document.getElementById("prod-unit").value = p.unit;
    document.getElementById("prod-stock").value = p.stock_status;
    document.getElementById("prod-active").value = p.is_active ? "1" : "0";
    document.getElementById("prod-desc").value = p.description;
    document.getElementById("prod-details").value = p.details || "";
  } else {
    document.getElementById("product-modal-title").textContent = "Tambah Produk / Jasa";
  }
  openModal("product-modal");
}

async function saveProduct(event) {
  event.preventDefault();
  const id = document.getElementById("prod-id").value;
  const payload = {
    name: document.getElementById("prod-name").value.trim(),
    category: document.getElementById("prod-category").value.trim(),
    kind: document.getElementById("prod-kind").value,
    icon: document.getElementById("prod-icon").value.trim() || "📦",
    price: Number(document.getElementById("prod-price").value),
    unit: document.getElementById("prod-unit").value.trim(),
    stock_status: document.getElementById("prod-stock").value,
    is_active: document.getElementById("prod-active").value === "1",
    description: document.getElementById("prod-desc").value.trim(),
    details: document.getElementById("prod-details").value.trim(),
  };

  const url = id ? `/api/admin/products/${id}` : "/api/admin/products";
  const method = id ? "PUT" : "POST";

  const res = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    toast(data.error || "Gagal menyimpan katalog");
    return;
  }
  closeModal("product-modal");
  toast(id ? "Katalog diperbarui" : "Item baru ditambahkan ke katalog");
  await Promise.all([loadStats(), loadCatalog()]);
}

/* ---------- Partners CRUD ---------- */

function openPartnerModal() {
  document.getElementById("partner-form").reset();
  openModal("partner-modal");
}

async function savePartner(event) {
  event.preventDefault();
  const payload = {
    name: document.getElementById("partner-name").value.trim(),
    specialty: document.getElementById("partner-specialty").value.trim(),
    phone: document.getElementById("partner-phone").value.trim(),
    area: document.getElementById("partner-area").value.trim() || "Area Layanan Utama",
  };
  const res = await fetch("/api/admin/partners", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    toast(data.error || "Gagal menambahkan mitra");
    return;
  }
  closeModal("partner-modal");
  toast("Mitra baru berhasil ditambahkan");
  await Promise.all([loadStats(), loadPartners(), loadOrders()]);
}

async function togglePartnerStatus(id, nextStatus) {
  const res = await fetch(`/api/admin/partners/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: nextStatus }),
  });
  if (!res.ok) {
    toast("Gagal mengubah status mitra");
    return;
  }
  toast("Status mitra diperbarui");
  await Promise.all([loadStats(), loadPartners(), loadOrders()]);
}

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    ["product-modal", "partner-modal"].forEach(closeModal);
  }
});

checkAuth();
