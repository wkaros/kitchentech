# KitchenTech — Магазин кухонной техники

**Вариант задания:** №5 «Магазин кухонной техники» (Группа А: Каталог и подбор — подбор техники по габаритам встраивания).  
**Автор:** Гергель, группа И354Б.

## Развернутое приложение

- **Рабочий URL (HTTPS):** https://kitchentech.onrender.com
- **Личный кабинет:** https://kitchentech.onrender.com/account.html
- **Документация API (Swagger):** https://kitchentech.onrender.com/docs
- **Репозиторий GitHub:** https://github.com/wkaros/kitchentech
- **Хостинг:** Render (Free tier, деплой из `Dockerfile`, автоматический HTTPS)

### Тестовая учетная запись для проверки

- **Логин:** `demo`
- **Email:** `demo@kitchentech.ru`
- **Пароль:** `KitchenDemo2026`

> **Как заведен тестовый пользователь без добавления файла БД (`*.db`) в репозиторий:**  
> Файл базы данных исключен из Git (`.gitignore`) и создается автоматически при запуске приложения. Тестовая учетная запись создается автоматически при старте сервера через переменные окружения хостинга `DEMO_USERNAME`, `DEMO_EMAIL`, `DEMO_PASSWORD` (см. `.env.example`): функция `init_db()` проверяет, существует ли такой пользователь, и если нет — добавляет его с `bcrypt`-хешем пароля. Также доступна самостоятельная регистрация на странице `/account.html`.

---

## Запуск через Docker

1. Соберите Docker-образ из корня репозитория:
   ```bash
   docker build -t kitchentech:latest .
   ```
2. Запустите контейнер с передачей переменных окружения и пробросом порта:
   ```bash
   docker run --rm -p 8000:8000 \
     -e DATABASE_PATH=/app/data/kitchentech.db \
     -e JWT_SECRET_KEY=replace-with-a-long-random-secret-key \
     -e ACCESS_TOKEN_EXPIRE_HOURS=24 \
     -e HOST=0.0.0.0 \
     -e PORT=8000 \
     -e DEMO_USERNAME=demo \
     -e DEMO_EMAIL=demo@kitchentech.ru \
     -e DEMO_PASSWORD=demo-password-123 \
     kitchentech:latest
   ```
   *(Опционально можно передать настройки из локального файла: `docker run --rm -p 8000:8000 --env-file .env kitchentech:latest`, а для сохранения БД между перезапусками контейнера добавить `-v kitchentech_data:/app/data`.)*
3. Откройте приложение в браузере: **http://127.0.0.1:8000**

---

## Переменные окружения

Все настройки вынесены из кода. Локально они подгружаются из файла `.env` (шаблон — в `.env.example`), а на сервере/в Docker — из системных переменных окружения (системные переменные имеют приоритет над `.env`):

| Переменная | Обязательна | По умолчанию | Описание |
| :--- | :---: | :--- | :--- |
| `DATABASE_PATH` | Нет | `./kitchentech.db` | Путь к файлу SQLite (родительская директория создается автоматически) |
| `JWT_SECRET_KEY` | Да (в prod) | dev-ключ *(с предупреждением в лог)* | Секретный ключ для подписи JWT-токенов |
| `ACCESS_TOKEN_EXPIRE_HOURS` | Нет | `24` | Срок действия JWT-токена в часах |
| `HOST` | Нет | `0.0.0.0` | Хост при запуске через `python main.py` |
| `PORT` | Нет | `8000` | Порт веб-сервера (подхватывается `uvicorn` в Docker и `main.py`) |
| `DEMO_USERNAME` | Нет | — | Логин тестового пользователя для автосоздания при старте |
| `DEMO_EMAIL` | Нет | — | Email тестового пользователя для автосоздания при старте |
| `DEMO_PASSWORD` | Нет | — | Пароль тестового пользователя (хешируется через `bcrypt`) |

---

## Локальный запуск без Docker (ПР 3)

1. Создайте и активируйте виртуальное окружение Python в корне проекта:
   - **macOS / Linux:**
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```
   - **Windows (PowerShell):**
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\Activate.ps1
     ```
2. Установите зависимости:
   ```bash
   pip install -r requirements.txt
   ```
3. *(Опционально)* Скопируйте шаблон переменных окружения и задайте свои значения:
   ```bash
   cp .env.example .env
   ```
4. Запустите сервер FastAPI:
   ```bash
   uvicorn main:app --reload
   ```
