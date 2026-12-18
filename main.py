"""
Серверная часть интернет-магазина встраиваемой кухонной техники KitchenTech.
Стек: Python, FastAPI, SQLite, bcrypt, PyJWT, python-dotenv.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import logging
import os
import re
from pathlib import Path
from typing import Any
import uuid

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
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
MAX_ITEM_QUANTITY = 99

EMAIL_REGEX = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PHONE_ALLOWED_REGEX = re.compile(r"^[\d\s+\-()]+$")
security = HTTPBearer(auto_error=False)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="KitchenTech API",
    description="API и веб-сервер магазина встраиваемой кухонной техники KitchenTech",
    version="3.1.0",
    lifespan=lifespan,
)


FIELD_LABELS_RU: dict[str, str] = {
    "username": "Логин",
    "email": "Email",
    "password": "Пароль",
    "login": "Логин или Email",
    "current_password": "Текущий пароль",
    "new_password": "Новый пароль",
    "items": "Товары в заказе",
    "product_id": "Товар",
    "quantity": "Количество",
    "delivery_address": "Адрес доставки",
    "phone": "Телефон",
    "comment": "Комментарий",
    "status": "Статус заказа",
    "name": "Имя",
    "message": "Сообщение",
}


def _translate_validation_error(err: dict[str, Any]) -> str:
    loc = [part for part in err.get("loc", ()) if part not in ("body", "query", "path")]
    field_key = str(loc[-1]) if loc else ""
    field_label = FIELD_LABELS_RU.get(field_key, field_key)
    err_type = err.get("type", "")
    ctx = err.get("ctx") or {}
    raw_msg = str(err.get("msg", ""))

    if err_type == "missing":
        msg = "обязательное поле."
    elif err_type == "string_too_short":
        min_len = ctx.get("min_length")
        msg = f"минимум {min_len} символов." if min_len else "слишком короткое значение."
    elif err_type == "string_too_long":
        max_len = ctx.get("max_length")
        msg = f"максимум {max_len} символов." if max_len else "слишком длинное значение."
    elif err_type == "too_short":
        msg = "необходимо указать хотя бы один элемент."
    elif err_type == "greater_than":
        gt = ctx.get("gt")
        msg = f"значение должно быть больше {gt}."
    elif err_type == "less_than_equal":
        le = ctx.get("le")
        msg = f"значение не должно превышать {le}."
    elif err_type == "int_parsing":
        msg = "должно быть целым числом."
    elif err_type == "value_error":
        msg = raw_msg.removeprefix("Value error, ").strip()
    else:
        msg = raw_msg.removeprefix("Value error, ").strip() or "некорректное значение."

    if field_label:
        return f"{field_label}: {msg}"
    return msg


@app.exception_handler(RequestValidationError)
async def russian_validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    messages: list[str] = []
    for err in exc.errors():
        translated = _translate_validation_error(err)
        if translated not in messages:
            messages.append(translated)
    detail = " ".join(messages) if messages else "Проверьте правильность заполнения полей."
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": detail},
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


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=72)
    new_password: str = Field(..., min_length=6, max_length=72)


class OrderItemCreate(BaseModel):
    product_id: int = Field(..., gt=0)
    quantity: int = Field(..., gt=0, le=MAX_ITEM_QUANTITY)


class OrderCreateRequest(BaseModel):
    items: list[OrderItemCreate] = Field(..., min_length=1)
    delivery_address: str = Field(..., min_length=5, max_length=300)
    phone: str = Field(..., min_length=5, max_length=30)
    comment: str = Field(default="", max_length=500)

    @field_validator("delivery_address")
    @classmethod
    def validate_delivery_address(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 5:
            raise ValueError("Укажите адрес доставки (минимум 5 символов).")
        return cleaned

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        cleaned = value.strip()
        digits = re.sub(r"\D", "", cleaned)
        if not PHONE_ALLOWED_REGEX.match(cleaned) or len(digits) < 7 or len(digits) > 15:
            raise ValueError("Укажите корректный номер телефона (от 7 до 15 цифр).")
        return cleaned

    @field_validator("comment")
    @classmethod
    def validate_comment(cls, value: str) -> str:
        return value.strip()


class OrderUpdateRequest(BaseModel):
    status: str = Field(..., min_length=1, max_length=50)

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned != "Отменен":
            raise ValueError('Допустимый статус для обновления заказа: "Отменен".')
        return cleaned


class ContactCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=120)
    message: str = Field(..., min_length=10, max_length=2000)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Имя должно содержать минимум 2 символа.")
        if cleaned.isdigit():
            raise ValueError("Имя не может состоять только из цифр.")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Некорректный формат email.")
        return cleaned

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 10:
            raise ValueError("Текст сообщения должен содержать минимум 10 символов.")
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


def create_access_token(
    user_id: int,
    username: str,
    token_version: int = 1,
) -> str:
    """Формирует подписанный JWT-токен с jti и версией токена пользователя."""
    expire = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    payload = {
        "sub": str(user_id),
        "username": username,
        "ver": token_version,
        "jti": str(uuid.uuid4()),
        "exp": expire,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_auth(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> dict[str, Any]:
    """
    Проверяет JWT, отсутствие отзыва (revoked_tokens) и совпадение token_version.
    Возвращает пользователя и метаданные токена (jti, exp_iso).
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
        token_ver = int(payload.get("ver", 1))
        token_jti = payload.get("jti")
        exp_ts = payload.get("exp")
        if exp_ts is not None:
            exp_iso = datetime.fromtimestamp(float(exp_ts), tz=timezone.utc).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
        else:
            exp_iso = (
                datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
            ).strftime("%Y-%m-%d %H:%M:%S")
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Срок действия сессии истек. Войдите снова.",
        ) from exc
    except (jwt.InvalidTokenError, ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Недействительный токен авторизации.",
        ) from exc

    with get_connection() as conn:
        if token_jti:
            revoked = conn.execute(
                "SELECT jti FROM revoked_tokens WHERE jti = ?",
                (str(token_jti),),
            ).fetchone()
            if revoked is not None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Токен был отозван. Войдите снова.",
                )

        row = conn.execute(
            "SELECT id, username, email, token_version, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Пользователь не найден.",
        )

    if token_ver != row["token_version"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Сессия недействительна. Войдите снова.",
        )

    return {
        "user": {
            "id": row["id"],
            "username": row["username"],
            "email": row["email"],
            "created_at": row["created_at"],
        },
        "jti": str(token_jti) if token_jti else None,
        "exp_iso": exp_iso,
        "token_version": row["token_version"],
    }


