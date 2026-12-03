import os
import re
import socket
import uuid
from functools import wraps
from pathlib import Path
from flask import Flask, jsonify, render_template, request, session
from werkzeug.security import check_password_hash

from db import (
    CANCELLABLE_STATUSES,
    ORDER_STATUSES,
    PAYMENT_METHODS,
    get_db,
    get_db_path,
    init_db,
    now_str,
    serialize_order,
    serialize_partner,
    serialize_product,
)

BASE_DIR = Path(__file__).resolve().parent
app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static"),
)
app.secret_key = os.environ.get("SECRET_KEY", "harkat-lansia-dev-secret-change-in-prod")
app.config["JSON_SORT_KEYS"] = False

init_db()


@app.before_request
def ensure_db_exists():
    if not get_db_path().exists():
        init_db()

PHONE_RE = re.compile(r"^(\+?62|0)[0-9]{8,14}$")


def normalize_phone(raw: str) -> str:
    cleaned = re.sub(r"[\s\-().]+", "", (raw or "").strip())
    if cleaned.startswith("+62"):
        cleaned = "0" + cleaned[3:]
    elif cleaned.startswith("62") and len(cleaned) >= 10:
        cleaned = "0" + cleaned[2:]
    return cleaned


def get_json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None
    return data


def require_operator(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("operator_id"):
            return jsonify({"error": "Akses ditolak. Silakan masuk sebagai operator terlebih dahulu."}), 401
        return fn(*args, **kwargs)

    return wrapper


# ---------- Pages ----------


@app.get("/")
def home():
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT * FROM products WHERE is_active = 1 ORDER BY id ASC"
        ).fetchall()
        products = [serialize_product(r) for r in rows]
        partners_count = conn.execute(
            "SELECT COUNT(*) FROM partners WHERE verified = 1"
        ).fetchone()[0]
    finally:
        conn.close()
    return render_template(
        "index.html",
        products=products,
        partners_count=partners_count,
        payment_methods=PAYMENT_METHODS,
    )


@app.get("/admin")
def admin_page():
    return render_template(
        "admin.html",
        order_statuses=ORDER_STATUSES,
        payment_methods=PAYMENT_METHODS,
    )


@app.get("/health")
def health():
    conn = get_db()
    try:
        products_count = conn.execute("SELECT COUNT(*) FROM products WHERE is_active = 1").fetchone()[0]
        orders_count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    finally:
        conn.close()
    return jsonify(
        {
            "status": "ok",
            "database": "ok",
            "products": products_count,
            "orders": orders_count,
        }
    )


# ---------- Public Catalog & Partner API ----------


@app.get("/api/products")
def list_products():
    kind = (request.args.get("kind") or "").strip().lower()
    category = (request.args.get("category") or "").strip()
    q = (request.args.get("q") or "").strip().lower()
    include_inactive = request.args.get("include_inactive") == "1" and bool(session.get("operator_id"))

    sql = "SELECT * FROM products WHERE 1=1"
    params = []
    if not include_inactive:
        sql += " AND is_active = 1"
    if kind in ("product", "service"):
        sql += " AND kind = ?"
        params.append(kind)
    if category and category != "Semua":
        sql += " AND category = ?"
        params.append(category)
    sql += " ORDER BY id ASC"

    conn = get_db()
    try:
        rows = conn.execute(sql, params).fetchall()
        items = [serialize_product(r) for r in rows]
    finally:
        conn.close()

    if q:
        items = [
            p
            for p in items
            if q in f"{p['name']} {p['description']} {p['details']} {p['category']}".lower()
        ]
    return jsonify(items)


@app.get("/api/products/<int:product_id>")
def get_product(product_id: int):
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    finally:
        conn.close()
    if not row or (not row["is_active"] and not session.get("operator_id")):
        return jsonify({"error": "Produk atau layanan tidak ditemukan."}), 404
    return jsonify(serialize_product(row))


