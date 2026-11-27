import json
import math
import uuid
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from data_structures.array import to_array
from data_structures.graph import TableGraph
from data_structures.linked_list import LinkedList
from data_structures.priority_queue import PriorityQueue
from data_structures.queue import Queue
from data_structures.stack import Stack
from data_structures.tree import CategoryTree
from database import connection, initialize_database


ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
VALID_STATUSES = {"Pending", "Preparing", "Ready", "Delivered"}
app = Flask(__name__, static_folder=str(FRONTEND), static_url_path="/static")

orders_list = LinkedList()
regular_queue = Queue()
urgent_queue = PriorityQueue()
undo_stack = Stack()


class APIError(Exception):
    def __init__(self, message, status=400):
        self.message = message
        self.status = status


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fail(message, status=400):
    raise APIError(message, status)


def json_object():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        fail("Request body must be a JSON object.")
    return data


def order_record(conn, order_id):
    row = conn.execute(
        """SELECT o.*, t.name AS table_name FROM orders o
           LEFT JOIN dining_tables t ON t.id = o.table_id
           WHERE o.order_id = ?""",
        (order_id,),
    ).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["urgent"] = bool(result["urgent"])
    result["items"] = [
        dict(item)
        for item in conn.execute(
            """SELECT id, menu_item_id, name, unit_price, quantity
               FROM order_items WHERE order_id = (SELECT id FROM orders WHERE order_id = ?)
               ORDER BY id""",
            (order_id,),
        ).fetchall()
    ]
    return result


def order_snapshot(conn, order_id):
    return order_record(conn, order_id)


def add_undo_action(conn, action):
    conn.execute(
        "INSERT INTO undo_actions(action_json, created_at) VALUES (?, ?)",
        (json.dumps(action), utc_now()),
    )


