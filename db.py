import os
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path
from werkzeug.security import generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "harkat_lansia.db"
TMP_DB_PATH = Path(tempfile.gettempdir()) / "harkat_lansia.db"

ORDER_STATUSES = [
    "Pesanan diterima",
    "Menunggu konfirmasi",
    "Mitra ditugaskan",
    "Sedang diproses",
    "Selesai",
    "Dibatalkan",
]

CANCELLABLE_STATUSES = {"Pesanan diterima", "Menunggu konfirmasi"}

PAYMENT_METHODS = {
    "cod": "Bayar di Tempat (COD)",
    "transfer": "Transfer Bank",
    "qris": "QRIS",
}

SEED_PRODUCTS = [
    {
        "name": "Paket Sembako Sehat",
        "category": "Kebutuhan Harian",
        "price": 85000,
        "unit": "paket",
        "description": "Beras, telur, minyak rendah kolesterol, dan bahan pangan pilihan.",
        "details": "Isi paket: Beras pulen 3 kg, telur ayam omega 10 butir, minyak goreng 1L, gula aren 250g, dan oatmeal 200g. Dikemas rapi dan diantar langsung ke rumah.",
        "kind": "product",
        "icon": "🧺",
        "stock_status": "available",
        "rating": 4.9,
    },
    {
        "name": "Makanan Lunak Sehat",
        "category": "Makanan",
        "price": 28000,
        "unit": "porsi",
        "description": "Menu lembut bergizi seimbang, rendah garam, khusus kebutuhan makan lansia.",
        "details": "Disiapkan segar setiap hari oleh dapur gizi mitra: bubur/nasi tim lembut, protein hewani halus (ikan/ayam), sayur bening, dan potongan buah lunak.",
        "kind": "product",
        "icon": "🥣",
        "stock_status": "available",
        "rating": 4.8,
    },
    {
        "name": "Popok Dewasa Nyaman",
        "category": "Kesehatan",
        "price": 65000,
        "unit": "pak",
        "description": "Popok dewasa berdaya serap tinggi dengan bahan lembut ramah kulit sensitif.",
        "details": "Isi 10 lembar per pak (ukuran M/L/XL — cantumkan di catatan). Dilengkapi indikator basah dan sirkulasi udara untuk mencegah iritasi kulit.",
        "kind": "product",
        "icon": "🩲",
        "stock_status": "available",
        "rating": 4.8,
    },
    {
        "name": "Tongkat Jalan Ergonomis",
        "category": "Alat Bantu",
        "price": 120000,
        "unit": "buah",
        "description": "Alat bantu mobilitas ringan berbahan aluminium dengan tinggi yang dapat diatur.",
        "details": "Tinggi fleksibel 70–95 cm, gagang anti-slip ergonomis, ujung karet anti-selip, serta bobot ringan namun kokoh menopang hingga 100 kg.",
        "kind": "product",
        "icon": "🦯",
        "stock_status": "available",
        "rating": 4.9,
    },
    {
        "name": "Susu Nutrisi Lansia",
        "category": "Makanan",
        "price": 95000,
        "unit": "kaleng",
        "description": "Susu tinggi kalsium, vitamin D, dan serat pangan untuk kekuatan tulang & otot.",
        "details": "Kemasan 400g rasa vanila lembut, rendah gula tambahan, mudah dicerna untuk membantu menjaga stamina dan kesehatan tulang lansia.",
        "kind": "product",
        "icon": "🥛",
        "stock_status": "available",
        "rating": 4.9,
    },
    {
        "name": "Pendamping Lansia",
        "category": "Pendampingan",
        "price": 75000,
        "unit": "jam",
        "description": "Pendampingan aktivitas harian, minum obat, dan mobilitas oleh mitra terverifikasi.",
        "details": "Mitra telah melalui verifikasi identitas & pelatihan dasar pendampingan lansia. Meliputi pendampingan berjalan, pengingat jadwal obat, dan bantuan aktivitas ringan.",
        "kind": "service",
        "icon": "🤝",
        "stock_status": "available",
        "rating": 4.9,
    },
    {
        "name": "Antar Jemput Klinik",
        "category": "Transportasi",
        "price": 50000,
        "unit": "perjalanan",
        "description": "Antar jemput aman dan sabar ke klinik, rumah sakit, atau laboratorium.",
        "details": "Pengemudi terlatih membantu naik-turun kendaraan (termasuk membawa kursi roda lipat) dan menunggu dengan nyaman hingga area lobi klinik.",
        "kind": "service",
        "icon": "🚗",
        "stock_status": "available",
        "rating": 4.8,
    },
    {
        "name": "Kunjungan Perawatan Rumah",
        "category": "Perawatan",
        "price": 100000,
        "unit": "kunjungan",
        "description": "Cek tanda vital, perawatan dasar, dan bantuan kebersihan diri di rumah.",
        "details": "Dilakukan oleh tenaga/mitra berkompetensi: pengecekan tekanan darah, suhu, saturasi oksigen, bantuan mandi/ganti pakaian, dan laporan singkat untuk keluarga.",
        "kind": "service",
        "icon": "🏠",
        "stock_status": "available",
        "rating": 5.0,
    },
    {
        "name": "Teman Aktivitas & Sosialisasi",
        "category": "Sosial",
        "price": 40000,
        "unit": "jam",
        "description": "Teman berbincang hangat, membaca koran/buku, senam ringan, atau jalan pagi.",
        "details": "Membantu menjaga kesehatan mental dan semangat lansia melalui obrolan positif, permainan stimulasi memori ringan, atau menemani hobi di rumah.",
        "kind": "service",
        "icon": "☕",
        "stock_status": "available",
        "rating": 4.9,
    },
]