@app.get("/api/partners")
def list_partners():
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT * FROM partners ORDER BY verified DESC, rating DESC, id ASC"
        ).fetchall()
        partners = [serialize_partner(r) for r in rows]
    finally:
        conn.close()
    return jsonify(partners)


# ---------- Orders API ----------


@app.post("/api/orders")
def create_order():
    data = get_json_body()
    if data is None:
        return jsonify({"error": "Format permintaan tidak valid (JSON diperlukan)."}), 400

    items = data.get("items")
    if not isinstance(items, list) or not items:
        return jsonify({"error": "Keranjang masih kosong."}), 400

    name = str(data.get("name") or "").strip()
    raw_phone = str(data.get("phone") or "").strip()
    phone = normalize_phone(raw_phone)
    elderly_name = str(data.get("elderly_name") or "").strip()
    address = str(data.get("address") or "").strip()
    service_date = str(data.get("service_date") or "").strip()
    service_time = str(data.get("service_time") or "").strip()
    notes = str(data.get("notes") or "").strip()
    payment_method = str(data.get("payment_method") or "cod").strip().lower()

    if not name or not raw_phone or not address:
        return jsonify({"error": "Nama pemesan, nomor WhatsApp, dan alamat wajib diisi."}), 400
    if len(name) > 120 or len(address) > 400 or len(notes) > 500 or len(elderly_name) > 120:
        return jsonify({"error": "Panjang input melebihi batas yang diizinkan."}), 400
    if not PHONE_RE.match(phone):
        return jsonify({"error": "Nomor WhatsApp tidak valid. Gunakan format seperti 08123456789."}), 400
    if payment_method not in PAYMENT_METHODS:
        payment_method = "cod"

    # Merge duplicate product IDs in items
    merged_qty: dict[int, int] = {}
    for row in items:
        if not isinstance(row, dict):
            return jsonify({"error": "Format item pesanan tidak valid."}), 400
        try:
            pid = int(row.get("id", 0))
            qty = int(row.get("qty", 1))
        except (TypeError, ValueError):
            return jsonify({"error": "ID produk dan jumlah harus berupa angka."}), 400
        if pid <= 0 or qty <= 0:
            return jsonify({"error": "Jumlah item harus minimal 1."}), 400
        merged_qty[pid] = min(99, merged_qty.get(pid, 0) + qty)

    conn = get_db()
    try:
        placeholders = ",".join("?" for _ in merged_qty)
        db_products = conn.execute(
            f"SELECT * FROM products WHERE id IN ({placeholders}) AND is_active = 1",
            list(merged_qty.keys()),
        ).fetchall()
        product_map = {r["id"]: r for r in db_products}

        order_lines = []
        subtotal = 0
        has_service = False
        for pid, qty in merged_qty.items():
            prod = product_map.get(pid)
            if not prod:
                continue
            if prod["stock_status"] == "unavailable":
                return jsonify({"error": f"Maaf, '{prod['name']}' sedang tidak tersedia."}), 400
            line_sub = prod["price"] * qty
            subtotal += line_sub
            if prod["kind"] == "service":
                has_service = True
            order_lines.append(
                {
                    "product_id": prod["id"],
                    "product_name": prod["name"],
                    "kind": prod["kind"],
                    "unit": prod["unit"],
                    "qty": qty,
                    "unit_price": prod["price"],
                    "subtotal": line_sub,
                }
            )

        if not order_lines:
            return jsonify({"error": "Produk atau jasa tidak ditemukan."}), 400

        # Transparent flat service/delivery fee (free for orders >= Rp150.000)
        service_fee = 0 if subtotal >= 150000 else 10000
        total = subtotal + service_fee

        code = "HL-" + uuid.uuid4().hex[:8].upper()
        ts = now_str()
        initial_status = "Pesanan diterima"

        cur = conn.execute(
            """
            INSERT INTO orders (
                code, created_at, updated_at, customer_name, phone, elderly_name,
                address, service_date, service_time, payment_method, notes,
                subtotal, service_fee, total, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                code,
                ts,
                ts,
                name,
                phone,
                elderly_name,
                address,
                service_date,
                service_time,
                payment_method,
                notes,
                subtotal,
                service_fee,
                total,
                initial_status,
            ),
        )
        order_id = cur.lastrowid

        conn.executemany(
            """
            INSERT INTO order_items (order_id, product_id, product_name, kind, unit, qty, unit_price, subtotal)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    order_id,
                    ln["product_id"],
                    ln["product_name"],
                    ln["kind"],
                    ln["unit"],
                    ln["qty"],
                    ln["unit_price"],
                    ln["subtotal"],
                )
                for ln in order_lines
            ],
        )

        initial_note = (
            "Pesanan jasa diterima dan menunggu penugasan mitra terverifikasi."
            if has_service
            else "Pesanan produk diterima dan sedang disiapkan oleh tim HARKAT LANSIA."
        )
        conn.execute(
            "INSERT INTO order_logs (order_id, status, note, created_at) VALUES (?, ?, ?, ?)",
            (order_id, initial_status, initial_note, ts),
        )
        conn.commit()

        saved_row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        result = serialize_order(conn, saved_row)
        return jsonify(result), 201
    finally:
        conn.close()