def get_current_user(
    auth_info: dict[str, Any] = Depends(get_current_auth),
) -> dict[str, Any]:
    """Зависимость FastAPI, возвращающая данные текущего авторизованного пользователя."""
    return auth_info["user"]


# =============================================================================
# Эндпоинты каталога товаров
# =============================================================================
@app.get("/api/products")
def list_products(
    response: Response,
    popular: bool | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    """Возвращает список товаров из БД (с поддержкой popular, limit, offset)."""
    with get_connection() as conn:
        where_clause = ""
        params: list[Any] = []
        if popular is True:
            where_clause = "WHERE is_popular = ?"
            params.append(1)
        elif popular is False:
            where_clause = "WHERE is_popular = ?"
            params.append(0)

        total_row = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM products {where_clause}",
            params,
        ).fetchone()
        total_count = total_row["cnt"] if total_row else 0

        query_sql = f"SELECT * FROM products {where_clause} ORDER BY id ASC"
        query_params = list(params)
        if limit is not None:
            query_sql += " LIMIT ? OFFSET ?"
            query_params.extend([limit, offset])

        rows = conn.execute(query_sql, query_params).fetchall()

    response.headers["X-Total-Count"] = str(total_count)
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
            "SELECT id, username, email, token_version, created_at FROM users WHERE id = ?",
            (new_user_id,),
        ).fetchone()

    user_dict = {
        "id": user_row["id"],
        "username": user_row["username"],
        "email": user_row["email"],
        "created_at": user_row["created_at"],
    }
    token = create_access_token(
        user_dict["id"],
        user_dict["username"],
        user_row["token_version"],
    )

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
            "SELECT id, username, email, password_hash, token_version, created_at "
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
    token = create_access_token(
        user_dict["id"],
        user_dict["username"],
        row["token_version"],
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user_dict,
    }


@app.post("/api/auth/logout")
def logout_user(
    auth_info: dict[str, Any] = Depends(get_current_auth),
) -> dict[str, str]:
    """Отзывает текущий JWT-токен на сервере (добавляет jti в revoked_tokens)."""
    jti = auth_info.get("jti")
    exp_iso = auth_info.get("exp_iso")

    with get_connection() as conn:
        conn.execute("DELETE FROM revoked_tokens WHERE expires_at < datetime('now')")
        if jti:
            conn.execute(
                "INSERT OR IGNORE INTO revoked_tokens (jti, expires_at) VALUES (?, ?)",
                (jti, exp_iso),
            )
        conn.commit()

    return {"detail": "Вы успешно вышли из системы. Сессия завершена на сервере."}


