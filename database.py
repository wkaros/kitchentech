"""
Модуль работы с базой данных SQLite для интернет-магазина KitchenTech.
Содержит схему из 6 таблиц (users, products, orders, order_items,
revoked_tokens, contact_messages), автоинициализацию, миграции
и наполнение каталога (15 моделей встраиваемой техники).
Все SQL-запросы строго параметризованы (плейсхолдеры ?).
"""

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

import bcrypt
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DB_PATH = Path(os.getenv("DATABASE_PATH") or str(BASE_DIR / "kitchentech.db"))


def get_connection() -> sqlite3.Connection:
    """Создает подключение к SQLite с включенной проверкой внешних ключей."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


SEED_PRODUCTS: list[dict[str, Any]] = [
    {
        "name": "Духовой шкаф Bosch",
        "category": "oven",
        "brand": "bosch",
        "price": 35000,
        "width": 59.4,
        "height": 59.5,
        "depth": 54.8,
        "niche_width": 56.8,
        "niche_height": 59.5,
        "niche_depth": 55.0,
        "niche_specs": "56-56.8 x 58.5-59.5 x 55 см",
        "stock": 100,
        "short_type": "Электрический",
        "capacity_spec": "Объем: 71 л",
        "description": "Современный духовой шкаф с 3D-конвекцией и функцией каталитической самоочистки. Идеально подходит для стандартных кухонных гарнитуров.",
        "image": "images/Bosch oven 1.jpg",
        "gallery": [
            {"src": "images/Bosch oven 1.jpg", "alt": "Встраиваемый духовой шкаф Bosch — фронтальный вид"},
            {"src": "images/Bosch oven 2.jpg", "alt": "Духовой шкаф Bosch — камера и панель управления"},
            {"src": "images/Bosch oven 3.jpg", "alt": "Духовой шкаф Bosch — дополнительный ракурс"},
        ],
        "is_popular": 1,
    },
    {
        "name": "Варочная панель Electrolux",
        "category": "hob",
        "brand": "electrolux",
        "price": 29000,
        "width": 56.0,
        "height": 4.6,
        "depth": 49.0,
        "niche_width": 56.0,
        "niche_height": 4.6,
        "niche_depth": 49.0,
        "niche_specs": "56 x 4.6 x 49 см",
        "stock": 100,
        "short_type": "Индукционная",
        "capacity_spec": "Мощность подключения: 7.2 кВт, 4 конфорки",
        "description": "Стеклокерамическая индукционная варочная панель с функцией Hob2Hood, таймером и сенсорным слайдером.",
        "image": "images/Electrolux cooktop 1.jpg",
        "gallery": [
            {"src": "images/Electrolux cooktop 1.jpg", "alt": "Встраиваемая варочная панель Electrolux — вид сверху"},
            {"src": "images/Electrolux cooktop 2.jpg", "alt": "Варочная панель Electrolux — сенсорное управление"},
            {"src": "images/Electrolux cooktop 3.jpg", "alt": "Варочная панель Electrolux — дополнительный ракурс"},
        ],
        "is_popular": 1,
    },
    {
        "name": "Вытяжка Elica",
        "category": "hood",
        "brand": "elica",
        "price": 18500,
        "width": 60.0,
        "height": 25.0,
        "depth": 28.0,
        "niche_width": 60.0,
        "niche_height": 25.0,
        "niche_depth": 28.0,
        "niche_specs": "60 x 25 x 28 см",
        "stock": 100,
        "short_type": "Полновстраиваемая",
        "capacity_spec": "Производительность: 650 м³/ч",
        "description": "Компактная вытяжка скрытого монтажа с LED-подсветкой рабочей зоны и низким уровнем шума.",
        "image": "images/Elica range hood 1.jpg",
        "gallery": [
            {"src": "images/Elica range hood 1.jpg", "alt": "Встраиваемая вытяжка Elica — общий вид"},
            {"src": "images/Elica range hood 2.jpg", "alt": "Вытяжка Elica — конструкция и панель управления"},
            {"src": "images/Elica range hood 3.jpg", "alt": "Вытяжка Elica — дополнительный ракурс"},
        ],
        "is_popular": 1,
    },
    {
        "name": "Посудомойка Siemens",
        "category": "dishwasher",
        "brand": "siemens",
        "price": 55000,
        "width": 60.0,
        "height": 81.5,
        "depth": 55.0,
        "niche_width": 60.0,
        "niche_height": 87.5,
        "niche_depth": 55.0,
        "niche_specs": "60 x 81.5-87.5 x 55 см",
        "stock": 100,
        "short_type": "Полноразмерная встраиваемая",
        "capacity_spec": "Вместимость: 14 комплектов посуды",
        "description": "Тихая посудомоечная машина с инверторным двигателем iQdrive, лучом на полу timeLight и защитой от протечек AquaStop.",
        "image": "images/Siemens dishwasher 1.jpg",
        "gallery": [
            {"src": "images/Siemens dishwasher 1.jpg", "alt": "Встраиваемая посудомоечная машина Siemens — общий вид"},
            {"src": "images/Siemens dishwasher 2.jpg", "alt": "Посудомоечная машина Siemens — внутренние корзины"},
            {"src": "images/Siemens dishwasher 3.jpg", "alt": "Посудомоечная машина Siemens — дополнительный ракурс"},
        ],
        "is_popular": 1,
    },
    {
        "name": "СВЧ-печь Samsung",
        "category": "microwave",
        "brand": "samsung",
        "price": 22000,
        "width": 56.0,
        "height": 38.0,
        "depth": 32.0,
        "niche_width": 56.0,
        "niche_height": 38.0,
        "niche_depth": 35.0,
        "niche_specs": "56 x 38 x 35 см",
        "stock": 100,
        "short_type": "Встраиваемая с грилем",
        "capacity_spec": "Объем: 23 л, мощность 800 Вт",
        "description": "Микроволновая печь с биокерамическим покрытием камеры, функцией быстрой разморозки и кварцевым грилем.",
        "image": "images/Samsung microwave oven 1.jpg",
        "gallery": [
            {"src": "images/Samsung microwave oven 1.jpg", "alt": "Встраиваемая микроволновая печь Samsung — общий вид"},
            {"src": "images/Samsung microwave oven 2.jpg", "alt": "Микроволновая печь Samsung — открытая камера"},
            {"src": "images/Samsung microwave oven 3.jpg", "alt": "Микроволновая печь Samsung — дополнительный ракурс"},
        ],
        "is_popular": 0,
    },
    {
        "name": "Холодильник LG",
        "category": "fridge",
        "brand": "lg",
        "price": 85000,
        "width": 54.0,
        "height": 177.0,
        "depth": 55.0,
        "niche_width": 56.0,
        "niche_height": 177.6,
        "niche_depth": 55.5,
        "niche_specs": "56 x 177.6 x 55.5 см",
        "stock": 100,
        "short_type": "Двухкамерный Total No Frost",
        "capacity_spec": "Общий объем: 268 л",
        "description": "Встраиваемый холодильник с инверторным компрессором Smart Inverter, зоной свежести и равномерным охлаждением DoorCooling+.",
        "image": "images/LG Refrigerator 1.jpg",
        "gallery": [
            {"src": "images/LG Refrigerator 1.jpg", "alt": "Встраиваемый холодильник LG — общий вид"},
            {"src": "images/LG Refrigerator 2.jpg", "alt": "Холодильник LG — внутреннее пространство и полки"},
            {"src": "images/LG Refrigerator 3.jpg", "alt": "Холодильник LG — дополнительный ракурс"},
        ],
        "is_popular": 1,
    },
    {
        "name": "Духовой шкаф Gorenje",
        "category": "oven",
        "brand": "gorenje",
        "price": 39000,
        "width": 59.5,
        "height": 59.5,
        "depth": 56.4,
        "niche_width": 56.4,
        "niche_height": 60.0,
        "niche_depth": 55.0,
        "niche_specs": "56-56.4 x 59-60 x 55 см",
        "stock": 100,
        "short_type": "Электрический с паром",
        "capacity_spec": "Объем: 77 л (BigSpace)",
        "description": "Сводчатая форма камеры HomeMade Plus обеспечивает равномерное пропекание. Оснащен функцией добавления пара ExtraSteam и очисткой AquaClean.",
        "image": "images/Gorenje oven 1.jpg",
        "gallery": [
            {"src": "images/Gorenje oven 1.jpg", "alt": "Встраиваемый духовой шкаф Gorenje — фронтальный вид"},
            {"src": "images/Gorenje oven 2.jpg", "alt": "Духовой шкаф Gorenje — внутреннее пространство камеры"},
            {"src": "images/Gorenje oven 3.jpg", "alt": "Духовой шкаф Gorenje — дополнительный ракурс"},
        ],
        "is_popular": 0,
    },
    {
        "name": "Варочная панель Hansa",
        "category": "hob",
        "brand": "hansa",
        "price": 21000,
        "width": 56.0,
        "height": 5.0,
        "depth": 49.0,
        "niche_width": 56.0,
        "niche_height": 5.0,
        "niche_depth": 49.0,
        "niche_specs": "56 x 5 x 49 см",
        "stock": 100,
        "short_type": "Электрическая Hi-Light",
        "capacity_spec": "Мощность: 6.5 кВт, 4 конфорки",
        "description": "Практичная стеклокерамическая панель с зоной расширения под утятницу, индикатором остаточного тепла и блокировкой от детей.",
        "image": "images/Hansa cooktop 1.jpg",
        "gallery": [
            {"src": "images/Hansa cooktop 1.jpg", "alt": "Встраиваемая варочная панель Hansa — вид сверху"},
            {"src": "images/Hansa cooktop 2.jpg", "alt": "Варочная панель Hansa — зоны нагрева и управление"},
            {"src": "images/Hansa cooktop 3.jpg", "alt": "Варочная панель Hansa — дополнительный ракурс"},
        ],
        "is_popular": 0,
    },
    {
        "name": "Вытяжка Krona",
        "category": "hood",
        "brand": "krona",
        "price": 12000,
        "width": 50.0,
        "height": 17.0,
        "depth": 28.0,
        "niche_width": 50.0,
        "niche_height": 17.0,
        "niche_depth": 28.0,
        "niche_specs": "50 x 17 x 28 см",
        "stock": 100,
        "short_type": "Телескопическая встраиваемая",
        "capacity_spec": "Производительность: 500 м³/ч",
        "description": "Компактная телескопическая вытяжка шириной 50 см для небольших кухонь. Работает в режимах отвода и рециркуляции.",
        "image": "images/Krona range hood 1.jpg",
        "gallery": [
            {"src": "images/Krona range hood 1.jpg", "alt": "Встраиваемая вытяжка Krona — общий вид"},
            {"src": "images/Krona range hood 2.jpg", "alt": "Вытяжка Krona — выдвижная панель и фильтры"},
            {"src": "images/Krona range hood 3.jpg", "alt": "Вытяжка Krona — дополнительный ракурс"},
        ],
        "is_popular": 0,
    },
    {
        "name": "Посудомойка Beko",
        "category": "dishwasher",
        "brand": "beko",
        "price": 30000,
        "width": 45.0,
        "height": 82.0,
        "depth": 55.0,
        "niche_width": 45.0,
        "niche_height": 87.0,
        "niche_depth": 55.0,
        "niche_specs": "45 x 82-87 x 55 см",
        "stock": 100,
        "short_type": "Узкая встраиваемая",
        "capacity_spec": "Вместимость: 10 комплектов посуды",
        "description": "Узкая посудомоечная машина шириной 45 см с программой быстрой мойки Quick&Shine и регулируемой по высоте верхней корзиной.",
        "image": "images/Dishwasher beko 1.jpg",
        "gallery": [
            {"src": "images/Dishwasher beko 1.jpg", "alt": "Встраиваемая посудомоечная машина Beko — общий вид"},
            {"src": "images/Dishwasher beko 2.jpg", "alt": "Встраиваемая посудомоечная машина Beko — внутренние корзины и камера"},
            {"src": "images/Dishwasher beko 3.jpg", "alt": "Встраиваемая посудомоечная машина Beko — дополнительный ракурс"},
        ],
        "is_popular": 0,
    },
    {
        "name": "СВЧ-печь Midea",
        "category": "microwave",
        "brand": "midea",
        "price": 19000,
        "width": 56.0,
        "height": 38.0,
        "depth": 50.0,
        "niche_width": 56.0,
        "niche_height": 38.0,
        "niche_depth": 50.0,
        "niche_specs": "56 x 38 x 50 см",
        "stock": 100,
        "short_type": "Встраиваемая с автопрограммами",
        "capacity_spec": "Объем: 25 л, мощность 900 Вт",
        "description": "Вместительная встраиваемая микроволновая печь с камерой из нержавеющей стали, 8 автоматическими рецептами и сенсорным управлением.",
        "image": "images/Microwave oven midea 1.jpg",
        "gallery": [
            {"src": "images/Microwave oven midea 1.jpg", "alt": "Встраиваемая микроволновая печь Midea — общий вид"},
            {"src": "images/Microwave oven midea 2.jpg", "alt": "Микроволновая печь Midea — камера и панель управления"},
            {"src": "images/Microwave oven midea 3.jpg", "alt": "Микроволновая печь Midea — дополнительный ракурс"},
        ],
        "is_popular": 0,
    },
    {
        "name": "Холодильник Liebherr",
        "category": "fridge",
        "brand": "liebherr",
        "price": 110000,
        "width": 56.0,
        "height": 177.0,
        "depth": 55.0,
        "niche_width": 57.0,
        "niche_height": 178.8,
        "niche_depth": 55.0,
        "niche_specs": "56-57 x 177.2-178.8 x 55 см",
        "stock": 100,
        "short_type": "Двухкамерный BioFresh + NoFrost",
        "capacity_spec": "Общий объем: 254 л",
        "description": "Премиальный встраиваемый холодильник с независимыми контурами DuoCooling, доводчиком двери SoftSystem и контейнерами BioFresh.",
        "image": "images/Fridge liebherr 1.jpg",
        "gallery": [
            {"src": "images/Fridge liebherr 1.jpg", "alt": "Встраиваемый холодильник Liebherr — общий вид"},
            {"src": "images/Fridge liebherr 2.jpg", "alt": "Холодильник Liebherr — внутренние камеры и полки"},
            {"src": "images/Fridge liebherr 3.jpg", "alt": "Холодильник Liebherr — дополнительный ракурс"},
        ],
        "is_popular": 0,
    },
    {
        "name": "Варочная панель Bosch",
        "category": "hob",
        "brand": "bosch",
        "price": 47500,
        "width": 59.2,
        "height": 5.1,
        "depth": 52.2,
        "niche_width": 56.0,
        "niche_height": 5.1,
        "niche_depth": 50.0,
        "niche_specs": "56 x 5.1 x 49-50 см",
        "stock": 100,
        "short_type": "Индукционная Serie 6",
        "capacity_spec": "Мощность: 7.4 кВт, 17 ступеней нагрева",
        "description": "Индукционная варочная панель Bosch с функцией PowerBoost (ускорение нагрева на 50%), панелью DirectSelect и автоотключением при перегреве.",
        "image": "images/var panel bosh 1.webp",
        "gallery": [
            {"src": "images/var panel bosh 1.webp", "alt": "Индукционная варочная панель Bosch — вид сверху"},
            {"src": "images/var panel bosh 2.jpg", "alt": "Варочная панель Bosch — сенсорная панель управления"},
            {"src": "images/var panel bosh 3.jpg", "alt": "Варочная панель Bosch — дополнительный ракурс"},
        ],
        "is_popular": 1,
    },
    {
        "name": "Вытяжка Siemens",
        "category": "hood",
        "brand": "siemens",
        "price": 34000,
        "width": 59.8,
        "height": 42.6,
        "depth": 29.0,
        "niche_width": 60.0,
        "niche_height": 42.6,
        "niche_depth": 29.0,
        "niche_specs": "60 x 42.6 x 29 см",
        "stock": 100,
        "short_type": "Телескопическая iQdrive",
        "capacity_spec": "Производительность: 728 м³/ч",
        "description": "Высокопроизводительная телескопическая вытяжка Siemens с бесщеточным мотором iQdrive, интенсивным режимом и жировыми фильтрами, пригодными для ПММ.",
        "image": "images/range hood siemens 1.jpg",
        "gallery": [
            {"src": "images/range hood siemens 1.jpg", "alt": "Встраиваемая вытяжка Siemens — фронтальный вид"},
            {"src": "images/range hood siemens 2.jpg", "alt": "Вытяжка Siemens — выдвижная панель и фильтры"},
            {"src": "images/range hood siemens 3.jpg", "alt": "Вытяжка Siemens — дополнительный ракурс"},
        ],
        "is_popular": 0,
    },
    {
        "name": "Холодильник Electrolux",
        "category": "fridge",
        "brand": "electrolux",
        "price": 92000,
        "width": 54.8,
        "height": 177.2,
        "depth": 54.9,
        "niche_width": 56.0,
        "niche_height": 178.0,
        "niche_depth": 55.0,
        "niche_specs": "56 x 178 x 55 см",
        "stock": 100,
        "short_type": "Двухкамерный TwinTech No Frost",
        "capacity_spec": "Общий объем: 256 л",
        "description": "Встраиваемый холодильник Electrolux с двойной системой охлаждения TwinTech No Frost, сохраняющей на 60% больше влаги в продуктах.",
        "image": "images/fridge electrolux 1.jpg",
        "gallery": [
            {"src": "images/fridge electrolux 1.jpg", "alt": "Встраиваемый холодильник Electrolux — общий вид"},
            {"src": "images/fridge electrolux 2.jpg", "alt": "Холодильник Electrolux — внутреннее пространство камер"},
            {"src": "images/fridge electrolux 3.jpg", "alt": "Холодильник Electrolux — полки и отделения свежести"},
        ],
        "is_popular": 0,
    },
]


def _get_table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {row["name"] for row in rows}


def init_db() -> None:
    """Создает таблицы базы данных, применяет миграции и наполняет каталог при первом запуске."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                token_version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            """
        )

        user_columns = _get_table_columns(conn, "users")
        if "token_version" not in user_columns:
            conn.execute(
                "ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1"
            )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS revoked_tokens (
                jti TEXT PRIMARY KEY,
                expires_at TEXT NOT NULL
            );
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                brand TEXT NOT NULL,
                price INTEGER NOT NULL CHECK (price >= 0),
                width REAL NOT NULL CHECK (width > 0),
                height REAL NOT NULL CHECK (height > 0),
                depth REAL NOT NULL CHECK (depth > 0),
                niche_width REAL NOT NULL CHECK (niche_width > 0),
                niche_height REAL NOT NULL CHECK (niche_height > 0),
                niche_depth REAL NOT NULL CHECK (niche_depth > 0),
                niche_specs TEXT NOT NULL,
                stock INTEGER NOT NULL DEFAULT 100 CHECK (stock >= 0),
                short_type TEXT NOT NULL,
                capacity_spec TEXT NOT NULL,
                description TEXT NOT NULL,
                image TEXT NOT NULL,
                gallery TEXT NOT NULL,
                is_popular INTEGER NOT NULL DEFAULT 0
            );
            """
        )

        product_columns = _get_table_columns(conn, "products")
        niche_migrated = False
        if "niche_width" not in product_columns:
            conn.execute(
                "ALTER TABLE products ADD COLUMN niche_width REAL NOT NULL DEFAULT 0"
            )
            niche_migrated = True
        if "niche_height" not in product_columns:
            conn.execute(
                "ALTER TABLE products ADD COLUMN niche_height REAL NOT NULL DEFAULT 0"
            )
            niche_migrated = True
        if "niche_depth" not in product_columns:
            conn.execute(
                "ALTER TABLE products ADD COLUMN niche_depth REAL NOT NULL DEFAULT 0"
            )
            niche_migrated = True
        if "stock" not in product_columns:
            conn.execute(
                "ALTER TABLE products ADD COLUMN stock INTEGER NOT NULL DEFAULT 100"
            )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                total_price INTEGER NOT NULL CHECK (total_price >= 0),
                status TEXT NOT NULL DEFAULT 'Оформлен',
                delivery_address TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
                comment TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            );
            """
        )

        order_columns = _get_table_columns(conn, "orders")
        if "comment" not in order_columns:
            conn.execute(
                "ALTER TABLE orders ADD COLUMN comment TEXT NOT NULL DEFAULT ''"
            )
        if "delivery_address" not in order_columns:
            conn.execute(
                "ALTER TABLE orders ADD COLUMN delivery_address TEXT NOT NULL DEFAULT ''"
            )
        if "phone" not in order_columns:
            conn.execute(
                "ALTER TABLE orders ADD COLUMN phone TEXT NOT NULL DEFAULT ''"
            )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                product_name TEXT NOT NULL,
                price INTEGER NOT NULL CHECK (price >= 0),
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE,
                FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE RESTRICT
            );
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS contact_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            """
        )

        row = conn.execute("SELECT COUNT(*) AS cnt FROM products").fetchone()
        if row["cnt"] == 0:
            for item in SEED_PRODUCTS:
                conn.execute(
                    """
                    INSERT INTO products (
                        name, category, brand, price,
                        width, height, depth,
                        niche_width, niche_height, niche_depth, niche_specs,
                        stock, short_type, capacity_spec, description,
                        image, gallery, is_popular
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["name"],
                        item["category"],
                        item["brand"],
                        item["price"],
                        item["width"],
                        item["height"],
                        item["depth"],
                        item["niche_width"],
                        item["niche_height"],
                        item["niche_depth"],
                        item["niche_specs"],
                        item["stock"],
                        item["short_type"],
                        item["capacity_spec"],
                        item["description"],
                        item["image"],
                        json.dumps(item["gallery"], ensure_ascii=False),
                        item["is_popular"],
                    ),
                )
        else:
            # Миграция существующей БД: заполнение числовых полей ниши и пути к .webp
            seed_by_name = {item["name"]: item for item in SEED_PRODUCTS}
            existing_products = conn.execute(
                "SELECT id, name, width, height, depth, niche_width, niche_height, niche_depth, image, gallery FROM products"
            ).fetchall()
            for prod in existing_products:
                seed_item = seed_by_name.get(prod["name"])
                if niche_migrated or prod["niche_width"] <= 0 or prod["niche_height"] <= 0 or prod["niche_depth"] <= 0:
                    nw = seed_item["niche_width"] if seed_item else prod["width"]
                    nh = seed_item["niche_height"] if seed_item else prod["height"]
                    nd = seed_item["niche_depth"] if seed_item else prod["depth"]
                    conn.execute(
                        "UPDATE products SET niche_width = ?, niche_height = ?, niche_depth = ? WHERE id = ?",
                        (nw, nh, nd, prod["id"]),
                    )
                if prod["image"] == "images/var panel bosh 1":
                    updated_gallery = prod["gallery"].replace(
                        '"images/var panel bosh 1"', '"images/var panel bosh 1.webp"'
                    )
                    conn.execute(
                        "UPDATE products SET image = ?, gallery = ? WHERE id = ?",
                        ("images/var panel bosh 1.webp", updated_gallery, prod["id"]),
                    )

        demo_username = (os.getenv("DEMO_USERNAME") or "").strip()
        demo_email = (os.getenv("DEMO_EMAIL") or "").strip().lower()
        demo_password = os.getenv("DEMO_PASSWORD") or ""

        if demo_username and demo_email and demo_password:
            existing_demo = conn.execute(
                "SELECT id FROM users WHERE lower(username) = lower(?) OR lower(email) = lower(?)",
                (demo_username, demo_email),
            ).fetchone()
            if existing_demo is None:
                password_hash = bcrypt.hashpw(
                    demo_password.encode("utf-8"),
                    bcrypt.gensalt(),
                ).decode("utf-8")
                conn.execute(
                    "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                    (demo_username, demo_email, password_hash),
                )

        conn.commit()


def format_product_row(row: sqlite3.Row) -> dict[str, Any]:
    """Преобразует строку из таблицы products в словарь для JSON-ответа."""
    width = row["width"]
    height = row["height"]
    depth = row["depth"]
    try:
        gallery = json.loads(row["gallery"])
    except (ValueError, TypeError):
        gallery = [{"src": row["image"], "alt": row["name"]}]

    return {
        "id": row["id"],
        "name": row["name"],
        "category": row["category"],
        "brand": row["brand"],
        "price": row["price"],
        "width": width,
        "height": height,
        "depth": depth,
        "niche_width": row["niche_width"],
        "niche_height": row["niche_height"],
        "niche_depth": row["niche_depth"],
        "specs": f"{width:g} x {height:g} x {depth:g} см",
        "niche_specs": row["niche_specs"],
        "stock": row["stock"],
        "short_type": row["short_type"],
        "capacity_spec": row["capacity_spec"],
        "description": row["description"],
        "image": row["image"],
        "gallery": gallery,
        "is_popular": bool(row["is_popular"]),
    }