@app.get("/api/orders")
def list_orders():
    code = (request.args.get("code") or "").strip().upper()
    phone = normalize_phone(request.args.get("phone") or "")
    status = (request.args.get("status") or "").strip()
    codes_param = (request.args.get("codes") or "").strip()
    q = (request.args.get("q") or "").strip()

    sql = "SELECT * FROM orders WHERE 1=1"
    params = []

    if code:
        sql += " AND UPPER(code) = ?"
        params.append(code)
    if phone:
        sql += " AND phone = ?"
        params.append(phone)
    if status and status != "Semua":
        sql += " AND status = ?"
        params.append(status)
    if codes_param:
        code_list = [c.strip().upper() for c in codes_param.split(",") if c.strip()]
        if code_list:
            placeholders = ",".join("?" for _ in code_list)
            sql += f" AND UPPER(code) IN ({placeholders})"
            params.extend(code_list)
    if q:
        q_like = f"%{q.lower()}%"
        q_phone = normalize_phone(q)
        phone_like = f"%{q_phone}%" if q_phone else q_like
        sql += " AND (LOWER(code) LIKE ? OR LOWER(customer_name) LIKE ? OR LOWER(elderly_name) LIKE ? OR phone LIKE ?)"
        params.extend([q_like, q_like, q_like, phone_like])

    sql += " ORDER BY id DESC LIMIT 100"

    conn = get_db()
    try:
        rows = conn.execute(sql, params).fetchall()
        orders = [serialize_order(conn, r) for r in rows]
    finally:
        conn.close()
    return jsonify(orders)


@app.get("/api/orders/<code>")
def get_order_by_code(code: str):
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT * FROM orders WHERE UPPER(code) = ?", (code.strip().upper(),)
        ).fetchone()
        if not row:
            return jsonify({"error": "Pesanan tidak ditemukan."}), 404
        return jsonify(serialize_order(conn, row))
    finally:
        conn.close()