5. Откройте в браузере адрес: **http://127.0.0.1:8000**  
   При первом запуске база данных `kitchentech.db` создается автоматически и наполняется 15 моделями встраиваемой техники. Интерактивная документация API доступна по адресу **http://127.0.0.1:8000/docs**.

> **Примечание:** для работы курсов валют ЦБ РФ требуется подключение к интернету; при его отсутствии сайт продолжит работать с ценами в рублях (₽).

---

## Структура базы данных (SQLite)

База данных (`kitchentech.db`) состоит из **4 связанных таблиц** с включенной проверкой целостности внешних ключей (`PRAGMA foreign_keys = ON`).

### Схема связей
```
users (1) ────────< (N) orders (1) ────────< (N) order_items (N) >──────── (1) products
```

- Один пользователь (`users`) может иметь много заказов (`orders`).
- Один заказ (`orders`) содержит одну или несколько позиций (`order_items`).
- Каждая позиция заказа (`order_items`) ссылается на конкретный товар из каталога (`products`).

### Описание таблиц

#### 1. `users` — учетные записи пользователей
| Поле | Тип | Ограничения | Описание |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` | Уникальный идентификатор пользователя |
| `username` | `TEXT` | `NOT NULL UNIQUE` | Логин пользователя |
| `email` | `TEXT` | `NOT NULL UNIQUE` | Электронная почта (в нижнем регистре) |
| `password_hash` | `TEXT` | `NOT NULL` | Хеш пароля (библиотека `bcrypt` с уникальной солью) |
| `created_at` | `TEXT` | `NOT NULL DEFAULT (datetime('now'))` | Дата и время регистрации (UTC) |

#### 2. `products` — каталог встраиваемой кухонной техники (15 моделей)
| Поле | Тип | Ограничения | Описание |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` | Идентификатор товара |
| `name` | `TEXT` | `NOT NULL` | Название модели |
| `category` | `TEXT` | `NOT NULL` | Категория (`oven`, `hob`, `hood`, `dishwasher`, `microwave`, `fridge`) |
| `brand` | `TEXT` | `NOT NULL` | Бренд (в нижнем регистре для фильтрации) |
| `price` | `INTEGER` | `NOT NULL CHECK (price >= 0)` | Базовая цена в рублях (₽) |
| `width` | `REAL` | `NOT NULL CHECK (width > 0)` | Ширина прибора (см) |
| `height` | `REAL` | `NOT NULL CHECK (height > 0)` | Высота прибора (см) |
| `depth` | `REAL` | `NOT NULL CHECK (depth > 0)` | Глубина прибора (см) |
| `niche_specs` | `TEXT` | `NOT NULL` | Габариты ниши для встраивания (ШхВхГ) |
| `short_type` | `TEXT` | `NOT NULL` | Тип конструкции / нагрева |
| `capacity_spec` | `TEXT` | `NOT NULL` | Ключевая характеристика (объем, мощность, производительность и т. д.) |
| `description` | `TEXT` | `NOT NULL` | Подробное описание модели |
| `image` | `TEXT` | `NOT NULL` | Путь к главному изображению (`images/...`) |
| `gallery` | `TEXT` | `NOT NULL` | JSON-массив изображений для галереи (`[{"src", "alt"}, ...]`) |
| `is_popular` | `INTEGER` | `NOT NULL DEFAULT 0` | Флаг отображения в блоке «Популярные модели» на главной |

#### 3. `orders` — заказы пользователей
| Поле | Тип | Ограничения | Описание |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` | Номер заказа |
| `user_id` | `INTEGER` | `NOT NULL`, `FOREIGN KEY → users(id) ON DELETE CASCADE` | Владелец заказа |
| `total_price` | `INTEGER` | `NOT NULL CHECK (total_price >= 0)` | Итоговая сумма заказа в рублях (рассчитывается на сервере) |
| `status` | `TEXT` | `NOT NULL DEFAULT 'Оформлен'` | Статус заказа |
| `created_at` | `TEXT` | `NOT NULL DEFAULT (datetime('now'))` | Дата и время оформления |

#### 4. `order_items` — состав заказов
| Поле | Тип | Ограничения | Описание |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` | Идентификатор позиции |
| `order_id` | `INTEGER` | `NOT NULL`, `FOREIGN KEY → orders(id) ON DELETE CASCADE` | Ссылка на заказ |
| `product_id` | `INTEGER` | `NOT NULL`, `FOREIGN KEY → products(id) ON DELETE RESTRICT` | Ссылка на товар в каталоге |
| `product_name` | `TEXT` | `NOT NULL` | Название товара на момент покупки |
| `price` | `INTEGER` | `NOT NULL CHECK (price >= 0)` | Цена за единицу на момент покупки (₽) |
| `quantity` | `INTEGER` | `NOT NULL CHECK (quantity > 0)` | Количество единиц товара |