def restore_snapshot(conn, snapshot):
    if snapshot is None:
        return
    table_id = snapshot.get("table_id")
    conn.execute(
        """INSERT OR REPLACE INTO orders(id, order_id, table_id, status, urgent, created_at, total)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            snapshot["id"], snapshot["order_id"], table_id, snapshot["status"],
            int(snapshot["urgent"]), snapshot["created_at"], snapshot["total"],
        ),
    )
    conn.execute(
        "DELETE FROM order_items WHERE order_id = ?", (snapshot["id"],)
    )
    conn.executemany(
        """INSERT INTO order_items(order_id, menu_item_id, name, unit_price, quantity)
           VALUES (?, ?, ?, ?, ?)""",
        [
            (
                snapshot["id"], item.get("menu_item_id"), item["name"],
                item["unit_price"], item["quantity"],
            )
            for item in snapshot["items"]
        ],
    )


def rebuild_runtime():
    global orders_list, regular_queue, urgent_queue, undo_stack
    orders_list = LinkedList()
    regular_queue = Queue()
    urgent_queue = PriorityQueue()
    undo_stack = Stack()
    with connection() as conn:
        rows = conn.execute(
            "SELECT order_id FROM orders ORDER BY created_at, id"
        ).fetchall()
        order_values = []
        for row in rows:
            value = order_record(conn, row["order_id"])
            order_values.append(value)
            orders_list.append(value)
        for sequence, value in enumerate(order_values):
            if value["status"] != "Pending":
                continue
            if value["urgent"]:
                urgent_queue.push(0, sequence, value)
            else:
                regular_queue.enqueue(value)
        actions = conn.execute(
            "SELECT id, action_json FROM undo_actions ORDER BY id"
        ).fetchall()
        for action in actions:
            undo_stack.push({"id": action["id"], "action": json.loads(action["action_json"])})


def parse_items(conn, items):
    if not isinstance(items, list) or not items:
        fail("At least one order item is required.")
    prepared = []
    total = 0.0
    for entry in items:
        if not isinstance(entry, dict):
            fail("Each order item must be an object.")
        try:
            item_id = int(entry.get("menu_item_id", entry.get("id")))
            raw_quantity = entry.get("quantity")
            quantity = int(raw_quantity)
        except (TypeError, ValueError):
            fail("Each item requires a valid menu_item_id and quantity.")
        if isinstance(raw_quantity, bool) or str(raw_quantity).strip() != str(quantity):
            fail("Item quantity must be a whole number.")
        if quantity < 1 or quantity > 99:
            fail("Item quantity must be between 1 and 99.")
        item = conn.execute(
            "SELECT id, name, price FROM menu_items WHERE id = ? AND available = 1",
            (item_id,),
        ).fetchone()
        if item is None:
            fail("Menu item {} is unavailable.".format(item_id))
        line_total = round(item["price"] * quantity, 2)
        total += line_total
        prepared.append(
            {
                "menu_item_id": item["id"],
                "name": item["name"],
                "unit_price": item["price"],
                "quantity": quantity,
            }
        )
    return prepared, round(total, 2)


def insert_items(conn, internal_id, items):
    conn.executemany(
        """INSERT INTO order_items(order_id, menu_item_id, name, unit_price, quantity)
           VALUES (?, ?, ?, ?, ?)""",
        [
            (
                internal_id, item["menu_item_id"], item["name"],
                item["unit_price"], item["quantity"],
            )
            for item in items
        ],
    )


def table_exists(conn, table_id):
    if table_id is None:
        return
    if not isinstance(table_id, int) or conn.execute(
        "SELECT 1 FROM dining_tables WHERE id = ?", (table_id,)
    ).fetchone() is None:
        fail("Selected table does not exist.")


def graph_from_db(conn):
    graph = TableGraph()
    for row in conn.execute("SELECT id FROM dining_tables ORDER BY id"):
        graph.add_vertex(row["id"])
    for row in conn.execute("SELECT table_id, neighbor_id FROM table_connections"):
        graph.add_edge(row["table_id"], row["neighbor_id"])
    return graph


def category_tree(conn):
    tree = CategoryTree()
    rows = conn.execute("SELECT id, name, parent_id FROM menu_categories ORDER BY name").fetchall()
    pending = [dict(row) for row in rows]
    while pending:
        progressed = False
        for row in pending[:]:
            if row["parent_id"] is None or tree.find(row["parent_id"]) is not None:
                tree.add(row["id"], row["name"], row["parent_id"])
                pending.remove(row)
                progressed = True
        if not progressed:
            fail("Menu categories contain an invalid parent relationship.", 500)
    return tree


@app.errorhandler(APIError)
def handle_api_error(error):
    return jsonify({"error": error.message}), error.status


@app.errorhandler(404)
def handle_not_found(_error):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Resource not found."}), 404
    return "Page not found", 404


@app.errorhandler(500)
def handle_internal_error(error):
    app.logger.exception("Unhandled server error: %s", error)
    return jsonify({"error": "An unexpected server error occurred."}), 500


@app.get("/")
def dashboard_page():
    return send_from_directory(FRONTEND, "index.html")


@app.get("/orders")
def orders_page():
    return send_from_directory(FRONTEND, "orders.html")


@app.get("/tables")
def tables_page():
    return send_from_directory(FRONTEND, "tables.html")


@app.get("/menu")
def menu_page():
    return send_from_directory(FRONTEND, "menu.html")


@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})


@app.get("/api/dashboard")
def dashboard():
    with connection() as conn:
        statuses = {
            row["status"]: row["count"]
            for row in conn.execute("SELECT status, COUNT(*) AS count FROM orders GROUP BY status")
        }
        tables = {
            row["status"]: row["count"]
            for row in conn.execute(
                "SELECT status, COUNT(*) AS count FROM dining_tables GROUP BY status"
            )
        }
        recent = conn.execute(
            "SELECT order_id FROM orders ORDER BY created_at DESC, id DESC LIMIT 6"
        ).fetchall()
        return jsonify(
            {
                "total_orders": sum(statuses.values()),
                "orders_by_status": {status: statuses.get(status, 0) for status in sorted(VALID_STATUSES)},
                "available_tables": tables.get("Available", 0),
                "occupied_tables": tables.get("Occupied", 0),
                "reserved_tables": tables.get("Reserved", 0),
                "recent_orders": [order_record(conn, row["order_id"]) for row in recent],
            }
        )


@app.get("/api/orders")
def list_orders():
    values = list(reversed(orders_list.to_list()))
    query = request.args.get("q", "").strip().lower()
    status = request.args.get("status")
    if query:
        values = [value for value in values if query in value["order_id"].lower()]
    if status:
        if status not in VALID_STATUSES:
            fail("Unknown order status.")
        values = [value for value in values if value["status"] == status]
    return jsonify(to_array(values))


@app.post("/api/orders")
def create_order():
    data = json_object()
    table_id = data.get("table_id")
    if table_id not in (None, ""):
        try:
            table_id = int(table_id)
        except (TypeError, ValueError):
            fail("table_id must be an integer.")
    else:
        table_id = None
    if not isinstance(data.get("urgent", False), bool):
        fail("urgent must be true or false.")
    with connection() as conn:
        table_exists(conn, table_id)
        table_status_before = None
        if table_id is not None:
            table_status_before = conn.execute(
                "SELECT status FROM dining_tables WHERE id = ?", (table_id,)
            ).fetchone()["status"]
        items, total = parse_items(conn, data.get("items"))
        order_id = "ORD-" + uuid.uuid4().hex[:12].upper()
        created_at = utc_now()
        cursor = conn.execute(
            """INSERT INTO orders(order_id, table_id, status, urgent, created_at, total)
               VALUES (?, ?, 'Pending', ?, ?, ?)""",
            (order_id, table_id, int(data.get("urgent", False)), created_at, total),
        )
        insert_items(conn, cursor.lastrowid, items)
        if table_id is not None:
            conn.execute(
                "UPDATE dining_tables SET status = 'Occupied' WHERE id = ?", (table_id,)
            )
        add_undo_action(
            conn,
            {
                "type": "create",
                "order_id": order_id,
                "table_id": table_id,
                "table_status_before": table_status_before,
            },
        )
        result = order_record(conn, order_id)
    rebuild_runtime()
    return jsonify(result), 201


@app.get("/api/orders/<order_id>")
def get_order(order_id):
    value = orders_list.find(lambda order: order["order_id"] == order_id)
    if value is not None:
        return jsonify(value)
    with connection() as conn:
        result = order_record(conn, order_id)
        if result is None:
            fail("Order not found.", 404)
        return jsonify(result)


@app.put("/api/orders/<order_id>")
def update_order(order_id):
    data = json_object()
    with connection() as conn:
        before = order_snapshot(conn, order_id)
        if before is None:
            fail("Order not found.", 404)
        status = data.get("status", before["status"])
        urgent = data.get("urgent", before["urgent"])
        if not isinstance(status, str) or status not in VALID_STATUSES:
            fail("status must be Pending, Preparing, Ready, or Delivered.")
        if not isinstance(urgent, bool):
            fail("urgent must be true or false.")
        items = None
        total = before["total"]
        if "items" in data:
            items, total = parse_items(conn, data["items"])
        conn.execute(
            "UPDATE orders SET status = ?, urgent = ?, total = ? WHERE order_id = ?",
            (status, int(urgent), total, order_id),
        )
        if items is not None:
            conn.execute("DELETE FROM order_items WHERE order_id = ?", (before["id"],))
            insert_items(conn, before["id"], items)
        add_undo_action(conn, {"type": "restore", "snapshot": before})
        result = order_record(conn, order_id)
    orders_list.replace(lambda order: order["order_id"] == order_id, result)
    rebuild_runtime()
    return jsonify(result)


@app.delete("/api/orders/<order_id>")
def delete_order(order_id):
    with connection() as conn:
        before = order_snapshot(conn, order_id)
        if before is None:
            fail("Order not found.", 404)
        add_undo_action(conn, {"type": "restore", "snapshot": before})
        conn.execute("DELETE FROM orders WHERE order_id = ?", (order_id,))
    orders_list.remove(lambda order: order["order_id"] == order_id)
    rebuild_runtime()
    return jsonify({"message": "Order deleted.", "order_id": order_id})


@app.get("/api/queue")
def get_queue():
    return jsonify({"type": "FIFO", "orders": regular_queue.to_list(), "length": len(regular_queue)})


@app.post("/api/queue/enqueue")
def enqueue_order():
    data = json_object()
    order_id = data.get("order_id")
    if not isinstance(order_id, str) or not order_id:
        fail("order_id is required.")
    with connection() as conn:
        value = order_record(conn, order_id)
        if value is None:
            fail("Order not found.", 404)
        if value["status"] != "Pending" or value["urgent"]:
            fail("Only regular pending orders can be added to the FIFO queue.")
    rebuild_runtime()
    return jsonify({"message": "Pending order is queued by arrival time.", "queue": regular_queue.to_list()})


def dispatch_next(urgent_only=False):
    selected = None
    with connection() as conn:
        if len(urgent_queue) and not urgent_only:
            selected = urgent_queue.peek()
        elif len(urgent_queue) and urgent_only:
            selected = urgent_queue.peek()
        elif not urgent_only and len(regular_queue):
            selected = regular_queue.front.value
        if selected is None:
            fail("There are no eligible pending orders.", 409)
        before = order_snapshot(conn, selected["order_id"])
        conn.execute(
            "UPDATE orders SET status = 'Preparing' WHERE order_id = ?",
            (selected["order_id"],),
        )
        add_undo_action(conn, {"type": "restore", "snapshot": before})
        result = order_record(conn, selected["order_id"])
    if selected["urgent"]:
        urgent_queue.pop()
    else:
        regular_queue.dequeue()
    rebuild_runtime()
    return result


@app.post("/api/queue/dequeue")
def dequeue_order():
    return jsonify({"order": dispatch_next()})


@app.get("/api/priority-queue")
def get_priority_queue():
    return jsonify(
        {
            "type": "Min Heap",
            "orders": urgent_queue.to_list(),
            "length": len(urgent_queue),
            "policy": "Urgent pending orders are dispatched before regular FIFO orders.",
        }
    )


@app.post("/api/priority-queue")
def mark_urgent():
    data = json_object()
    order_id = data.get("order_id")
    if not isinstance(order_id, str) or not order_id:
        fail("order_id is required.")
    with connection() as conn:
        before = order_snapshot(conn, order_id)
        if before is None:
            fail("Order not found.", 404)
        if before["status"] != "Pending":
            fail("Only pending orders can be marked urgent.", 409)
        conn.execute("UPDATE orders SET urgent = 1 WHERE order_id = ?", (order_id,))
        add_undo_action(conn, {"type": "restore", "snapshot": before})
        result = order_record(conn, order_id)
    rebuild_runtime()
    return jsonify(result)


@app.post("/api/priority-queue/dequeue")
def dequeue_urgent_order():
    if not len(urgent_queue):
        fail("There are no urgent pending orders.", 409)
    return jsonify({"order": dispatch_next(urgent_only=True)})


@app.get("/api/undo/history")
def undo_history():
    with connection() as conn:
        rows = conn.execute(
            "SELECT id, created_at FROM undo_actions ORDER BY id DESC LIMIT 20"
        ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.post("/api/undo")
def undo():
    if undo_stack.is_empty():
        fail("There is no operation to undo.", 409)
    entry = undo_stack.peek()
    action = entry["action"]
    with connection() as conn:
        current = conn.execute(
            "SELECT id FROM undo_actions WHERE id = ?", (entry["id"],)
        ).fetchone()
        if current is None:
            rebuild_runtime()
            fail("Undo history changed. Please retry.", 409)
        if action["type"] == "create":
            conn.execute("DELETE FROM orders WHERE order_id = ?", (action["order_id"],))
            if action.get("table_id") is not None:
                conn.execute(
                    "UPDATE dining_tables SET status = ? WHERE id = ?",
                    (action["table_status_before"], action["table_id"]),
                )
        elif action["type"] == "restore":
            restore_snapshot(conn, action["snapshot"])
        conn.execute("DELETE FROM undo_actions WHERE id = ?", (entry["id"],))
    undo_stack.pop()
    rebuild_runtime()
    return jsonify({"message": "Last order operation was undone."})


@app.get("/api/tables")
def list_tables():
    with connection() as conn:
        rows = conn.execute(
            """SELECT t.*, COUNT(CASE WHEN o.status != 'Delivered' THEN 1 END) AS active_orders
               FROM dining_tables t LEFT JOIN orders o ON o.table_id = t.id
               GROUP BY t.id ORDER BY t.id"""
        ).fetchall()
        return jsonify(to_array([dict(row) for row in rows]))


@app.post("/api/tables")
def create_table():
    data = json_object()
    name = data.get("name")
    capacity = data.get("capacity", 4)
    if not isinstance(name, str) or not name.strip():
        fail("Table name is required.")
    try:
        parsed_capacity = int(capacity)
    except (TypeError, ValueError):
        fail("capacity must be an integer.")
    if isinstance(capacity, bool) or str(capacity).strip() != str(parsed_capacity):
        fail("capacity must be a whole number.")
    capacity = parsed_capacity
    if capacity < 1 or capacity > 50:
        fail("capacity must be between 1 and 50.")
    try:
        with connection() as conn:
            cursor = conn.execute(
                "INSERT INTO dining_tables(name, capacity) VALUES (?, ?)",
                (name.strip(), capacity),
            )
            result = dict(conn.execute(
                "SELECT * FROM dining_tables WHERE id = ?", (cursor.lastrowid,)
            ).fetchone())
    except Exception as error:
        if "UNIQUE constraint failed" in str(error):
            fail("A table with that name already exists.", 409)
        raise
    return jsonify(result), 201


@app.put("/api/tables/<int:table_id>")
def update_table(table_id):
    data = json_object()
    status = data.get("status")
    if status not in {"Available", "Occupied", "Reserved"}:
        fail("status must be Available, Occupied, or Reserved.")
    with connection() as conn:
        cursor = conn.execute(
            "UPDATE dining_tables SET status = ? WHERE id = ?", (status, table_id)
        )
        if cursor.rowcount == 0:
            fail("Table not found.", 404)
        result = dict(conn.execute(
            "SELECT * FROM dining_tables WHERE id = ?", (table_id,)
        ).fetchone())
    return jsonify(result)


@app.get("/api/menu")
def list_menu():
    with connection() as conn:
        category = request.args.get("category")
        query = """SELECT m.id, m.name, m.price, m.category_id, m.available,
                          c.name AS category
                   FROM menu_items m JOIN menu_categories c ON c.id = m.category_id"""
        params = ()
        if category:
            query += " WHERE c.name = ? OR CAST(c.id AS TEXT) = ?"
            params = (category, category)
        query += " ORDER BY c.name, m.name"
        return jsonify(to_array([dict(row) for row in conn.execute(query, params)]))


@app.post("/api/menu")
def create_menu_item():
    data = json_object()
    name = data.get("name")
    try:
        price = float(data.get("price"))
        category_id = int(data.get("category_id"))
    except (TypeError, ValueError):
        fail("A valid price and category_id are required.")
    if not isinstance(name, str) or not name.strip():
        fail("Product name is required.")
    if not math.isfinite(price) or price < 0 or price > 100000:
        fail("Price must be between 0 and 100000.")
    with connection() as conn:
        if conn.execute("SELECT 1 FROM menu_categories WHERE id = ?", (category_id,)).fetchone() is None:
            fail("Category not found.", 404)
        cursor = conn.execute(
            "INSERT INTO menu_items(name, price, category_id) VALUES (?, ?, ?)",
            (name.strip(), round(price, 2), category_id),
        )
        result = dict(conn.execute(
            """SELECT m.id, m.name, m.price, m.category_id, m.available, c.name AS category
               FROM menu_items m JOIN menu_categories c ON c.id = m.category_id
               WHERE m.id = ?""",
            (cursor.lastrowid,),
        ).fetchone())
    return jsonify(result), 201


@app.put("/api/menu/<int:item_id>")
def update_menu_item(item_id):
    data = json_object()
    with connection() as conn:
        old = conn.execute("SELECT * FROM menu_items WHERE id = ?", (item_id,)).fetchone()
        if old is None:
            fail("Menu item not found.", 404)
        name = data.get("name", old["name"])
        price = data.get("price", old["price"])
        category_id = data.get("category_id", old["category_id"])
        available = data.get("available", bool(old["available"]))
        try:
            price, category_id = float(price), int(category_id)
        except (TypeError, ValueError):
            fail("price and category_id must be valid.")
        if not isinstance(name, str) or not name.strip() or not math.isfinite(price) or price < 0 or price > 100000:
            fail("Provide a product name and a valid non-negative price.")
        if not isinstance(available, bool):
            fail("available must be true or false.")
        if conn.execute("SELECT 1 FROM menu_categories WHERE id = ?", (category_id,)).fetchone() is None:
            fail("Category not found.", 404)
        conn.execute(
            "UPDATE menu_items SET name = ?, price = ?, category_id = ?, available = ? WHERE id = ?",
            (name.strip(), round(price, 2), category_id, int(available), item_id),
        )
        result = dict(conn.execute(
            """SELECT m.id, m.name, m.price, m.category_id, m.available, c.name AS category
               FROM menu_items m JOIN menu_categories c ON c.id = m.category_id
               WHERE m.id = ?""",
            (item_id,),
        ).fetchone())
    return jsonify(result)


@app.delete("/api/menu/<int:item_id>")
def delete_menu_item(item_id):
    with connection() as conn:
        cursor = conn.execute("DELETE FROM menu_items WHERE id = ?", (item_id,))
        if cursor.rowcount == 0:
            fail("Menu item not found.", 404)
    return jsonify({"message": "Menu item deleted."})


@app.get("/api/menu/categories")
def list_categories():
    with connection() as conn:
        return jsonify(to_array([
            dict(row) for row in conn.execute(
                "SELECT id, name, parent_id FROM menu_categories ORDER BY name"
            )
        ]))


@app.post("/api/menu/categories")
def create_category():
    data = json_object()
    name = data.get("name")
    parent_id = data.get("parent_id")
    if not isinstance(name, str) or not name.strip():
        fail("Category name is required.")
    if parent_id is not None:
        try:
            parent_id = int(parent_id)
        except (TypeError, ValueError):
            fail("parent_id must be an integer or null.")
    try:
        with connection() as conn:
            if parent_id is not None and conn.execute(
                "SELECT 1 FROM menu_categories WHERE id = ?", (parent_id,)
            ).fetchone() is None:
                fail("Parent category not found.", 404)
            cursor = conn.execute(
                "INSERT INTO menu_categories(name, parent_id) VALUES (?, ?)",
                (name.strip(), parent_id),
            )
            result = dict(conn.execute(
                "SELECT id, name, parent_id FROM menu_categories WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone())
    except Exception as error:
        if "UNIQUE constraint failed" in str(error):
            fail("A category with that name already exists.", 409)
        raise
    return jsonify(result), 201


@app.get("/api/menu/tree")
def get_menu_tree():
    with connection() as conn:
        return jsonify(category_tree(conn).preorder())


@app.get("/api/graph")
def get_graph():
    with connection() as conn:
        graph = graph_from_db(conn)
        tables = {
            row["id"]: {"id": row["id"], "name": row["name"], "status": row["status"]}
            for row in conn.execute("SELECT id, name, status FROM dining_tables")
        }
        return jsonify(
            {
                "vertices": [tables[vertex] for vertex in graph.adjacency],
                "adjacency": {str(key): value for key, value in graph.adjacency.items()},
            }
        )


@app.get("/api/graph/bfs/<int:start>")
def graph_bfs(start):
    with connection() as conn:
        result = graph_from_db(conn).bfs(start)
        if result is None:
            fail("Starting table not found.", 404)
        return jsonify({"algorithm": "BFS", "start": start, "order": result})


@app.get("/api/graph/dfs/<int:start>")
def graph_dfs(start):
    with connection() as conn:
        result = graph_from_db(conn).dfs(start)
        if result is None:
            fail("Starting table not found.", 404)
        return jsonify({"algorithm": "DFS", "start": start, "order": result})


@app.get("/api/graph/path/<int:start>/<int:end>")
def graph_path(start, end):
    with connection() as conn:
        result = graph_from_db(conn).path(start, end)
        if result is None:
            fail("No path exists between these tables.", 404)
        return jsonify({"start": start, "end": end, "path": result})


@app.post("/api/graph/edges")
def create_graph_edge():
    data = json_object()
    try:
        first, second = int(data.get("from")), int(data.get("to"))
    except (TypeError, ValueError):
        fail("Both from and to table IDs are required.")
    if first == second:
        fail("A table cannot be connected to itself.")
    with connection() as conn:
        table_exists(conn, first)
        table_exists(conn, second)
        conn.execute(
            "INSERT OR IGNORE INTO table_connections(table_id, neighbor_id) VALUES (?, ?)",
            (first, second),
        )
        conn.execute(
            "INSERT OR IGNORE INTO table_connections(table_id, neighbor_id) VALUES (?, ?)",
            (second, first),
        )
        graph = graph_from_db(conn)
    return jsonify({"message": "Walkway added.", "adjacency": graph.adjacency}), 201


@app.cli.command("init-db")
def init_db_command():
    initialize_database()
    rebuild_runtime()
    print("Database initialized.")


initialize_database()
rebuild_runtime()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True, use_reloader=False)
