"""
Серверная часть интернет-магазина встраиваемой кухонной техники KitchenTech (ПР 3–4).
Стек: Python, FastAPI, SQLite, bcrypt, PyJWT, python-dotenv.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import logging
import os
import re
from pathlib import Path
from typing import Any

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from database import BASE_DIR, format_product_row, get_connection, init_db

load_dotenv(BASE_DIR / ".env")

logger = logging.getLogger("kitchentech")

DEFAULT_JWT_SECRET_KEY = "kitchentech-dev-secret-key-change-in-production"
SECRET_KEY = os.getenv("JWT_SECRET_KEY") or DEFAULT_JWT_SECRET_KEY
if SECRET_KEY == DEFAULT_JWT_SECRET_KEY:
    logger.warning(
        "Используется дефолтный JWT_SECRET_KEY. "
        "Для продакшена задайте уникальный секрет в переменной окружения JWT_SECRET_KEY."
    )

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = int(os.getenv("ACCESS_TOKEN_EXPIRE_HOURS") or "24")
HOST = os.getenv("HOST") or "0.0.0.0"
PORT = int(os.getenv("PORT") or "8000")

EMAIL_REGEX = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
security = HTTPBearer(auto_error=False)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="KitchenTech API",
    description="API и веб-сервер магазина встраиваемой кухонной техники KitchenTech",
    version="3.0.0",
    lifespan=lifespan,
)


# =============================================================================
# Pydantic-схемы запросов
# =============================================================================
class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=50)
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=6, max_length=72)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Логин должен содержать минимум 2 символа.")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Некорректный формат email.")
        return cleaned


class LoginRequest(BaseModel):
    login: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=1, max_length=72)

    @field_validator("login")
    @classmethod
    def validate_login(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Укажите логин или email.")
        return cleaned


class OrderItemCreate(BaseModel):
    product_id: int = Field(..., gt=0)
    quantity: int = Field(..., gt=0, le=99)


class OrderCreateRequest(BaseModel):
    items: list[OrderItemCreate] = Field(..., min_length=1)


class OrderUpdateRequest(BaseModel):
    status: str = Field(..., min_length=1, max_length=50)

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned != "Отменен":
            raise ValueError('Допустимый статус для обновления заказа: "Отменен".')
        return cleaned


# =============================================================================
# Вспомогательные функции безопасности (bcrypt + JWT + Depends)
# =============================================================================
def hash_password(plain_password: str) -> str:
    """Хеширует пароль с помощью bcrypt и уникальной соли."""
    hashed = bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Сверяет введенный пароль с bcrypt-хешем из базы данных."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False


def create_access_token(user_id: int, username: str) -> str:
    """Формирует подписанный JWT-токен для пользователя."""
    expire = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    payload = {
        "sub": str(user_id),
        "username": username,
        "exp": expire,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> dict[str, Any]:
    """
    Зависимость FastAPI для серверной проверки JWT на защищенных маршрутах.
    Если токен отсутствует, истек или невалиден — возвращает 401 Unauthorized.
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Требуется авторизация. Войдите в личный кабинет.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id_raw = payload.get("sub")
        if user_id_raw is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Некорректный токен авторизации.",
            )
        user_id = int(user_id_raw)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Срок действия сессии истек. Войдите снова.",
        ) from exc
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Недействительный токен авторизации.",
        ) from exc

    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, username, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Пользователь не найден.",
        )

    return {
        "id": row["id"],
        "username": row["username"],
        "email": row["email"],
        "created_at": row["created_at"],
    }