@app.post("/api/auth/change-password")
def change_password(
    data: ChangePasswordRequest,
    auth_info: dict[str, Any] = Depends(get_current_auth),
) -> dict[str, Any]:
    """Меняет пароль пользователя и аннулирует все ранее выданные JWT-токены."""
    user = auth_info["user"]

    with get_connection() as conn:
        row = conn.execute(
            "SELECT password_hash, token_version FROM users WHERE id = ?",
            (user["id"],),
        ).fetchone()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Пользователь не найден.",
            )

        if not verify_password(data.current_password, row["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Текущий пароль указан неверно.",
            )

        if data.current_password == data.new_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Новый пароль должен отличаться от текущего.",
            )

        new_hash = hash_password(data.new_password)
        new_version = row["token_version"] + 1
        conn.execute(
            "UPDATE users SET password_hash = ?, token_version = ? WHERE id = ?",
            (new_hash, new_version, user["id"]),
        )
        conn.commit()

    new_token = create_access_token(user["id"], user["username"], new_version)
    return {
        "access_token": new_token,
        "token_type": "bearer",
        "user": user,
        "detail": "Пароль успешно изменен. Все старые сессии завершены.",
    }


@app.get("/api/auth/me")
def get_me(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Возвращает данные текущего авторизованного пользователя."""
    return current_user


# =============================================================================
# Эндпоинты заказов (только для авторизованных пользователей)
# =============================================================================
def _format_order(order_row: Any, item_rows: list[Any]) -> dict[str, Any]:
    return {
        "id": order_row["id"],
        "user_id": order_row["user_id"],
        "total_price": order_row["total_price"],
        "status": order_row["status"],
        "delivery_address": order_row["delivery_address"],
        "phone": order_row["phone"],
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


@app.post("/api/orders", status_code=status.HTTP_201_CREATED)
def create_order(
    order_data: OrderCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Создает заказ:
    - схлопывает дубликаты product_id и проверяет лимит 99 шт. после слияния;
    - в одной транзакции проверяет и списывает остаток на складе;
    - пересчитывает итоговую сумму строго по ценам из БД.
    """
    merged_quantities: dict[int, int] = {}
    for item in order_data.items:
        merged_quantities[item.product_id] = (
            merged_quantities.get(item.product_id, 0) + item.quantity
        )

    for product_id, total_qty in merged_quantities.items():
        if total_qty < 1 or total_qty > MAX_ITEM_QUANTITY:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Суммарное количество товара (ID {product_id}) не может "
                    f"превышать {MAX_ITEM_QUANTITY} шт. (запрошено: {total_qty})."
                ),
            )

    conn = get_connection()
    try:
        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE")

        resolved_items: list[dict[str, Any]] = []
        total_price = 0

        for product_id, qty in sorted(merged_quantities.items()):
            product = conn.execute(
                "SELECT id, name, price, stock FROM products WHERE id = ?",
                (product_id,),
            ).fetchone()
            if product is None:
                conn.execute("ROLLBACK")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Товар с ID {product_id} не найден в каталоге.",
                )

            if product["stock"] < qty:
                conn.execute("ROLLBACK")
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Недостаточно товара «{product['name']}» на складе "
                        f"(доступно: {product['stock']} шт., запрошено: {qty} шт.)."
                    ),
                )

            stock_cursor = conn.execute(
                "UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?",
                (qty, product_id, qty),
            )
            if stock_cursor.rowcount == 0:
                conn.execute("ROLLBACK")
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Недостаточно товара «{product['name']}» на складе.",
                )

            subtotal = product["price"] * qty
            total_price += subtotal
            resolved_items.append(
                {
                    "product_id": product["id"],
                    "product_name": product["name"],
                    "price": product["price"],
                    "quantity": qty,
                }
            )

        cursor = conn.execute(
            """
            INSERT INTO orders (user_id, total_price, status, delivery_address, phone, comment)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                current_user["id"],
                total_price,
                "Оформлен",
                order_data.delivery_address,
                order_data.phone,
                order_data.comment,
            ),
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

        conn.execute("COMMIT")

        order_row = conn.execute(
            """
            SELECT id, user_id, total_price, status, delivery_address, phone, comment, created_at
            FROM orders WHERE id = ?
            """,
            (order_id,),
        ).fetchone()
    except HTTPException:
        raise
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Не удалось оформить заказ.",
        ) from exc
    finally:
        conn.close()

    return {
        "id": order_row["id"],
        "user_id": order_row["user_id"],
        "total_price": order_row["total_price"],
        "status": order_row["status"],
        "delivery_address": order_row["delivery_address"],
        "phone": order_row["phone"],
        "comment": order_row["comment"],
        "created_at": order_row["created_at"],
        "items": resolved_items,
    }


@app.get("/api/orders/my")
def get_my_orders(
    response: Response,
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """Возвращает историю заказов текущего пользователя (с поддержкой limit/offset)."""
    with get_connection() as conn:
        total_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM orders WHERE user_id = ?",
            (current_user["id"],),
        ).fetchone()
        total_count = total_row["cnt"] if total_row else 0

        query_sql = """
            SELECT id, user_id, total_price, status, delivery_address, phone, comment, created_at
            FROM orders
            WHERE user_id = ?
            ORDER BY created_at DESC, id DESC
        """
        query_params: list[Any] = [current_user["id"]]
        if limit is not None:
            query_sql += " LIMIT ? OFFSET ?"
            query_params.extend([limit, offset])

        order_rows = conn.execute(query_sql, query_params).fetchall()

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
            orders.append(_format_order(order, item_rows))

    response.headers["X-Total-Count"] = str(total_count)
    return orders


@app.patch("/api/orders/{order_id}")
def update_order_status(
    order_id: int,
    order_data: OrderUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Обновляет статус заказа текущего пользователя на «Отменен».
    Допускается только переход из статуса «Оформлен», при отмене остаток возвращается на склад.
    """
    conn = get_connection()
    try:
        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE")

        existing = conn.execute(
            "SELECT id, status FROM orders WHERE id = ? AND user_id = ?",
            (order_id, current_user["id"]),
        ).fetchone()
        if existing is None:
            conn.execute("ROLLBACK")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Заказ не найден.",
            )

        if existing["status"] != "Оформлен":
            conn.execute("ROLLBACK")
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f'Отменить можно только заказ в статусе «Оформлен» (текущий статус: «{existing["status"]}»).',
            )

        conn.execute(
            "UPDATE orders SET status = ? WHERE id = ? AND user_id = ? AND status = 'Оформлен'",
            (order_data.status, order_id, current_user["id"]),
        )

        item_rows = conn.execute(
            """
            SELECT product_id, product_name, price, quantity
            FROM order_items
            WHERE order_id = ?
            ORDER BY id ASC
            """,
            (order_id,),
        ).fetchall()

        for it in item_rows:
            conn.execute(
                "UPDATE products SET stock = stock + ? WHERE id = ?",
                (it["quantity"], it["product_id"]),
            )

        conn.execute("COMMIT")

        order_row = conn.execute(
            """
            SELECT id, user_id, total_price, status, delivery_address, phone, comment, created_at
            FROM orders WHERE id = ?
            """,
            (order_id,),
        ).fetchone()
    except HTTPException:
        raise
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Не удалось обновить статус заказа.",
        ) from exc
    finally:
        conn.close()

    return _format_order(order_row, item_rows)