SEED_PARTNERS = [
    {
        "name": "Ns. Ratna Wulandari",
        "specialty": "Perawatan Rumah & Tanda Vital",
        "phone": "081234001101",
        "area": "Jakarta Selatan & Pusat",
        "verified": 1,
        "rating": 4.9,
        "status": "tersedia",
    },
    {
        "name": "Budi Santoso",
        "specialty": "Antar Jemput Klinik & Mobilitas",
        "phone": "081234001102",
        "area": "Jabodetabek",
        "verified": 1,
        "rating": 4.8,
        "status": "tersedia",
    },
    {
        "name": "Siti Aminah",
        "specialty": "Pendampingan Harian & Sosialisasi",
        "phone": "081234001103",
        "area": "Jakarta Timur & Depok",
        "verified": 1,
        "rating": 4.9,
        "status": "tersedia",
    },
    {
        "name": "Rizky Pratama",
        "specialty": "Kurir Kebutuhan Lansia",
        "phone": "081234001104",
        "area": "Jakarta & Tangerang",
        "verified": 1,
        "rating": 4.8,
        "status": "tersedia",
    },
]


def is_serverless() -> bool:
    return bool(
        os.environ.get("VERCEL")
        or os.environ.get("VERCEL_ENV")
        or os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
    )


def get_db_path() -> Path:
    env_path = os.environ.get("HARKAT_DB_PATH")
    if env_path:
        return Path(env_path)
    if is_serverless():
        return TMP_DB_PATH
    try:
        DEFAULT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        return DEFAULT_DB_PATH
    except OSError:
        return TMP_DB_PATH


def get_db() -> sqlite3.Connection:
    db_path = get_db_path()
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        db_path = TMP_DB_PATH
        db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def now_str() -> str:
    return datetime.now().strftime("%d-%m-%Y %H:%M")