# =============================================================================
# Эндпоинты каталога товаров
# =============================================================================
@app.get("/api/products")
def list_products(popular: bool | None = Query(default=None)) -> list[dict[str, Any]]:
    """Возвращает список товаров из БД (все или только популярные)."""
    with get_connection() as conn:
        if popular is True:
            rows = conn.execute(
                "SELECT * FROM products WHERE is_popular = ? ORDER BY id ASC",
                (1,),
            ).fetchall()
        elif popular is False:
            rows = conn.execute(
                "SELECT * FROM products WHERE is_popular = ? ORDER BY id ASC",
                (0,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM products ORDER BY id ASC"
            ).fetchall()

    return [format_product_row(row) for row in rows]


@app.get("/api/products/{product_id}")
def get_product(product_id: int) -> dict[str, Any]:
    """Возвращает подробные данные одного товара по ID или 404."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Товар с ID {product_id} не найден.",
        )

    return format_product_row(row)


# =============================================================================
# Эндпоинты аутентификации и профиля
# =============================================================================
@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register_user(data: RegisterRequest) -> dict[str, Any]:
    """Регистрирует нового пользователя, проверяя уникальность логина и email."""
    password_hash = hash_password(data.password)

    with get_connection() as conn:
        existing_email = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            (data.email,),
        ).fetchone()
        if existing_email is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Пользователь с таким email уже зарегистрирован.",
            )

        existing_username = conn.execute(
            "SELECT id FROM users WHERE lower(username) = lower(?)",
            (data.username,),
        ).fetchone()
        if existing_username is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Пользователь с таким логином уже существует.",
            )

        cursor = conn.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
            (data.username, data.email, password_hash),
        )
        conn.commit()
        new_user_id = cursor.lastrowid

        user_row = conn.execute(
            "SELECT id, username, email, created_at FROM users WHERE id = ?",
            (new_user_id,),
        ).fetchone()

    user_dict = {
        "id": user_row["id"],
        "username": user_row["username"],
        "email": user_row["email"],
        "created_at": user_row["created_at"],
    }
    token = create_access_token(user_dict["id"], user_dict["username"])

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user_dict,
    }


@app.post("/api/auth/login")
def login_user(data: LoginRequest) -> dict[str, Any]:
    """Проверяет учетные данные (логин или email + пароль) и выдает JWT-токен."""
    login_lower = data.login.lower()

    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, username, email, password_hash, created_at "
            "FROM users WHERE lower(email) = ? OR lower(username) = ?",
            (login_lower, login_lower),
        ).fetchone()

    if row is None or not verify_password(data.password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин/email или пароль.",
        )

    user_dict = {
        "id": row["id"],
        "username": row["username"],
        "email": row["email"],
        "created_at": row["created_at"],
    }
    token = create_access_token(user_dict["id"], user_dict["username"])

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user_dict,
    }


@app.get("/api/auth/me")
def get_me(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Возвращает данные текущего авторизованного пользователя."""
    return current_user


# =============================================================================
# Эндпоинты заказов (только для авторизованных пользователей)
# =============================================================================
@app.post("/api/orders", status_code=status.HTTP_201_CREATED)
def create_order(
    order_data: OrderCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Создает заказ из корзины текущего пользователя, пересчитывая сумму на сервере."""
    with get_connection() as conn:
        resolved_items: list[dict[str, Any]] = []
        total_price = 0

        for item in order_data.items:
            product = conn.execute(
                "SELECT id, name, price FROM products WHERE id = ?",
                (item.product_id,),
            ).fetchone()
            if product is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Товар с ID {item.product_id} не найден в каталоге.",
                )

            subtotal = product["price"] * item.quantity
            total_price += subtotal
            resolved_items.append(
                {
                    "product_id": product["id"],
                    "product_name": product["name"],
                    "price": product["price"],
                    "quantity": item.quantity,
                }
            )

        cursor = conn.execute(
            "INSERT INTO orders (user_id, total_price, status) VALUES (?, ?, ?)",
            (current_user["id"], total_price, "Оформлен"),
        )
        order_id = cursor.lastrowid

        for item in resolved_items:
            conn.execute(
                """
                INSERT INTO order_items (order_id, product_id, product_name, price, quantity)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    item["product_id"],
                    item["product_name"],
                    item["price"],
                    item["quantity"],
                ),
            )

        conn.commit()

        order_row = conn.execute(
            "SELECT id, user_id, total_price, status, comment, created_at FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()

    return {
        "id": order_row["id"],
        "user_id": order_row["user_id"],
        "total_price": order_row["total_price"],
        "status": order_row["status"],
        "comment": order_row["comment"],
        "created_at": order_row["created_at"],
        "items": resolved_items,
    }


@app.get("/api/orders/my")
def get_my_orders(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """Возвращает историю заказов текущего авторизованного пользователя."""
    with get_connection() as conn:
        order_rows = conn.execute(
            """
            SELECT id, total_price, status, comment, created_at
            FROM orders
            WHERE user_id = ?
            ORDER BY created_at DESC, id DESC
            """,
            (current_user["id"],),
        ).fetchall()

        orders: list[dict[str, Any]] = []
        for order in order_rows:
            item_rows = conn.execute(
                """
                SELECT product_id, product_name, price, quantity
                FROM order_items
                WHERE order_id = ?
                ORDER BY id ASC
                """,
                (order["id"],),
            ).fetchall()

            orders.append(
                {
                    "id": order["id"],
                    "total_price": order["total_price"],
                    "status": order["status"],
                    "comment": order["comment"],
                    "created_at": order["created_at"],
                    "items": [
                        {
                            "product_id": it["product_id"],
                            "product_name": it["product_name"],
                            "price": it["price"],
                            "quantity": it["quantity"],
                        }
                        for it in item_rows
                    ],
                }
            )

    return orders


@app.patch("/api/orders/{order_id}")
def update_order_status(
    order_id: int,
    order_data: OrderUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Обновляет статус заказа текущего пользователя на «Отменен»."""
    with get_connection() as conn:
        cursor = conn.execute(
            "UPDATE orders SET status = ? WHERE id = ? AND user_id = ?",
            (order_data.status, order_id, current_user["id"]),
        )
        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Заказ не найден.",
            )
        conn.commit()

        order_row = conn.execute(
            "SELECT id, user_id, total_price, status, comment, created_at FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        item_rows = conn.execute(
            """
            SELECT product_id, product_name, price, quantity
            FROM order_items
            WHERE order_id = ?
            ORDER BY id ASC
            """,
            (order_id,),
        ).fetchall()

    return {
        "id": order_row["id"],
        "user_id": order_row["user_id"],
        "total_price": order_row["total_price"],
        "status": order_row["status"],
        "comment": order_row["comment"],
        "created_at": order_row["created_at"],
        "items": [
            {
                "product_id": it["product_id"],
                "product_name": it["product_name"],
                "price": it["price"],
                "quantity": it["quantity"],
            }
            for it in item_rows
        ],
    }


@app.delete("/api/orders/{order_id}")
def delete_order(
    order_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, str]:
    """Удаляет заказ и его позиции, если заказ принадлежит текущему пользователю."""
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id FROM orders WHERE id = ? AND user_id = ?",
            (order_id, current_user["id"]),
        ).fetchone()
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Заказ не найден.",
            )

        conn.execute("DELETE FROM order_items WHERE order_id = ?", (order_id,))
        conn.execute(
            "DELETE FROM orders WHERE id = ? AND user_id = ?",
            (order_id, current_user["id"]),
        )
        conn.commit()

    return {"detail": "Заказ удален"}


# =============================================================================
# Раздача статических файлов фронтенда (без доступа к .py и .db)
# =============================================================================
ALLOWED_STATIC_FILES = {
    "index.html",
    "catalog.html",
    "product.html",
    "cart.html",
    "contacts.html",
    "account.html",
    "style.css",
    "script.js",
}

app.mount("/images", StaticFiles(directory=BASE_DIR / "images"), name="images")


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    return FileResponse(BASE_DIR / "index.html")


@app.get("/{filename}", include_in_schema=False)
def serve_frontend_file(filename: str) -> FileResponse:
    if filename not in ALLOWED_STATIC_FILES:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Страница не найдена.",
        )
    file_path: Path = BASE_DIR / filename
    if not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Файл не найден.",
        )
    return FileResponse(file_path)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=HOST, port=PORT)
