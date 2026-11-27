import sys
import tempfile
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

import database

TEMP_DIRECTORY = tempfile.TemporaryDirectory()
database.DATABASE_PATH = Path(TEMP_DIRECTORY.name) / "test-restaurant.db"

from app import app


class RestaurantAPITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(TESTING=True)

    def setUp(self):
        self.client = app.test_client()
        with database.connection() as conn:
            conn.execute("DELETE FROM undo_actions")
            conn.execute("DELETE FROM orders")
            conn.execute("UPDATE dining_tables SET status = 'Available'")
        from app import rebuild_runtime
        rebuild_runtime()

    def create_order(self, urgent=False, table_id=1):
        menu = self.client.get("/api/menu").get_json()
        response = self.client.post(
            "/api/orders",
            json={
                "table_id": table_id,
                "urgent": urgent,
                "items": [{"menu_item_id": menu[0]["id"], "quantity": 2}],
            },
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()

    def test_create_order_persists_and_updates_table_and_dashboard(self):
        order = self.create_order()
        self.assertTrue(order["order_id"].startswith("ORD-"))
        self.assertGreater(order["total"], 0)
        self.assertEqual(self.client.get("/api/orders").get_json()[0]["order_id"], order["order_id"])
        self.assertEqual(self.client.get("/api/tables").get_json()[0]["status"], "Occupied")
        self.assertEqual(self.client.get("/api/dashboard").get_json()["total_orders"], 1)

    def test_urgent_heap_dispatches_before_regular_fifo(self):
        normal = self.create_order()
        urgent = self.create_order(urgent=True, table_id=2)
        dispatched = self.client.post("/api/queue/dequeue", json={}).get_json()["order"]
        self.assertEqual(dispatched["order_id"], urgent["order_id"])
        self.assertEqual(self.client.get("/api/queue").get_json()["orders"][0]["order_id"], normal["order_id"])

    def test_undo_restores_update_and_deleted_order(self):
        order = self.create_order()
        updated = self.client.put(
            "/api/orders/" + order["order_id"], json={"status": "Preparing"}
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(self.client.post("/api/undo", json={}).status_code, 200)
        self.assertEqual(self.client.get("/api/orders/" + order["order_id"]).get_json()["status"], "Pending")
        self.client.delete("/api/orders/" + order["order_id"])
        self.assertEqual(self.client.get("/api/orders/" + order["order_id"]).status_code, 404)
        self.client.post("/api/undo", json={})
        restored = self.client.get("/api/orders/" + order["order_id"])
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(restored.get_json()["items"][0]["quantity"], 2)

    def test_undo_create_restores_table_and_runtime_queue_survives_reload(self):
        order = self.create_order()
        from app import rebuild_runtime
        rebuild_runtime()
        self.assertEqual(self.client.get("/api/queue").get_json()["orders"][0]["order_id"], order["order_id"])
        self.assertEqual(self.client.post("/api/undo", json={}).status_code, 200)
        self.assertEqual(self.client.get("/api/orders/" + order["order_id"]).status_code, 404)
        self.assertEqual(self.client.get("/api/tables").get_json()[0]["status"], "Available")

    def test_menu_tree_and_graph_traversals(self):
        tree = self.client.get("/api/menu/tree").get_json()
        self.assertTrue(any(node["name"] == "Food" and node["children"] for node in tree))
        bfs = self.client.get("/api/graph/bfs/1").get_json()
        self.assertEqual(bfs["order"][0], 1)
        path = self.client.get("/api/graph/path/1/6").get_json()["path"]
        self.assertEqual(path[0], 1)
        self.assertEqual(path[-1], 6)
        edge = self.client.post("/api/graph/edges", json={"from": 1, "to": 8})
        self.assertEqual(edge.status_code, 201)
        self.assertEqual(
            self.client.get("/api/graph/path/1/8").get_json()["path"],
            [1, 8],
        )

    def test_invalid_order_is_rejected(self):
        response = self.client.post("/api/orders", json={"items": []})
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.get_json())
        menu_item = self.client.get("/api/menu").get_json()[0]
        fractional_quantity = self.client.post(
            "/api/orders",
            json={"items": [{"menu_item_id": menu_item["id"], "quantity": 1.5}]},
        )
        self.assertEqual(fractional_quantity.status_code, 400)

    def test_menu_rejects_non_finite_price(self):
        category_id = self.client.get("/api/menu/categories").get_json()[0]["id"]
        response = self.client.post(
            "/api/menu",
            json={"name": "Invalid price", "price": float("nan"), "category_id": category_id},
        )
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