---

## API-эндпоинты (`main.py`)

| Метод и путь | Доступ | Описание |
| :--- | :--- | :--- |
| `GET /api/products` | Публичный | Список всех товаров (поддерживает `?popular=true`, `?limit=...&offset=...`, заголовок `X-Total-Count`) |
| `GET /api/products/{product_id}` | Публичный | Подробные данные одного товара (или `404 Not Found`) |
| `POST /api/auth/register` | Публичный | Регистрация пользователя с проверкой уникальности логина/email |
| `POST /api/auth/login` | Публичный | Вход по логину или email и выдача JWT-токена |
| `POST /api/auth/logout` | Авторизованный (JWT) | Серверный отзыв текущего JWT-токена |
| `POST /api/auth/change-password` | Авторизованный (JWT) | Смена пароля с аннулированием всех старых JWT пользователя |
| `GET /api/auth/me` | Авторизованный (JWT) | Данные текущего пользователя |
| `POST /api/orders` | Авторизованный (JWT) | Создание заказа (слияние дубликатов, лимит 99, транзакционное списание остатка, адрес, телефон, комментарий) |
| `GET /api/orders/my` | Авторизованный (JWT) | История заказов текущего пользователя (поддерживает `?limit=...&offset=...`, заголовок `X-Total-Count`) |
| `PATCH /api/orders/{order_id}` | Авторизованный (JWT) | Отмена заказа (только из статуса «Оформлен») с возвратом остатка на склад |
| `DELETE /api/orders/{order_id}` | Авторизованный (JWT) | Удаление отмененного заказа из истории |
| `POST /api/contacts` | Публичный | Сохранение заявки с формы обратной связи в БД |

---

## Безопасность

- **Хеширование паролей:** используется готовая библиотека `bcrypt` (`bcrypt.hashpw` + `bcrypt.gensalt`). Открытый пароль никогда не сохраняется в БД.
- **Защита от SQL-инъекций:** все SQL-запросы выполняются строго с параметризованными плейсхолдерами `?` — склейка строк и f-строки в SQL отсутствуют.
- **Серверная авторизация:** защищенные маршруты (`/api/auth/me`, `/api/orders`, `/api/orders/my`) проверяют заголовок `Authorization: Bearer` (JWT-токен) на сервере через зависимость FastAPI `Depends(get_current_user)`.
- **Изоляция файлов:** FastAPI раздает только разрешенные фронтенд-файлы и папку `images/`; файлы `*.db`, `.env`, `.venv/`, `__pycache__/` добавлены в `.gitignore` и недоступны по HTTP.

---

## Что уже сделано (ПР 1, ПР 2, ПР 3 и ПР 4)

- **6 связанных страниц:** `index.html`, `catalog.html`, `product.html`, `cart.html`, `contacts.html`, `account.html`.
- **Верстка и стиль «лофт» (`style.css`):** Flexbox и CSS Grid, адаптивность от 360px без горизонтальной прокрутки, отсутствие инлайн-стилей.
- **Фронтенд (`script.js`):**
  - Динамическая загрузка товаров на `index.html`, `catalog.html` и `product.html` (по параметру `id`) с сервера через `fetch`.
  - Фильтрация каталога по категории, бренду, габаритам ниши (ШхВхГ) и цене с валидацией полей, сортировка.
  - Личный кабинет (`account.html`): формы регистрации и входа с валидацией рядом с полями (без `alert()`), профиль и история заказов из БД.
  - Корзина в `localStorage` с отправкой заказа на `POST /api/orders` и проверкой авторизации.
  - Галерея изображений товара на `product.html` со стрелками, миниатюрами и управлением с клавиатуры.
  - Интеграция с внешним API ЦБ РФ (`https://www.cbr-xml-daily.ru/daily_json.js`) с пересчетом цен в RUB / USD / EUR / CNY.
- **Бэкенд (`database.py`, `main.py`):** SQLite с 4 связанными таблицами и 15 товарами, FastAPI с раздачей статики и полным набором REST API эндпоинтов.
- **Релиз и развертывание (ПР 4):** конфигурация через переменные окружения и `.env` (`python-dotenv`), `.env.example`, зафиксированные версии в `requirements.txt`, контейнеризация (`Dockerfile`, `.dockerignore`), автоматическое создание директории под БД, автоинициализация тестового пользователя через `DEMO_*` и деплой на Render с автоматическим HTTPS.