def init_db() -> None:
    conn = get_db()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price INTEGER NOT NULL,
                unit TEXT NOT NULL,
                description TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                kind TEXT NOT NULL CHECK(kind IN ('product', 'service')),
                icon TEXT NOT NULL DEFAULT '📦',
                stock_status TEXT NOT NULL DEFAULT 'available',
                rating REAL NOT NULL DEFAULT 4.8,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS partners (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                specialty TEXT NOT NULL,
                phone TEXT NOT NULL,
                area TEXT NOT NULL DEFAULT 'Area Layanan Utama',
                verified INTEGER NOT NULL DEFAULT 1,
                rating REAL NOT NULL DEFAULT 4.8,
                status TEXT NOT NULL DEFAULT 'tersedia',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                customer_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                elderly_name TEXT NOT NULL DEFAULT '',
                address TEXT NOT NULL,
                service_date TEXT NOT NULL DEFAULT '',
                service_time TEXT NOT NULL DEFAULT '',
                payment_method TEXT NOT NULL DEFAULT 'cod',
                notes TEXT NOT NULL DEFAULT '',
                subtotal INTEGER NOT NULL,
                service_fee INTEGER NOT NULL DEFAULT 0,
                total INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pesanan diterima',
                partner_id INTEGER,
                FOREIGN KEY (partner_id) REFERENCES partners(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER,
                product_name TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'product',
                unit TEXT NOT NULL DEFAULT 'item',
                qty INTEGER NOT NULL,
                unit_price INTEGER NOT NULL,
                subtotal INTEGER NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS order_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'operator',
                created_at TEXT NOT NULL
            );
            """
        )

        # Seed products if empty
        product_count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if product_count == 0:
            ts = now_str()
            conn.executemany(
                """
                INSERT INTO products
                (name, category, price, unit, description, details, kind, icon, stock_status, rating, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                [
                    (
                        p["name"],
                        p["category"],
                        p["price"],
                        p["unit"],
                        p["description"],
                        p["details"],
                        p["kind"],
                        p["icon"],
                        p["stock_status"],
                        p["rating"],
                        ts,
                    )
                    for p in SEED_PRODUCTS
                ],
            )

        # Seed partners if empty
        partner_count = conn.execute("SELECT COUNT(*) FROM partners").fetchone()[0]
        if partner_count == 0:
            ts = now_str()
            conn.executemany(
                """
                INSERT INTO partners (name, specialty, phone, area, verified, rating, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        m["name"],
                        m["specialty"],
                        m["phone"],
                        m["area"],
                        m["verified"],
                        m["rating"],
                        m["status"],
                        ts,
                    )
                    for m in SEED_PARTNERS
                ],
            )

        # Seed default operator account if empty
        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if user_count == 0:
            default_user = os.environ.get("HARKAT_ADMIN_USER", "operator")
            default_pass = os.environ.get("HARKAT_ADMIN_PASS", "harkat2026")
            conn.execute(
                """
                INSERT INTO users (username, password_hash, full_name, role, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    default_user,
                    generate_password_hash(default_pass),
                    "Operator HARKAT LANSIA",
                    "admin",
                    now_str(),
                ),
            )

        conn.commit()
    finally:
        conn.close()


def serialize_product(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "category": row["category"],
        "price": row["price"],
        "unit": row["unit"],
        "description": row["description"],
        "details": row["details"],
        "kind": row["kind"],
        "icon": row["icon"],
        "stock_status": row["stock_status"],
        "rating": row["rating"],
        "is_active": bool(row["is_active"]),
    }


def serialize_partner(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "specialty": row["specialty"],
        "phone": row["phone"],
        "area": row["area"],
        "verified": bool(row["verified"]),
        "rating": row["rating"],
        "status": row["status"],
    }


def serialize_order(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    items = conn.execute(
        """
        SELECT product_id, product_name, kind, unit, qty, unit_price, subtotal
        FROM order_items
        WHERE order_id = ?
        ORDER BY id ASC
        """,
        (row["id"],),
    ).fetchall()

    logs = conn.execute(
        """
        SELECT status, note, created_at
        FROM order_logs
        WHERE order_id = ?
        ORDER BY id ASC
        """,
        (row["id"],),
    ).fetchall()

    partner = None
    if row["partner_id"]:
        p_row = conn.execute(
            "SELECT id, name, specialty, phone, rating FROM partners WHERE id = ?",
            (row["partner_id"],),
        ).fetchone()
        if p_row:
            partner = dict(p_row)

    return {
        "id": row["id"],
        "code": row["code"],
        "created": row["created_at"],
        "updated": row["updated_at"],
        "name": row["customer_name"],
        "phone": row["phone"],
        "elderly_name": row["elderly_name"],
        "address": row["address"],
        "service_date": row["service_date"],
        "service_time": row["service_time"],
        "payment_method": row["payment_method"],
        "payment_label": PAYMENT_METHODS.get(row["payment_method"], row["payment_method"]),
        "notes": row["notes"],
        "subtotal": row["subtotal"],
        "service_fee": row["service_fee"],
        "total": row["total"],
        "status": row["status"],
        "can_cancel": row["status"] in CANCELLABLE_STATUSES,
        "partner_id": row["partner_id"],
        "partner": partner,
        "items": [
            {
                "id": it["product_id"],
                "name": it["product_name"],
                "kind": it["kind"],
                "unit": it["unit"],
                "qty": it["qty"],
                "price": it["unit_price"],
                "subtotal": it["subtotal"],
            }
            for it in items
        ],
        "logs": [
            {"status": lg["status"], "note": lg["note"], "time": lg["created_at"]}
            for lg in logs
        ],
    }
