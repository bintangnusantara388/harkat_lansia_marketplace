import os
import tempfile
import unittest
from pathlib import Path

# Point database to an isolated temporary SQLite file before importing app
_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["HARKAT_DB_PATH"] = str(Path(_TMP_DIR.name) / "test_harkat.db")
os.environ["HARKAT_ADMIN_USER"] = "operator"
os.environ["HARKAT_ADMIN_PASS"] = "harkat2026"

import app as app_module  # noqa: E402
import db as db_module  # noqa: E402


class HarkatLansiaTestCase(unittest.TestCase):
    def setUp(self):
        db_path = Path(os.environ["HARKAT_DB_PATH"])
        if db_path.exists():
            db_path.unlink()
        db_module.init_db()
        app_module.app.config["TESTING"] = True
        self.client = app_module.app.test_client()

    def login_operator(self):
        return self.client.post(
            "/api/auth/login",
            json={"username": "operator", "password": "harkat2026"},
        )

    def test_pages_and_health(self):
        res_home = self.client.get("/")
        self.assertEqual(res_home.status_code, 200)
        self.assertIn(b"HARKAT LANSIA", res_home.data)

        res_admin = self.client.get("/admin")
        self.assertEqual(res_admin.status_code, 200)

        res_health = self.client.get("/health")
        self.assertEqual(res_health.status_code, 200)
        data = res_health.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["database"], "ok")
        self.assertGreaterEqual(data["products"], 9)

    def test_catalog_filter_and_detail(self):
        all_products = self.client.get("/api/products").get_json()
        self.assertGreaterEqual(len(all_products), 9)

        services = self.client.get("/api/products?kind=service").get_json()
        self.assertTrue(all(p["kind"] == "service" for p in services))

        search = self.client.get("/api/products?q=tongkat").get_json()
        self.assertEqual(len(search), 1)
        self.assertIn("Tongkat", search[0]["name"])

        detail = self.client.get(f"/api/products/{search[0]['id']}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.get_json()["id"], search[0]["id"])

    def test_order_validation_and_lifecycle(self):
        # Malformed JSON
        bad_json = self.client.post("/api/orders", data="not-json", content_type="application/json")
        self.assertEqual(bad_json.status_code, 400)

        # Invalid phone
        bad_phone = self.client.post(
            "/api/orders",
            json={
                "name": "Budi",
                "phone": "abc123",
                "address": "Jl. Mawar 1",
                "items": [{"id": 1, "qty": 1}],
            },
        )
        self.assertEqual(bad_phone.status_code, 400)

        # Create valid order below Rp150.000 -> Rp10.000 service fee
        res = self.client.post(
            "/api/orders",
            json={
                "name": "Siti Keluarga",
                "phone": "+62 812-3456-7890",
                "elderly_name": "Bapak Ahmad",
                "address": "Jl. Melati No. 10",
                "service_date": "2026-12-10",
                "service_time": "09:00",
                "payment_method": "transfer",
                "notes": "Pakai kursi roda",
                "items": [{"id": 1, "qty": 1}],
            },
        )
        self.assertEqual(res.status_code, 201)
        order = res.get_json()
        self.assertTrue(order["code"].startswith("HL-"))
        self.assertEqual(order["phone"], "081234567890")
        self.assertEqual(order["subtotal"], 85000)
        self.assertEqual(order["service_fee"], 10000)
        self.assertEqual(order["total"], 95000)
        self.assertTrue(order["can_cancel"])
        self.assertEqual(len(order["logs"]), 1)

        # Track by code, phone, and unified search q (customer name, elderly name, code)
        by_code = self.client.get(f"/api/orders/{order['code']}").get_json()
        self.assertEqual(by_code["code"], order["code"])

        by_phone = self.client.get("/api/orders?phone=081234567890").get_json()
        self.assertEqual(len(by_phone), 1)

        by_name = self.client.get("/api/orders?q=Ahmad").get_json()
        self.assertEqual(len(by_name), 1)
        self.assertEqual(by_name[0]["code"], order["code"])

        # Order >= Rp150.000 gets free delivery fee
        res_free = self.client.post(
            "/api/orders",
            json={
                "name": "Ani",
                "phone": "081399998888",
                "address": "Jl. Anggrek No. 2",
                "items": [{"id": 1, "qty": 2}],
            },
        )
        self.assertEqual(res_free.status_code, 201)
        free_order = res_free.get_json()
        self.assertEqual(free_order["subtotal"], 170000)
        self.assertEqual(free_order["service_fee"], 0)
        self.assertEqual(free_order["total"], 170000)

        # Customer cancels first order
        cancel_res = self.client.post(f"/api/orders/{order['code']}/cancel", json={})
        self.assertEqual(cancel_res.status_code, 200)
        self.assertEqual(cancel_res.get_json()["status"], "Dibatalkan")
        self.assertFalse(cancel_res.get_json()["can_cancel"])

        # Cancelling again should fail
        cancel_again = self.client.post(f"/api/orders/{order['code']}/cancel", json={})
        self.assertEqual(cancel_again.status_code, 400)

    def test_admin_auth_and_management(self):
        # Unauthenticated admin requests must be rejected
        self.assertEqual(self.client.get("/api/admin/stats").status_code, 401)
        self.assertEqual(self.client.post("/api/admin/products", json={}).status_code, 401)

        # Wrong password rejected
        bad_login = self.client.post(
            "/api/auth/login",
            json={"username": "operator", "password": "wrong"},
        )
        self.assertEqual(bad_login.status_code, 401)

        # Valid login
        ok_login = self.login_operator()
        self.assertEqual(ok_login.status_code, 200)
        self.assertTrue(ok_login.get_json()["authenticated"])

        # Create order then assign partner and update status as operator
        order = self.client.post(
            "/api/orders",
            json={
                "name": "Dewi",
                "phone": "081211112222",
                "address": "Jl. Kenanga 5",
                "items": [{"id": 6, "qty": 2}],
            },
        ).get_json()

        partners = self.client.get("/api/partners").get_json()
        partner_id = partners[0]["id"]

        patch_res = self.client.patch(
            f"/api/admin/orders/{order['code']}",
            json={
                "status": "Mitra ditugaskan",
                "partner_id": partner_id,
                "note": "Mitra sudah dihubungi dan siap berangkat.",
            },
        )
        self.assertEqual(patch_res.status_code, 200)
        updated = patch_res.get_json()
        self.assertEqual(updated["status"], "Mitra ditugaskan")
        self.assertEqual(updated["partner"]["id"], partner_id)
        self.assertEqual(len(updated["logs"]), 2)
        self.assertFalse(updated["can_cancel"])

        # Admin catalog CRUD
        create_p = self.client.post(
            "/api/admin/products",
            json={
                "name": "Kursi Roda Lipat",
                "category": "Alat Bantu",
                "kind": "product",
                "price": 1250000,
                "unit": "unit",
                "icon": "🦽",
                "description": "Kursi roda ringan mudah dilipat.",
            },
        )
        self.assertEqual(create_p.status_code, 201)
        pid = create_p.get_json()["id"]

        update_p = self.client.put(
            f"/api/admin/products/{pid}",
            json={"price": 1200000, "stock_status": "limited"},
        )
        self.assertEqual(update_p.status_code, 200)
        self.assertEqual(update_p.get_json()["price"], 1200000)

        del_p = self.client.delete(f"/api/admin/products/{pid}")
        self.assertEqual(del_p.status_code, 200)

        # Stats endpoint
        stats = self.client.get("/api/admin/stats").get_json()
        self.assertEqual(stats["total_orders"], 1)
        self.assertEqual(stats["active_orders"], 1)

    def test_vercel_serverless_db_path_fallback(self):
        prev_db = os.environ.pop("HARKAT_DB_PATH", None)
        prev_vercel = os.environ.get("VERCEL")
        try:
            os.environ["VERCEL"] = "1"
            self.assertEqual(db_module.get_db_path(), db_module.TMP_DB_PATH)
        finally:
            if prev_db is not None:
                os.environ["HARKAT_DB_PATH"] = prev_db
            if prev_vercel is None:
                os.environ.pop("VERCEL", None)
            else:
                os.environ["VERCEL"] = prev_vercel


if __name__ == "__main__":
    unittest.main()
