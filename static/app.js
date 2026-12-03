const STORAGE_CART = "harkat_cart_v2";
const STORAGE_ORDERS = "harkat_order_codes_v2";
const STORAGE_SENIOR = "harkat_senior_mode";

let products = Array.isArray(window.INITIAL_PRODUCTS) ? window.INITIAL_PRODUCTS : [];
let cart = loadStorage(STORAGE_CART, []);
let myOrderCodes = loadStorage(STORAGE_ORDERS, []);
let activeKind = "all";
let activeCategory = "Semua";
let toastTimer = null;

function loadStorage(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function saveStorage(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // ignore quota errors
  }
}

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

/* ---------- Senior Accessibility Mode ---------- */

function applySeniorMode(enabled) {
  document.body.classList.toggle("senior-mode", enabled);
  const btn = document.getElementById("senior-toggle");
  if (btn) {
    btn.classList.toggle("active-toggle", enabled);
    btn.setAttribute("aria-pressed", String(enabled));
    btn.innerHTML = enabled
      ? 'A+ <span class="hide-xs">Lansia Aktif</span>'
      : 'A+ <span class="hide-xs">Mode Lansia</span>';
  }
}

function toggleSeniorMode() {
  const next = !document.body.classList.contains("senior-mode");
  applySeniorMode(next);
  saveStorage(STORAGE_SENIOR, next);
  toast(next ? "Mode Lansia diaktifkan (teks besar & kontras tinggi)" : "Mode tampilan standar diaktifkan");
}

/* ---------- Catalog Rendering ---------- */

function buildCategoryChips() {
  const filteredByKind = products.filter((p) => activeKind === "all" || p.kind === activeKind);
  const categories = ["Semua", ...new Set(filteredByKind.map((p) => p.category))];
  if (!categories.includes(activeCategory)) {
    activeCategory = "Semua";
  }

  const container = document.getElementById("chips");
  container.innerHTML = categories
    .map(
      (cat) =>
        `<button type="button" class="chip ${cat === activeCategory ? "selected" : ""}" data-category="${escapeHtml(cat)}">${escapeHtml(cat)}</button>`
    )
    .join("");

  container.querySelectorAll(".chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeCategory = btn.dataset.category;
      buildCategoryChips();
      renderProducts();
    });
  });
}

function filterKind(kind) {
  activeKind = kind;
  activeCategory = "Semua";
  document.querySelectorAll(".quick-card").forEach((el) => el.classList.remove("active"));
  const target = document.getElementById("f-" + kind);
  if (target) target.classList.add("active");
  buildCategoryChips();
  renderProducts();
}

function getCartQty(productId) {
  const found = cart.find((x) => x.id === productId);
  return found ? found.qty : 0;
}