@app.post("/api/orders/<code>/cancel")
def cancel_order(code: str):
    data = get_json_body() or {}
    reason = str(data.get("reason") or "Dibatalkan oleh pemesan.").strip()[:300]

    conn = get_db()
    try:
        row = conn.execute(
            "SELECT * FROM orders WHERE UPPER(code) = ?", (code.strip().upper(),)
        ).fetchone()
        if not row:
            return jsonify({"error": "Pesanan tidak ditemukan."}), 404
        if row["status"] not in CANCELLABLE_STATUSES:
            return (
                jsonify(
                    {
                        "error": f"Pesanan dengan status '{row['status']}' tidak dapat dibatalkan sendiri. Hubungi operator."
                    }
                ),
                400,
            )

        ts = now_str()
        conn.execute(
            "UPDATE orders SET status = 'Dibatalkan', updated_at = ? WHERE id = ?",
            (ts, row["id"]),
        )
        conn.execute(
            "INSERT INTO order_logs (order_id, status, note, created_at) VALUES (?, ?, ?, ?)",
            (row["id"], "Dibatalkan", reason, ts),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM orders WHERE id = ?", (row["id"],)).fetchone()
        return jsonify(serialize_order(conn, updated))
    finally:
        conn.close()


# ---------- Operator Authentication ----------


@app.post("/api/auth/login")
def auth_login():
    data = get_json_body()
    if data is None:
        return jsonify({"error": "Format permintaan tidak valid."}), 400
    username = str(data.get("username") or "").strip()
    password = str(data.get("password") or "")
    if not username or not password:
        return jsonify({"error": "Username dan kata sandi wajib diisi."}), 400

    conn = get_db()
    try:
        user = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
    finally:
        conn.close()

    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Username atau kata sandi salah."}), 401

    session["operator_id"] = user["id"]
    session["operator_name"] = user["full_name"]
    session["operator_role"] = user["role"]
    return jsonify(
        {
            "authenticated": True,
            "username": user["username"],
            "full_name": user["full_name"],
            "role": user["role"],
        }
    )


@app.post("/api/auth/logout")
def auth_logout():
    session.clear()
    return jsonify({"authenticated": False})


@app.get("/api/auth/me")
def auth_me():
    if not session.get("operator_id"):
        return jsonify({"authenticated": False})
    return jsonify(
        {
            "authenticated": True,
            "full_name": session.get("operator_name"),
            "role": session.get("operator_role"),
        }
    )


# ---------- Admin / Operator API ----------


@app.get("/api/admin/stats")
@require_operator
def admin_stats():
    conn = get_db()
    try:
        total_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        active_orders = conn.execute(
            "SELECT COUNT(*) FROM orders WHERE status NOT IN ('Selesai', 'Dibatalkan')"
        ).fetchone()[0]
        completed_orders = conn.execute(
            "SELECT COUNT(*) FROM orders WHERE status = 'Selesai'"
        ).fetchone()[0]
        revenue = conn.execute(
            "SELECT COALESCE(SUM(total), 0) FROM orders WHERE status != 'Dibatalkan'"
        ).fetchone()[0]
        active_products = conn.execute(
            "SELECT COUNT(*) FROM products WHERE is_active = 1"
        ).fetchone()[0]
        available_partners = conn.execute(
            "SELECT COUNT(*) FROM partners WHERE verified = 1 AND status = 'tersedia'"
        ).fetchone()[0]
    finally:
        conn.close()
    return jsonify(
        {
            "total_orders": total_orders,
            "active_orders": active_orders,
            "completed_orders": completed_orders,
            "revenue": revenue,
            "active_products": active_products,
            "available_partners": available_partners,
        }
    )


@app.patch("/api/admin/orders/<code>")
@require_operator
def admin_update_order(code: str):
    data = get_json_body()
    if data is None:
        return jsonify({"error": "Format permintaan tidak valid."}), 400

    conn = get_db()
    try:
        row = conn.execute(
            "SELECT * FROM orders WHERE UPPER(code) = ?", (code.strip().upper(),)
        ).fetchone()
        if not row:
            return jsonify({"error": "Pesanan tidak ditemukan."}), 404

        new_status = str(data.get("status") or row["status"]).strip()
        if new_status not in ORDER_STATUSES:
            return jsonify({"error": "Status pesanan tidak dikenali."}), 400

        partner_id = row["partner_id"]
        if "partner_id" in data:
            raw_pid = data.get("partner_id")
            if raw_pid in (None, "", 0, "0"):
                partner_id = None
            else:
                try:
                    pid_int = int(raw_pid)
                except (TypeError, ValueError):
                    return jsonify({"error": "ID mitra tidak valid."}), 400
                p_exists = conn.execute(
                    "SELECT id, name FROM partners WHERE id = ?", (pid_int,)
                ).fetchone()
                if not p_exists:
                    return jsonify({"error": "Mitra tidak ditemukan."}), 404
                partner_id = pid_int

        note = str(data.get("note") or "").strip()[:300]
        if not note:
            if partner_id and partner_id != row["partner_id"]:
                p_name = conn.execute(
                    "SELECT name FROM partners WHERE id = ?", (partner_id,)
                ).fetchone()["name"]
                note = f"Mitra {p_name} ditugaskan. Status: {new_status}."
            else:
                note = f"Status diperbarui menjadi '{new_status}' oleh operator."

        ts = now_str()
        conn.execute(
            "UPDATE orders SET status = ?, partner_id = ?, updated_at = ? WHERE id = ?",
            (new_status, partner_id, ts, row["id"]),
        )
        conn.execute(
            "INSERT INTO order_logs (order_id, status, note, created_at) VALUES (?, ?, ?, ?)",
            (row["id"], new_status, note, ts),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM orders WHERE id = ?", (row["id"],)).fetchone()
        return jsonify(serialize_order(conn, updated))
    finally:
        conn.close()


@app.post("/api/admin/products")
@require_operator
def admin_create_product():
    data = get_json_body()
    if data is None:
        return jsonify({"error": "Format permintaan tidak valid."}), 400

    name = str(data.get("name") or "").strip()
    category = str(data.get("category") or "").strip()
    unit = str(data.get("unit") or "").strip()
    description = str(data.get("description") or "").strip()
    details = str(data.get("details") or description).strip()
    kind = str(data.get("kind") or "product").strip().lower()
    icon = str(data.get("icon") or "📦").strip() or "📦"
    stock_status = str(data.get("stock_status") or "available").strip().lower()

    try:
        price = int(data.get("price", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Harga harus berupa angka."}), 400

    if not name or not category or not unit or not description or price <= 0:
        return jsonify({"error": "Nama, kategori, satuan, deskripsi, dan harga (> 0) wajib diisi."}), 400
    if kind not in ("product", "service"):
        return jsonify({"error": "Jenis harus 'product' atau 'service'."}), 400
    if stock_status not in ("available", "limited", "unavailable"):
        stock_status = "available"

    conn = get_db()
    try:
        cur = conn.execute(
            """
            INSERT INTO products
            (name, category, price, unit, description, details, kind, icon, stock_status, rating, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 4.9, 1, ?)
            """,
            (name, category, price, unit, description, details, kind, icon, stock_status, now_str()),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM products WHERE id = ?", (cur.lastrowid,)).fetchone()
        return jsonify(serialize_product(row)), 201
    finally:
        conn.close()


@app.put("/api/admin/products/<int:product_id>")
@require_operator
def admin_update_product(product_id: int):
    data = get_json_body()
    if data is None:
        return jsonify({"error": "Format permintaan tidak valid."}), 400

    conn = get_db()
    try:
        existing = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Produk atau layanan tidak ditemukan."}), 404

        name = str(data.get("name", existing["name"])).strip()
        category = str(data.get("category", existing["category"])).strip()
        unit = str(data.get("unit", existing["unit"])).strip()
        description = str(data.get("description", existing["description"])).strip()
        details = str(data.get("details", existing["details"])).strip()
        kind = str(data.get("kind", existing["kind"])).strip().lower()
        icon = str(data.get("icon", existing["icon"])).strip() or existing["icon"]
        stock_status = str(data.get("stock_status", existing["stock_status"])).strip().lower()
        is_active = 1 if data.get("is_active", bool(existing["is_active"])) else 0

        try:
            price = int(data.get("price", existing["price"]))
        except (TypeError, ValueError):
            return jsonify({"error": "Harga harus berupa angka."}), 400

        if not name or not category or not unit or not description or price <= 0:
            return jsonify({"error": "Field utama wajib diisi dan harga harus > 0."}), 400
        if kind not in ("product", "service"):
            return jsonify({"error": "Jenis harus 'product' atau 'service'."}), 400
        if stock_status not in ("available", "limited", "unavailable"):
            stock_status = existing["stock_status"]

        conn.execute(
            """
            UPDATE products
            SET name=?, category=?, price=?, unit=?, description=?, details=?, kind=?, icon=?, stock_status=?, is_active=?
            WHERE id=?
            """,
            (name, category, price, unit, description, details, kind, icon, stock_status, is_active, product_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        return jsonify(serialize_product(updated))
    finally:
        conn.close()


@app.delete("/api/admin/products/<int:product_id>")
@require_operator
def admin_delete_product(product_id: int):
    conn = get_db()
    try:
        existing = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Produk atau layanan tidak ditemukan."}), 404
        conn.execute("UPDATE products SET is_active = 0 WHERE id = ?", (product_id,))
        conn.commit()
        return jsonify({"deleted": True, "id": product_id})
    finally:
        conn.close()


@app.post("/api/admin/partners")
@require_operator
def admin_create_partner():
    data = get_json_body()
    if data is None:
        return jsonify({"error": "Format permintaan tidak valid."}), 400

    name = str(data.get("name") or "").strip()
    specialty = str(data.get("specialty") or "").strip()
    phone = normalize_phone(str(data.get("phone") or ""))
    area = str(data.get("area") or "Area Layanan Utama").strip()

    if not name or not specialty or not PHONE_RE.match(phone):
        return jsonify({"error": "Nama, keahlian, dan nomor telepon valid wajib diisi."}), 400

    conn = get_db()
    try:
        cur = conn.execute(
            """
            INSERT INTO partners (name, specialty, phone, area, verified, rating, status, created_at)
            VALUES (?, ?, ?, ?, 1, 4.9, 'tersedia', ?)
            """,
            (name, specialty, phone, area, now_str()),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM partners WHERE id = ?", (cur.lastrowid,)).fetchone()
        return jsonify(serialize_partner(row)), 201
    finally:
        conn.close()


@app.patch("/api/admin/partners/<int:partner_id>")
@require_operator
def admin_update_partner(partner_id: int):
    data = get_json_body()
    if data is None:
        return jsonify({"error": "Format permintaan tidak valid."}), 400

    conn = get_db()
    try:
        existing = conn.execute("SELECT * FROM partners WHERE id = ?", (partner_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Mitra tidak ditemukan."}), 404

        status = str(data.get("status", existing["status"])).strip().lower()
        if status not in ("tersedia", "bertugas", "nonaktif"):
            return jsonify({"error": "Status mitra tidak valid."}), 400
        verified = 1 if data.get("verified", bool(existing["verified"])) else 0

        conn.execute(
            "UPDATE partners SET status = ?, verified = ? WHERE id = ?",
            (status, verified, partner_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM partners WHERE id = ?", (partner_id,)).fetchone()
        return jsonify(serialize_partner(updated))
    finally:
        conn.close()


def is_port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


def pick_available_port(preferred: int, max_tries: int = 20) -> int:
    for offset in range(max_tries):
        candidate = preferred + offset
        if not is_port_in_use(candidate):
            return candidate
    return preferred


if __name__ == "__main__":
    requested_port = int(os.environ.get("PORT", 5000))
    chosen_port = requested_port
    if is_port_in_use(requested_port) and not os.environ.get("PORT"):
        chosen_port = pick_available_port(requested_port + 1)
        print(
            f"[PERINGATAN] Port {requested_port} sedang dipakai proses lain. "
            f"Menjalankan HARKAT LANSIA di http://127.0.0.1:{chosen_port}",
            flush=True,
        )
    app.run(host="0.0.0.0", port=chosen_port, debug=False)