@app.delete("/api/orders/{order_id}")
def delete_order(
    order_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, str]:
    """Удаляет заказ из истории. Удалить можно только отмененный заказ."""
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id, status FROM orders WHERE id = ? AND user_id = ?",
            (order_id, current_user["id"]),
        ).fetchone()
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Заказ не найден.",
            )

        if existing["status"] != "Отменен":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Удалить из истории можно только отмененный заказ. Сначала отмените заказ.",
            )

        conn.execute("DELETE FROM order_items WHERE order_id = ?", (order_id,))
        conn.execute(
            "DELETE FROM orders WHERE id = ? AND user_id = ?",
            (order_id, current_user["id"]),
        )
        conn.commit()

    return {"detail": "Заказ удален из истории"}


# =============================================================================
# Эндпоинт заявок с формы обратной связи (контакты)
# =============================================================================
@app.post("/api/contacts", status_code=status.HTTP_201_CREATED)
def create_contact_message(data: ContactCreateRequest) -> dict[str, Any]:
    """Сохраняет заявку обратной связи в базу данных."""
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO contact_messages (name, email, message) VALUES (?, ?, ?)",
            (data.name, data.email, data.message),
        )
        conn.commit()
        msg_id = cursor.lastrowid
        row = conn.execute(
            "SELECT id, name, email, message, created_at FROM contact_messages WHERE id = ?",
            (msg_id,),
        ).fetchone()

    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "message": row["message"],
        "created_at": row["created_at"],
        "detail": f"Заявка №{row['id']} успешно отправлена и сохранена.",
    }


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
