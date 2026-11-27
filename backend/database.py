import sqlite3
from contextlib import contextmanager
from pathlib import Path


DATABASE_PATH = Path(__file__).resolve().parent / "restaurant.db"


@contextmanager
def connection():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize_database():
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS menu_categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                parent_id INTEGER REFERENCES menu_categories(id) ON DELETE RESTRICT
            );
            CREATE TABLE IF NOT EXISTS menu_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                price REAL NOT NULL CHECK(price >= 0),
                category_id INTEGER NOT NULL REFERENCES menu_categories(id) ON DELETE RESTRICT,
                available INTEGER NOT NULL DEFAULT 1 CHECK(available IN (0, 1))
            );
            CREATE TABLE IF NOT EXISTS dining_tables (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                capacity INTEGER NOT NULL DEFAULT 4 CHECK(capacity > 0),
                status TEXT NOT NULL DEFAULT 'Available'
                    CHECK(status IN ('Available', 'Occupied', 'Reserved'))
            );
            CREATE TABLE IF NOT EXISTS table_connections (
                table_id INTEGER NOT NULL REFERENCES dining_tables(id) ON DELETE CASCADE,
                neighbor_id INTEGER NOT NULL REFERENCES dining_tables(id) ON DELETE CASCADE,
                PRIMARY KEY (table_id, neighbor_id),
                CHECK (table_id != neighbor_id)
            );
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL UNIQUE,
                table_id INTEGER REFERENCES dining_tables(id) ON DELETE SET NULL,
                status TEXT NOT NULL DEFAULT 'Pending'
                    CHECK(status IN ('Pending', 'Preparing', 'Ready', 'Delivered')),
                urgent INTEGER NOT NULL DEFAULT 0 CHECK(urgent IN (0, 1)),
                created_at TEXT NOT NULL,
                total REAL NOT NULL DEFAULT 0 CHECK(total >= 0)
            );
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
                menu_item_id INTEGER REFERENCES menu_items(id) ON DELETE SET NULL,
                name TEXT NOT NULL,
                unit_price REAL NOT NULL CHECK(unit_price >= 0),
                quantity INTEGER NOT NULL CHECK(quantity > 0)
            );
            CREATE TABLE IF NOT EXISTS undo_actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_orders_status_created
                ON orders(status, created_at);
            CREATE INDEX IF NOT EXISTS idx_order_items_order
                ON order_items(order_id);
            """
        )
        if conn.execute("SELECT COUNT(*) FROM menu_categories").fetchone()[0] == 0:
            food_id = conn.execute(
                "INSERT INTO menu_categories(name) VALUES (?)", ("Food",)
            ).lastrowid
            drinks_id = conn.execute(
                "INSERT INTO menu_categories(name) VALUES (?)", ("Drinks",)
            ).lastrowid
            category_ids = {}
            for name in ("Pizza", "Burger", "Pasta"):
                category_ids[name] = conn.execute(
                    "INSERT INTO menu_categories(name, parent_id) VALUES (?, ?)",
                    (name, food_id),
                ).lastrowid
            for name in ("Hot Drinks", "Cold Drinks"):
                category_ids[name] = conn.execute(
                    "INSERT INTO menu_categories(name, parent_id) VALUES (?, ?)",
                    (name, drinks_id),
                ).lastrowid
            samples = (
                ("Margherita Pizza", 12.50, category_ids["Pizza"]),
                ("Classic Burger", 10.00, category_ids["Burger"]),
                ("Pasta Alfredo", 11.75, category_ids["Pasta"]),
                ("Cappuccino", 4.00, category_ids["Hot Drinks"]),
                ("Fresh Lemonade", 3.50, category_ids["Cold Drinks"]),
            )
            conn.executemany(
                "INSERT INTO menu_items(name, price, category_id) VALUES (?, ?, ?)",
                samples,
            )
        if conn.execute("SELECT COUNT(*) FROM dining_tables").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO dining_tables(name, capacity) VALUES (?, ?)",
                [("Table {}".format(number), 4) for number in range(1, 9)],
            )
        if conn.execute("SELECT COUNT(*) FROM table_connections").fetchone()[0] == 0:
            conn.executemany(
                "INSERT OR IGNORE INTO table_connections(table_id, neighbor_id) VALUES (?, ?)",
                [(1, 2), (2, 1), (2, 3), (3, 2), (2, 4), (4, 2),
                 (4, 5), (5, 4), (5, 6), (6, 5), (5, 7), (7, 5), (7, 8), (8, 7)],
            )