function renderProducts() {
  const query = (document.getElementById("search").value || "").trim().toLowerCase();
  const sortBy = document.getElementById("sort-by").value;

  let rows = products.filter((p) => {
    const matchKind = activeKind === "all" || p.kind === activeKind;
    const matchCat = activeCategory === "Semua" || p.category === activeCategory;
    const hay = `${p.name} ${p.description} ${p.details || ""} ${p.category}`.toLowerCase();
    return matchKind && matchCat && hay.includes(query);
  });

  if (sortBy === "price-asc") rows = [...rows].sort((a, b) => a.price - b.price);
  if (sortBy === "price-desc") rows = [...rows].sort((a, b) => b.price - a.price);
  if (sortBy === "rating-desc") rows = [...rows].sort((a, b) => (b.rating || 0) - (a.rating || 0));

  const grid = document.getElementById("products");
  if (!rows.length) {
    grid.innerHTML =
      '<div class="empty" style="grid-column:1/-1">Belum ada produk atau layanan yang cocok dengan pencarian Anda.</div>';
    return;
  }

  grid.innerHTML = rows
    .map((p) => {
      const inCart = getCartQty(p.id);
      const isUnavailable = p.stock_status === "unavailable";
      const stockBadge =
        p.stock_status === "limited"
          ? '<span class="stock-tag limited">Terbatas</span>'
          : isUnavailable
          ? '<span class="stock-tag unavailable">Habis</span>'
          : "";

      let actionHtml = "";
      if (isUnavailable) {
        actionHtml = '<button type="button" class="add-btn" disabled>Tidak tersedia</button>';
      } else if (inCart > 0) {
        actionHtml = `
          <div class="card-qty" aria-label="Jumlah di keranjang">
            <button type="button" onclick="changeQty(${p.id}, -1)" aria-label="Kurangi jumlah">−</button>
            <b>${inCart}</b>
            <button type="button" onclick="changeQty(${p.id}, 1)" aria-label="Tambah jumlah">＋</button>
          </div>`;
      } else {
        actionHtml = `<button type="button" class="add-btn" onclick="addToCart(${p.id})">＋ Tambah</button>`;
      }

      return `
        <article class="product">
          <div class="product-icon" onclick="openDetail(${p.id})" title="Lihat detail ${escapeHtml(p.name)}">
            <span class="badge-rating">★ ${Number(p.rating || 4.8).toFixed(1)}</span>
            <span aria-hidden="true">${escapeHtml(p.icon)}</span>
            <span class="badge-kind ${p.kind === "service" ? "service" : ""}">${p.kind === "service" ? "JASA" : "PRODUK"}</span>
          </div>
          <div class="product-body">
            <div class="product-meta">
              <small>${escapeHtml(p.category)}</small>
              ${stockBadge}
            </div>
            <h3 onclick="openDetail(${p.id})">${escapeHtml(p.name)}</h3>
            <p>${escapeHtml(p.description)}</p>
            <div class="buy-row">
              <div>
                <b>${rupiah(p.price)}</b>
                <small>/ ${escapeHtml(p.unit)}</small>
              </div>
              ${actionHtml}
            </div>
          </div>
        </article>`;
    })
    .join("");
}

function openDetail(productId) {
  const p = products.find((x) => x.id === productId);
  if (!p) return;
  document.getElementById("detail-category").textContent = `${p.kind === "service" ? "LAYANAN JASA" : "PRODUK KEBUTUHAN"} • ${p.category}`;
  document.getElementById("detail-title").textContent = p.name;

  const isUnavailable = p.stock_status === "unavailable";
  document.getElementById("detail-body").innerHTML = `
    <div class="detail-hero">
      <span class="badge-rating">★ ${Number(p.rating || 4.8).toFixed(1)}</span>
      <span>${escapeHtml(p.icon)}</span>
      <span class="badge-kind ${p.kind === "service" ? "service" : ""}">${p.kind === "service" ? "JASA TERVERIFIKASI" : "PRODUK PILIHAN"}</span>
    </div>
    <div class="detail-price">${rupiah(p.price)} <small>/ ${escapeHtml(p.unit)}</small></div>
    <p style="margin:0;color:var(--muted)">${escapeHtml(p.description)}</p>
    <div class="detail-box">
      <strong>Rincian &amp; standar layanan:</strong><br>
      ${escapeHtml(p.details || p.description)}
    </div>
    <button type="button" class="primary full" ${isUnavailable ? "disabled" : ""} onclick="addToCart(${p.id}); closeModal('detail-modal');">
      ${isUnavailable ? "Sedang tidak tersedia" : "＋ Masukkan ke keranjang"}
    </button>
  `;
  openModal("detail-modal");
}

/* ---------- Partners ---------- */

async function loadPartners() {
  try {
    const res = await fetch("/api/partners");
    if (!res.ok) return;
    const partners = await res.json();
    const grid = document.getElementById("partners-grid");
    if (!partners.length) {
      grid.innerHTML = '<div class="empty">Belum ada data mitra.</div>';
      return;
    }
    grid.innerHTML = partners
      .slice(0, 4)
      .map(
        (m) => `
        <article class="partner-card">
          <b>${escapeHtml(m.name)}</b>
          <small>${escapeHtml(m.specialty)}</small>
          <small>📍 ${escapeHtml(m.area)}</small>
          <div class="partner-badges">
            <span style="color:var(--green)">${m.verified ? "✓ Terverifikasi" : "Mitra"} &bull; ★ ${Number(m.rating).toFixed(1)}</span>
            <span class="status-badge ${m.status === "tersedia" ? "s-done" : "s-progress"}">${escapeHtml(m.status)}</span>
          </div>
        </article>`
      )
      .join("");
  } catch {
    // silent fallback
  }
}

