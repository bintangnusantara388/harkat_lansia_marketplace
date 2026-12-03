# HARKAT LANSIA — Marketplace & Layanan Ramah Lansia

Aplikasi web responsif berbasis Flask & SQLite untuk pemesanan kebutuhan harian lansia dan jasa pendampingan terverifikasi, dilengkapi pelacakan pesanan dan Panel Operator.

## Fitur Utama
- **Antarmuka Ramah Lansia**: Tersedia tombol **A+ Mode Lansia** (teks besar, kontras tinggi, tombol lebih lebar) yang tersimpan otomatis.
- **Katalog Dinamis & Detail Item**: Kategori otomatis sesuai katalog, pencarian cepat, pengurutan (rekomendasi, harga, rating), serta modal rincian produk/jasa.
- **Keranjang Persisten & Checkout Pintar**:
  - Keranjang tersimpan di browser (`localStorage`) dan mendukung tombol `+/−` langsung di kartu katalog.
  - Perhitungan transparan subtotal + biaya antar/koordinasi (**gratis untuk belanja ≥ Rp150.000**).
  - Kolom **Nama Lansia**, pilihan **Metode Pembayaran** (COD, Transfer Bank, QRIS), dan **Jadwal Layanan (Tanggal & Jam)** otomatis muncul saat memesan jasa.
- **Pelacakan & Pembatalan Pesanan**:
  - Lacak pesanan berdasarkan **Kode Pesanan (`HL-...`)** atau **Nomor WhatsApp**.
  - Lini masa progres status, info mitra yang ditugaskan, tautan konfirmasi cepat ke WhatsApp, serta pembatalan mandiri selama pesanan belum diproses.
- **Panel Operator (`/admin`)**:
  - Dilindungi login sesi (akun bawaan: `operator` / `harkat2026`).
  - Ringkasan KPI (total pesanan, pesanan aktif, estimasi omzet, mitra tersedia).
  - Ubah status pesanan, tugaskan mitra terverifikasi, dan tambahkan catatan progres.
  - Kelola katalog (tambah, edit, atur ketersediaan/aktif) dan kelola daftar mitra.
- **Penyimpanan Persisten SQLite**: Data produk, mitra, pesanan, item, log status, dan akun tersimpan di `data/harkat_lansia.db`.

## Menjalankan Secara Lokal (Python)
```bash
python -m venv .venv
# Windows:
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python app.py
```

Buka aplikasi:
- Marketplace: http://localhost:5000
- Panel Operator: http://localhost:5000/admin

## Menjalankan dengan Docker
```bash
docker compose up --build -d
```

Menghentikan:
```bash
docker compose down
```

## Pengujian Otomatis
```bash
.venv\Scripts\python -m unittest discover -s tests -v
```

## Ringkasan API
- `GET /health` — Status aplikasi & database
- `GET /api/products` — Katalog produk & jasa (`?kind=`, `?category=`, `?q=`)
- `GET /api/products/<id>` — Detail produk/jasa
- `GET /api/partners` — Daftar mitra terverifikasi
- `POST /api/orders` — Membuat pesanan baru (dengan validasi nomor WA & item)
- `GET /api/orders` — Daftar/pencarian pesanan (`?code=`, `?phone=`, `?status=`, `?codes=`)
- `GET /api/orders/<code>` — Detail & lini masa pesanan
- `POST /api/orders/<code>/cancel` — Pembatalan pesanan oleh pemesan
- `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` — Autentikasi operator
- `GET /api/admin/stats`, `PATCH /api/admin/orders/<code>`, `POST/PUT/DELETE /api/admin/products`, `POST/PATCH /api/admin/partners` — API manajemen operator