/* ---------- Cart & Checkout ---------- */

function syncCart() {
  // Drop items no longer in active catalog
  cart = cart.filter((item) => products.some((p) => p.id === item.id));
  saveStorage(STORAGE_CART, cart);

  const count = cart.reduce((sum, item) => sum + item.qty, 0);
  document.getElementById("cart-count").textContent = count;
  const mobileBadge = document.getElementById("mobile-cart-count");
  if (mobileBadge) {
    mobileBadge.textContent = count;
    mobileBadge.classList.toggle("has-items", count > 0);
  }

  let subtotal = 0;
  let hasService = false;

  const linesHtml = cart
    .map((item) => {
      const p = products.find((x) => x.id === item.id);
      if (!p) return "";
      const lineTotal = p.price * item.qty;
      subtotal += lineTotal;
      if (p.kind === "service") hasService = true;
      return `
        <div class="cart-line">
          <div>
            <b>${escapeHtml(p.name)}</b>
            <small>${rupiah(p.price)} / ${escapeHtml(p.unit)} &bull; Subtotal ${rupiah(lineTotal)}</small>
          </div>
          <div class="qty">
            <button type="button" onclick="changeQty(${p.id}, -1)" aria-label="Kurangi">−</button>
            <b>${item.qty}</b>
            <button type="button" onclick="changeQty(${p.id}, 1)" aria-label="Tambah">＋</button>
          </div>
        </div>`;
    })
    .join("");

  document.getElementById("cart-items").innerHTML =
    linesHtml || '<p class="empty">Keranjang masih kosong. Pilih produk atau jasa dari katalog terlebih dahulu.</p>';

  const fee = subtotal === 0 ? 0 : subtotal >= 150000 ? 0 : 10000;
  const total = subtotal + fee;
  document.getElementById("cart-subtotal").textContent = rupiah(subtotal);
  document.getElementById("cart-fee").textContent = subtotal === 0 ? "Rp0" : fee === 0 ? "GRATIS" : rupiah(fee);
  document.getElementById("cart-total").textContent = rupiah(total);

  const promoEl = document.getElementById("cart-promo");
  if (subtotal === 0) {
    promoEl.textContent = "";
  } else if (fee === 0) {
    promoEl.textContent = "🎉 Selamat! Anda mendapat gratis biaya antar / koordinasi.";
  } else {
    promoEl.textContent = `Tambah ${rupiah(150000 - subtotal)} lagi untuk gratis biaya antar / koordinasi.`;
  }

  // Show scheduling box when a service is in the cart
  const scheduleBox = document.getElementById("schedule-box");
  if (scheduleBox) {
    scheduleBox.style.display = hasService ? "block" : "none";
  }

  renderProducts();
}

function addToCart(id) {
  const existing = cart.find((x) => x.id === id);
  if (existing) {
    existing.qty = Math.min(99, existing.qty + 1);
  } else {
    cart.push({ id, qty: 1 });
  }
  syncCart();
  toast("Ditambahkan ke keranjang");
}

function changeQty(id, delta) {
  const item = cart.find((x) => x.id === id);
  if (!item) return;
  item.qty += delta;
  if (item.qty <= 0) {
    cart = cart.filter((x) => x.id !== id);
  } else if (item.qty > 99) {
    item.qty = 99;
  }
  syncCart();
}

function openCart() {
  syncCart();
  const dateInput = document.getElementById("service-date");
  if (dateInput && !dateInput.value) {
    dateInput.min = new Date().toISOString().split("T")[0];
  }
  openModal("cart-modal");
}

async function parseJsonSafe(res) {
  try {
    return await res.json();
  } catch {
    return {};
  }
}

function setCheckoutError(msg) {
  const el = document.getElementById("checkout-error");
  if (!el) return;
  if (msg) {
    el.textContent = msg;
    el.classList.add("show");
  } else {
    el.textContent = "";
    el.classList.remove("show");
  }
}

async function checkout(event) {
  event.preventDefault();
  setCheckoutError("");
  if (!cart.length) {
    setCheckoutError("Keranjang masih kosong. Pilih produk atau jasa terlebih dahulu.");
    toast("Keranjang masih kosong");
    return;
  }

  const submitBtn = document.getElementById("checkout-submit");
  submitBtn.disabled = true;
  submitBtn.textContent = "Memproses pesanan...";

  try {
    const payload = {
      items: cart,
      name: document.getElementById("buyer-name").value.trim(),
      phone: document.getElementById("buyer-phone").value.trim(),
      elderly_name: document.getElementById("elderly-name").value.trim(),
      address: document.getElementById("buyer-address").value.trim(),
      service_date: document.getElementById("service-date").value,
      service_time: document.getElementById("service-time").value,
      payment_method: document.getElementById("payment-method").value,
      notes: document.getElementById("buyer-notes").value.trim(),
    };

    const res = await fetch("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await parseJsonSafe(res);
    if (!res.ok) {
      const errMsg = data.error || "Pesanan gagal dibuat. Periksa kembali data Anda.";
      setCheckoutError(errMsg);
      toast(errMsg);
      return;
    }

    if (!myOrderCodes.includes(data.code)) {
      myOrderCodes.unshift(data.code);
      myOrderCodes = myOrderCodes.slice(0, 30);
      saveStorage(STORAGE_ORDERS, myOrderCodes);
    }

    cart = [];
    syncCart();
    document.getElementById("checkout-form").reset();
    setCheckoutError("");
    closeModal("cart-modal");
    toast("Pesanan berhasil dibuat: " + data.code);
    openOrders();
  } catch {
    setCheckoutError("Gagal terhubung ke server. Pastikan koneksi aktif lalu coba lagi.");
    toast("Gagal terhubung ke server");
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "Buat pesanan sekarang";
  }
}

/* ---------- Orders & Tracking ---------- */

function buildOrderCardHtml(o) {
  const scheduleInfo =
    o.service_date || o.service_time
      ? `<div>📅 Jadwal layanan: <b>${escapeHtml(o.service_date || "-")} ${escapeHtml(o.service_time || "")}</b></div>`
      : "";
  const elderlyInfo = o.elderly_name
    ? `<div>👵 Penerima lansia: <b>${escapeHtml(o.elderly_name)}</b></div>`
    : "";
  const partnerHtml = o.partner
    ? `<div class="order-partner">🤝 Mitra ditugaskan: ${escapeHtml(o.partner.name)} (${escapeHtml(o.partner.specialty)}) &bull; Telp: ${escapeHtml(o.partner.phone)}</div>`
    : "";

  const itemsHtml = (o.items || [])
    .map(
      (it) =>
        `<div>${escapeHtml(it.name)} &times; ${it.qty} <span style="float:right">${rupiah(it.subtotal)}</span></div>`
    )
    .join("");

  const logsHtml = (o.logs || [])
    .map(
      (lg) => `
        <div class="timeline-item">
          <b>${escapeHtml(lg.status)}</b>
          <small>${escapeHtml(lg.time)} &mdash; ${escapeHtml(lg.note)}</small>
        </div>`
    )
    .join("");

  const waText = encodeURIComponent(
    `Halo HARKAT LANSIA, saya ingin konfirmasi pesanan ${o.code} atas nama ${o.name} (Total: ${rupiah(o.total)}).`
  );

  return `
    <article class="order">
      <div class="order-top">
        <b>${escapeHtml(o.code)}</b>
        <span class="status-badge ${statusClass(o.status)}">${escapeHtml(o.status)}</span>
      </div>
      <div class="order-meta">
        <div>🕒 ${escapeHtml(o.created)} &bull; Pemesan: <b>${escapeHtml(o.name)}</b> (${escapeHtml(o.phone)})</div>
        ${elderlyInfo}
        ${scheduleInfo}
        <div>📍 ${escapeHtml(o.address)}</div>
        <div>💳 ${escapeHtml(o.payment_label || o.payment_method)}</div>
        ${o.notes ? `<div>📝 Catatan: ${escapeHtml(o.notes)}</div>` : ""}
      </div>
      ${partnerHtml}
      <div class="order-items-list">
        ${itemsHtml}
        <div style="border-top:1px dashed var(--line);margin-top:6px;padding-top:6px">
          Biaya antar/koordinasi <span style="float:right">${o.service_fee ? rupiah(o.service_fee) : "GRATIS"}</span>
        </div>
        <div style="font-weight:800;color:var(--wine)">
          Total <span style="float:right">${rupiah(o.total)}</span>
        </div>
      </div>
      <div class="timeline">${logsHtml}</div>
      <div class="order-actions">
        <a class="secondary" style="padding:7px 12px;font-size:12px" target="_blank" rel="noopener" href="https://wa.me/?text=${waText}">
          💬 Bagikan ke WhatsApp
        </a>
        ${
          o.can_cancel
            ? `<button type="button" class="danger-btn" onclick="cancelOrder('${escapeHtml(o.code)}')">Batalkan pesanan</button>`
            : ""
        }
      </div>
    </article>`;
}

async function fetchAndRenderOrders(query = "", showAll = false) {
  const listEl = document.getElementById("orders-list");
  listEl.innerHTML = '<div class="empty">Memuat daftar pesanan...</div>';

  let url = "/api/orders";
  const q = query.trim();
  if (q) {
    url += "?q=" + encodeURIComponent(q);
  } else if (!showAll && myOrderCodes.length) {
    url += "?codes=" + encodeURIComponent(myOrderCodes.join(","));
  }

  try {
    const res = await fetch(url);
    let orders = await parseJsonSafe(res);
    if (!Array.isArray(orders)) orders = [];

    // Fallback to all recent orders if saved localStorage codes no longer exist
    if (!q && !showAll && myOrderCodes.length && !orders.length) {
      const allRes = await fetch("/api/orders");
      const allOrders = await parseJsonSafe(allRes);
      if (Array.isArray(allOrders) && allOrders.length) {
        orders = allOrders;
      }
    }

    if (!orders.length) {
      listEl.innerHTML = q
        ? '<div class="empty">Pesanan dengan kata kunci tersebut tidak ditemukan.</div>'
        : '<div class="empty">Belum ada pesanan. Pesanan yang Anda buat akan muncul di sini dan dapat dilacak kapan saja.</div>';
      return;
    }
    listEl.innerHTML = orders.map(buildOrderCardHtml).join("");
  } catch {
    listEl.innerHTML = '<div class="empty">Gagal memuat pesanan. Coba beberapa saat lagi.</div>';
  }
}

function openOrders() {
  openModal("orders-modal");
  fetchAndRenderOrders(document.getElementById("track-query").value);
}

function searchOrder(event) {
  event.preventDefault();
  fetchAndRenderOrders(document.getElementById("track-query").value);
}

function resetOrderSearch() {
  document.getElementById("track-query").value = "";
  fetchAndRenderOrders("", true);
}

async function cancelOrder(code) {
  if (!confirm(`Yakin ingin membatalkan pesanan ${code}?`)) return;
  try {
    const res = await fetch(`/api/orders/${encodeURIComponent(code)}/cancel`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reason: "Dibatalkan langsung oleh pemesan melalui aplikasi." }),
    });
    const data = await res.json();
    if (!res.ok) {
      toast(data.error || "Gagal membatalkan pesanan");
      return;
    }
    toast(`Pesanan ${code} berhasil dibatalkan`);
    fetchAndRenderOrders(document.getElementById("track-query").value);
  } catch {
    toast("Terjadi kesalahan saat membatalkan pesanan");
  }
}

/* ---------- Modal Helpers ---------- */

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
  const anyOpen = ["detail-modal", "cart-modal", "orders-modal"].some((mid) => {
    const m = document.getElementById(mid);
    return m && m.classList.contains("show");
  });
  if (!anyOpen) document.body.classList.remove("modal-open");
}

function backdropClose(event, id) {
  if (event.target.id === id) closeModal(id);
}

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    ["detail-modal", "cart-modal", "orders-modal"].forEach(closeModal);
  }
});

/* ---------- Bootstrap ---------- */

applySeniorMode(Boolean(loadStorage(STORAGE_SENIOR, false)));
buildCategoryChips();
syncCart();
loadPartners();
