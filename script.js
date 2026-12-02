/**
 * KitchenTech — клиентская логика сайта (ПР 2 + ПР 3)
 * Функционал:
 * 1. Загрузка каталога, популярных моделей и карточки товара с сервера FastAPI (/api/products).
 * 2. Авторизация, регистрация (JWT), личный кабинет и история заказов (account.html).
 * 3. Корзина (localStorage) и оформление заказа на сервере (POST /api/orders).
 * 4. Внешнее API ЦБ РФ (fetch) для отображения и пересчета цен в RUB / USD / EUR / CNY.
 * 5. Фильтрация каталога по категории, бренду, габаритам встраивания и цене с валидацией, сортировка.
 * 6. Галерея изображений товара со стрелками, миниатюрами и управлением с клавиатуры.
 * 7. Валидация форм обратной связи (в контактах и в глобальном подвале) без alert().
 */

document.addEventListener('DOMContentLoaded', () => {
    const CBR_API_URL = 'https://www.cbr-xml-daily.ru/daily_json.js';
    const AUTH_TOKEN_KEY = 'kitchentech_token';
    const AUTH_USER_KEY = 'kitchentech_user';
    const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

    const CURRENCY_SYMBOLS = {
        RUB: '₽',
        USD: '$',
        EUR: '€',
        CNY: '¥'
    };

    let exchangeRates = { RUB: 1 };
    let currentCurrency = localStorage.getItem('selectedCurrency') || 'RUB';

    // =========================================================================
    // 1. УТИЛИТЫ АВТОРИЗАЦИИ И СЕТЕВЫХ ЗАПРОСОВ
    // =========================================================================
    function getAuthToken() {
        return localStorage.getItem(AUTH_TOKEN_KEY) || '';
    }

    function setAuthSession(token, user) {
        localStorage.setItem(AUTH_TOKEN_KEY, token);
        localStorage.setItem(AUTH_USER_KEY, JSON.stringify(user));
        updateNavAuthState();
    }

    function clearAuthSession() {
        localStorage.removeItem(AUTH_TOKEN_KEY);
        localStorage.removeItem(AUTH_USER_KEY);
        updateNavAuthState();
    }

    function getStoredUser() {
        try {
            return JSON.parse(localStorage.getItem(AUTH_USER_KEY));
        } catch (_e) {
            return null;
        }
    }

    let onAccountLogout = null;

    function updateNavAuthState() {
        const navLink = document.getElementById('nav-account-link');
        const navProfileMenu = document.getElementById('nav-profile-menu');
        if (!navLink) return;
        const token = getAuthToken();
        const user = getStoredUser();
        const isAuthenticated = Boolean(token && user && user.username);
        if (isAuthenticated) {
            navLink.textContent = user.username;
        } else {
            navLink.textContent = 'Регистрация';
        }
        if (navProfileMenu) {
            navProfileMenu.classList.toggle('is-authenticated', isAuthenticated);
        }
    }

    function initNavProfileMenu() {
        const navLogoutBtn = document.getElementById('nav-logout-btn');
        if (!navLogoutBtn) return;

        navLogoutBtn.addEventListener('click', () => {
            clearAuthSession();
            if (document.activeElement instanceof HTMLElement) {
                document.activeElement.blur();
            }
            if (typeof onAccountLogout === 'function') {
                onAccountLogout();
            }
        });
    }

    function formatDateTime(isoString) {
        if (!isoString) return '';
        const normalized = isoString.includes('T') ? isoString : isoString.replace(' ', 'T') + 'Z';
        const date = new Date(normalized);
        if (isNaN(date.getTime())) return isoString;
        return date.toLocaleString('ru-RU', {
            day: '2-digit',
            month: '2-digit',
            year: 'numeric',
            hour: '2-digit',
            minute: '2-digit'
        });
    }

    function extractApiError(payload, fallbackMessage) {
        if (!payload) return fallbackMessage;
        if (typeof payload.detail === 'string') return payload.detail;
        if (Array.isArray(payload.detail) && payload.detail.length > 0) {
            return payload.detail.map(err => err.msg || String(err)).join(' ');
        }
        return fallbackMessage;
    }

    // =========================================================================
    // 2. УТИЛИТЫ КОРЗИНЫ И ВАЛЮТ
    // =========================================================================
    function getCart() {
        try {
            return JSON.parse(localStorage.getItem('cart')) || [];
        } catch (_e) {
            return [];
        }
    }

    function saveCart(cart) {
        localStorage.setItem('cart', JSON.stringify(cart));
    }

    function formatPrice(rubAmount) {
        const rate = exchangeRates[currentCurrency] || 1;
        const converted = rubAmount / rate;
        const symbol = CURRENCY_SYMBOLS[currentCurrency] || '₽';

        if (currentCurrency === 'RUB') {
            return `${Math.round(converted).toLocaleString('ru-RU')} ${symbol}`;
        }
        return `${converted.toLocaleString('ru-RU', {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        })} ${symbol}`;
    }

    function updateAllPricesOnPage() {
        document.querySelectorAll('.price').forEach(priceEl => {
            if (!priceEl.dataset.basePrice) {
                const numeric = parseFloat(priceEl.textContent.replace(/[^\d.,]/g, '').replace(',', '.'));
                if (!isNaN(numeric)) {
                    priceEl.dataset.basePrice = String(numeric);
                }
            }
            const basePrice = parseFloat(priceEl.dataset.basePrice);
            if (!isNaN(basePrice)) {
                priceEl.textContent = formatPrice(basePrice);
            }
        });

        document.querySelectorAll('[data-base-price]:not(.price)').forEach(el => {
            const basePrice = parseFloat(el.dataset.basePrice);
            if (!isNaN(basePrice)) {
                const prefix = el.dataset.pricePrefix || '';
                el.textContent = `${prefix}${formatPrice(basePrice)}`;
            }
        });

        if (document.getElementById('cart-tbody')) {
            renderCartTable();
        }
    }

    // =========================================================================
    // 3. ВНЕШНЕЕ API (КУРСЫ ВАЛЮТ ЦБ РФ ЧЕРЕЗ FETCH)
    // =========================================================================
    function initCurrencyBar() {
        const statusEl = document.getElementById('currency-status');
        const buttons = document.querySelectorAll('.currency-btn');
        const retryBtn = document.getElementById('currency-retry-btn');

        if (!statusEl) return;

        function setActiveButton(code) {
            buttons.forEach(btn => {
                btn.classList.toggle('active', btn.dataset.currency === code);
            });
        }

        async function fetchExchangeRates() {
            statusEl.classList.remove('is-error');
            statusEl.innerHTML = '<span class="spinner" aria-hidden="true"></span><span>Загрузка курсов ЦБ РФ...</span>';
            if (retryBtn) retryBtn.classList.add('is-hidden');

            try {
                const response = await fetch(CBR_API_URL);
                if (!response.ok) {
                    throw new Error(`HTTP ${response.status}`);
                }
                const data = await response.json();

                if (!data || !data.Valute || !data.Valute.USD || !data.Valute.EUR || !data.Valute.CNY) {
                    throw new Error('Некорректный формат данных ЦБ РФ');
                }

                exchangeRates = {
                    RUB: 1,
                    USD: data.Valute.USD.Value,
                    EUR: data.Valute.EUR.Value,
                    CNY: data.Valute.CNY.Value
                };

                statusEl.textContent =
                    `ЦБ РФ: 1 USD = ${exchangeRates.USD.toFixed(2)} ₽ | ` +
                    `1 EUR = ${exchangeRates.EUR.toFixed(2)} ₽ | ` +
                    `1 CNY = ${exchangeRates.CNY.toFixed(2)} ₽`;

                buttons.forEach(btn => {
                    btn.disabled = false;
                });

                if (!exchangeRates[currentCurrency]) {
                    currentCurrency = 'RUB';
                }
                setActiveButton(currentCurrency);
                updateAllPricesOnPage();
            } catch (_error) {
                exchangeRates = { RUB: 1 };
                currentCurrency = 'RUB';
                localStorage.setItem('selectedCurrency', 'RUB');
                setActiveButton('RUB');

                buttons.forEach(btn => {
                    if (btn.dataset.currency !== 'RUB') {
                        btn.disabled = true;
                    }
                });

                statusEl.classList.add('is-error');
                statusEl.textContent = 'Ошибка загрузки курсов ЦБ РФ (проверьте сеть). Цены показаны в ₽.';
                if (retryBtn) retryBtn.classList.remove('is-hidden');
                updateAllPricesOnPage();
            }
        }

        buttons.forEach(btn => {
            btn.addEventListener('click', () => {
                const selected = btn.dataset.currency;
                if (!exchangeRates[selected]) return;
                currentCurrency = selected;
                localStorage.setItem('selectedCurrency', currentCurrency);
                setActiveButton(currentCurrency);
                updateAllPricesOnPage();
            });
        });

        if (retryBtn) {
            retryBtn.addEventListener('click', fetchExchangeRates);
        }

        fetchExchangeRates();
    }

    // =========================================================================
    // 4. КНОПКИ ДОБАВЛЕНИЯ В КОРЗИНУ И СЧЕТЧИКИ
    // =========================================================================
    function findCartItem(cart, itemData) {
        return cart.find(i => (itemData.id && i.id === itemData.id) || i.name === itemData.name);
    }

    function findCartItemIndex(cart, itemData) {
        return cart.findIndex(i => (itemData.id && i.id === itemData.id) || i.name === itemData.name);
    }

    function renderQtyControls(button, itemData, currentQty) {
        button.classList.add('is-hidden');

        const controls = document.createElement('div');
        controls.className = 'qty-controls';
        controls.innerHTML = `
            <button type="button" class="btn btn-minus" aria-label="Уменьшить количество">-</button>
            <span class="qty-display">${currentQty}</span>
            <button type="button" class="btn btn-plus" aria-label="Увеличить количество">+</button>
        `;

        button.parentNode.insertBefore(controls, button.nextSibling);

        controls.querySelector('.btn-plus').addEventListener('click', () => {
            const cart = getCart();
            const item = findCartItem(cart, itemData);
            if (item) {
                item.qty += 1;
                if (itemData.id) item.id = itemData.id;
                controls.querySelector('.qty-display').textContent = item.qty;
                saveCart(cart);
            }
        });

        controls.querySelector('.btn-minus').addEventListener('click', () => {
            const cart = getCart();
            const itemIndex = findCartItemIndex(cart, itemData);
            if (itemIndex > -1) {
                cart[itemIndex].qty -= 1;
                if (cart[itemIndex].qty <= 0) {
                    cart.splice(itemIndex, 1);
                    saveCart(cart);
                    controls.remove();
                    button.classList.remove('is-hidden');
                } else {
                    controls.querySelector('.qty-display').textContent = cart[itemIndex].qty;
                    saveCart(cart);
                }
            }
        });
    }

    function initCartButtons(root = document) {
        const cart = getCart();
        root.querySelectorAll('.add-cart-btn').forEach(btn => {
            if (btn.dataset.cartBound === 'true') return;
            btn.dataset.cartBound = 'true';

            const id = parseInt(btn.getAttribute('data-id'), 10);
            const name = btn.getAttribute('data-name');
            const price = parseInt(btn.getAttribute('data-price'), 10);
            const img = btn.getAttribute('data-img');
            const specs = btn.getAttribute('data-specs');
            const itemData = {
                id: isNaN(id) ? null : id,
                name,
                price,
                img,
                specs
            };

            const cartItem = findCartItem(cart, itemData);
            if (cartItem && cartItem.qty > 0) {
                if (itemData.id && !cartItem.id) {
                    cartItem.id = itemData.id;
                    saveCart(cart);
                }
                renderQtyControls(btn, itemData, cartItem.qty);
            }

            btn.addEventListener('click', () => {
                const currentCart = getCart();
                const existing = findCartItem(currentCart, itemData);
                if (!existing) {
                    currentCart.push({
                        id: itemData.id,
                        name,
                        price,
                        img,
                        specs,
                        qty: 1
                    });
                    saveCart(currentCart);
                    renderQtyControls(btn, itemData, 1);
                }
            });
        });
    }

    // =========================================================================
    // 5. ГЕНЕРАЦИЯ КАРТОЧКИ ТОВАРА ИЗ ДАННЫХ API
    // =========================================================================
    function createProductCard(product, { showDimensions = false } = {}) {
        const article = document.createElement('article');
        article.className = 'card';
        article.dataset.id = String(product.id);
        article.dataset.category = product.category;
        article.dataset.brand = product.brand;
        article.dataset.w = String(product.width);
        article.dataset.h = String(product.height);
        article.dataset.d = String(product.depth);
        article.dataset.price = String(product.price);

        const img = document.createElement('img');
        img.src = product.image;
        img.alt = product.name;
        article.appendChild(img);

        const title = document.createElement('h3');
        title.textContent = product.name;
        article.appendChild(title);

        if (showDimensions) {
            const dims = document.createElement('p');
            dims.textContent = `ШхВхГ: ${product.width}x${product.height}x${product.depth} см`;
            article.appendChild(dims);
        }

        const priceEl = document.createElement('p');
        priceEl.className = 'price';
        priceEl.dataset.basePrice = String(product.price);
        priceEl.textContent = formatPrice(product.price);
        article.appendChild(priceEl);

        const detailLink = document.createElement('a');
        detailLink.href = `product.html?id=${product.id}`;
        detailLink.className = 'btn';
        detailLink.textContent = 'Подробнее';
        article.appendChild(detailLink);

        const addBtn = document.createElement('button');
        addBtn.type = 'button';
        addBtn.className = 'btn btn-buy mt-1 add-cart-btn';
        addBtn.textContent = 'Добавить в корзину';
        addBtn.setAttribute('data-id', String(product.id));
        addBtn.setAttribute('data-name', product.name);
        addBtn.setAttribute('data-price', String(product.price));
        addBtn.setAttribute('data-img', product.image);
        addBtn.setAttribute('data-specs', product.specs);
        article.appendChild(addBtn);

        return article;
    }

    // =========================================================================
    // 6. ГЛАВНАЯ СТРАНИЦА: ПОПУЛЯРНЫЕ МОДЕЛИ (index.html)
    // =========================================================================
    async function initPopularProducts() {
        const popularGrid = document.getElementById('popular-grid');
        if (!popularGrid) return;

        try {
            const response = await fetch('/api/products?popular=true');
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }
            const products = await response.json();

            popularGrid.innerHTML = '';
            if (!Array.isArray(products) || products.length === 0) {
                const empty = document.createElement('p');
                empty.className = 'empty-catalog-msg';
                empty.textContent = 'Популярные модели пока не добавлены.';
                popularGrid.appendChild(empty);
                return;
            }

            products.forEach(product => {
                popularGrid.appendChild(createProductCard(product, { showDimensions: false }));
            });

            initCartButtons(popularGrid);
            updateAllPricesOnPage();
        } catch (_error) {
            popularGrid.innerHTML = '';
            const errMsg = document.createElement('p');
            errMsg.className = 'empty-catalog-msg';
            errMsg.textContent = 'Не удалось загрузить популярные модели с сервера. Проверьте, запущен ли FastAPI.';
            popularGrid.appendChild(errMsg);
        }
    }

    // =========================================================================
    // 7. КАТАЛОГ: ЗАГРУЗКА ИЗ API, ФИЛЬТРЫ И СОРТИРОВКА (catalog.html)
    // =========================================================================
    function showFieldError(inputEl, errorId, message) {
        if (inputEl) inputEl.classList.toggle('input-error', Boolean(message));
        const errorEl = document.getElementById(errorId);
        if (errorEl) errorEl.textContent = message;
    }

    async function initCatalogPage() {
        const filterForm = document.getElementById('filter-form');
        const catalogGrid = document.getElementById('catalog-grid');
        const countEl = document.getElementById('catalog-count');
        const emptyMsg = document.getElementById('empty-catalog-msg');
        const loadingMsg = document.getElementById('catalog-loading-msg');

        if (!filterForm || !catalogGrid) return;

        let products = [];
        try {
            const response = await fetch('/api/products');
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }
            products = await response.json();
        } catch (_error) {
            if (loadingMsg) {
                loadingMsg.textContent = 'Ошибка загрузки каталога с сервера. Проверьте соединение и обновите страницу.';
            }
            if (countEl) {
                countEl.textContent = 'Ошибка загрузки каталога';
            }
            return;
        }

        if (loadingMsg) loadingMsg.remove();

        const cards = products.map(product => {
            const card = createProductCard(product, { showDimensions: true });
            card.dataset.searchText = [
                product.name,
                product.brand,
                product.short_type,
                product.description
            ]
                .filter(Boolean)
                .join(' ')
                .toLowerCase();
            if (emptyMsg) {
                catalogGrid.insertBefore(card, emptyMsg);
            } else {
                catalogGrid.appendChild(card);
            }
            return card;
        });

        initCartButtons(catalogGrid);
        updateAllPricesOnPage();

        const applyBtn = document.getElementById('apply-filters-btn');
        const resetBtn = document.getElementById('reset-filters-btn');
        const sortSelect = document.getElementById('sort-select');
        const searchInput = document.getElementById('filter-search');
        const wInput = document.getElementById('filter-w');
        const hInput = document.getElementById('filter-h');
        const dInput = document.getElementById('filter-d');
        const minPriceInput = document.getElementById('filter-price-min');
        const maxPriceInput = document.getElementById('filter-price-max');

        function validateFilterInputs() {
            let isValid = true;

            const dimensionChecks = [
                { input: wInput, errorId: 'error-filter-w', label: 'Ширина' },
                { input: hInput, errorId: 'error-filter-h', label: 'Высота' },
                { input: dInput, errorId: 'error-filter-d', label: 'Глубина' }
            ];

            dimensionChecks.forEach(({ input, errorId, label }) => {
                const raw = input.value.trim();
                if (raw === '') {
                    showFieldError(input, errorId, '');
                    return;
                }
                const val = parseFloat(raw);
                if (isNaN(val) || val <= 0) {
                    showFieldError(input, errorId, `${label} должна быть больше 0 см.`);
                    isValid = false;
                } else if (val > 500) {
                    showFieldError(input, errorId, `${label} не может превышать 500 см.`);
                    isValid = false;
                } else {
                    showFieldError(input, errorId, '');
                }
            });

            const minRaw = minPriceInput.value.trim();
            const maxRaw = maxPriceInput.value.trim();
            const minVal = minRaw === '' ? NaN : parseFloat(minRaw);
            const maxVal = maxRaw === '' ? NaN : parseFloat(maxRaw);

            let minErr = '';
            let maxErr = '';

            if (minRaw !== '' && (isNaN(minVal) || minVal < 0)) {
                minErr = 'Минимальная цена не может быть отрицательной.';
                isValid = false;
            }
            if (maxRaw !== '' && (isNaN(maxVal) || maxVal < 0)) {
                maxErr = 'Максимальная цена не может быть отрицательной.';
                isValid = false;
            }
            if (!minErr && !maxErr && !isNaN(minVal) && !isNaN(maxVal) && minVal > maxVal) {
                minErr = 'Цена «От» не может быть больше цены «До».';
                isValid = false;
            }

            showFieldError(minPriceInput, 'error-filter-price-min', minErr);
            showFieldError(maxPriceInput, 'error-filter-price-max', maxErr);

            return isValid;
        }

        function applyFilters() {
            if (!validateFilterInputs()) return;

            const searchQuery = searchInput ? searchInput.value.trim().toLowerCase() : '';
            const selectedCategory = document.getElementById('category-select').value;
            const selectedBrands = Array.from(document.querySelectorAll('input[name="brand"]:checked')).map(cb => cb.value);

            const filterW = parseFloat(wInput.value);
            const filterH = parseFloat(hInput.value);
            const filterD = parseFloat(dInput.value);
            const minPrice = parseFloat(minPriceInput.value);
            const maxPrice = parseFloat(maxPriceInput.value);

            let visibleCount = 0;

            cards.forEach(card => {
                let match = true;

                const cardCategory = card.getAttribute('data-category');
                const cardBrand = card.getAttribute('data-brand');
                const cardW = parseFloat(card.getAttribute('data-w'));
                const cardH = parseFloat(card.getAttribute('data-h'));
                const cardD = parseFloat(card.getAttribute('data-d'));
                const cardPrice = parseFloat(card.getAttribute('data-price'));

                if (searchQuery && !(card.dataset.searchText || '').includes(searchQuery)) match = false;
                if (selectedCategory !== 'all' && cardCategory !== selectedCategory) match = false;
                if (selectedBrands.length > 0 && !selectedBrands.includes(cardBrand)) match = false;

                if (!isNaN(filterW) && cardW > filterW) match = false;
                if (!isNaN(filterH) && cardH > filterH) match = false;
                if (!isNaN(filterD) && cardD > filterD) match = false;

                if (!isNaN(minPrice) && cardPrice < minPrice) match = false;
                if (!isNaN(maxPrice) && cardPrice > maxPrice) match = false;

                card.classList.toggle('is-hidden', !match);
                if (match) visibleCount += 1;
            });

            if (countEl) {
                countEl.textContent = `Найдено моделей: ${visibleCount}`;
            }
            if (emptyMsg) {
                emptyMsg.classList.toggle('is-hidden', visibleCount > 0);
            }
        }

        function sortCatalogCards() {
            if (!sortSelect) return;
            const mode = sortSelect.value;
            let sorted;

            if (mode === 'price-asc') {
                sorted = [...cards].sort((a, b) => parseFloat(a.dataset.price) - parseFloat(b.dataset.price));
            } else if (mode === 'price-desc') {
                sorted = [...cards].sort((a, b) => parseFloat(b.dataset.price) - parseFloat(a.dataset.price));
            } else if (mode === 'name-asc') {
                sorted = [...cards].sort((a, b) => {
                    const nameA = a.querySelector('h3')?.textContent.trim() || '';
                    const nameB = b.querySelector('h3')?.textContent.trim() || '';
                    return nameA.localeCompare(nameB, 'ru');
                });
            } else {
                sorted = cards;
            }

            sorted.forEach(card => {
                if (emptyMsg) {
                    catalogGrid.insertBefore(card, emptyMsg);
                } else {
                    catalogGrid.appendChild(card);
                }
            });
        }

        if (sortSelect) {
            sortSelect.addEventListener('change', () => {
                sortCatalogCards();
                applyFilters();
            });
        }

        if (searchInput) {
            searchInput.addEventListener('input', applyFilters);
        }

        if (applyBtn) {
            applyBtn.addEventListener('click', applyFilters);
        }

        filterForm.addEventListener('submit', e => {
            e.preventDefault();
            applyFilters();
        });

        if (resetBtn) {
            resetBtn.addEventListener('click', () => {
                filterForm.reset();
                if (sortSelect) {
                    sortSelect.value = 'default';
                    sortCatalogCards();
                }
                [wInput, hInput, dInput, minPriceInput, maxPriceInput].forEach(inp => {
                    inp.classList.remove('input-error');
                });
                ['error-filter-w', 'error-filter-h', 'error-filter-d', 'error-filter-price-min', 'error-filter-price-max'].forEach(id => {
                    const el = document.getElementById(id);
                    if (el) el.textContent = '';
                });
                applyFilters();
            });
        }

        const urlParams = new URLSearchParams(window.location.search);
        const categoryFromUrl = urlParams.get('category');
        if (categoryFromUrl) {
            const selectEl = document.getElementById('category-select');
            if (selectEl && Array.from(selectEl.options).some(opt => opt.value === categoryFromUrl)) {
                selectEl.value = categoryFromUrl;
            }
        }

        applyFilters();
    }

    // =========================================================================
    // 8. СТРАНИЦА ТОВАРА И ГАЛЕРЕЯ (product.html)
    // =========================================================================
    function initProductGallery() {
        const gallery = document.getElementById('product-gallery');
        if (!gallery) return;

        const mainImg = document.getElementById('gallery-img');
        const prevBtn = document.getElementById('gallery-prev');
        const nextBtn = document.getElementById('gallery-next');
        const counterEl = document.getElementById('gallery-counter');
        const thumbs = Array.from(gallery.querySelectorAll('.gallery-thumb'));

        if (!mainImg || thumbs.length === 0) return;

        let currentIndex = 0;

        function showSlide(index) {
            currentIndex = (index + thumbs.length) % thumbs.length;
            const activeThumb = thumbs[currentIndex];

            mainImg.src = activeThumb.dataset.src;
            mainImg.alt = activeThumb.dataset.alt;

            if (counterEl) {
                counterEl.textContent = `${currentIndex + 1} / ${thumbs.length}`;
            }

            thumbs.forEach((thumb, idx) => {
                thumb.classList.toggle('active', idx === currentIndex);
            });
        }

        if (prevBtn) {
            prevBtn.addEventListener('click', () => showSlide(currentIndex - 1));
        }
        if (nextBtn) {
            nextBtn.addEventListener('click', () => showSlide(currentIndex + 1));
        }

        thumbs.forEach((thumb, idx) => {
            thumb.addEventListener('click', () => showSlide(idx));
        });

        gallery.addEventListener('keydown', e => {
            if (e.key === 'ArrowLeft') showSlide(currentIndex - 1);
            if (e.key === 'ArrowRight') showSlide(currentIndex + 1);
        });

        showSlide(0);
    }

    async function initProductPage() {
        const productArticle = document.getElementById('product-article');
        const titleEl = document.getElementById('product-title');
        const loadingEl = document.getElementById('product-loading');
        const errorBox = document.getElementById('product-error');
        const errorText = document.getElementById('product-error-text');

        if (!productArticle || !titleEl) return;

        const params = new URLSearchParams(window.location.search);
        const rawId = params.get('id');
        const productId = rawId ? rawId.trim() : '1';

        try {
            const response = await fetch(`/api/products/${encodeURIComponent(productId)}`);
            if (!response.ok) {
                let msg = 'Товар не найден.';
                try {
                    const errPayload = await response.json();
                    msg = extractApiError(errPayload, msg);
                } catch (_e) {
                    // оставляем сообщение по умолчанию
                }
                if (loadingEl) loadingEl.classList.add('is-hidden');
                titleEl.textContent = 'Товар не найден';
                if (errorText) errorText.textContent = msg;
                if (errorBox) errorBox.classList.remove('is-hidden');
                return;
            }

            const product = await response.json();

            document.title = `${product.name} - KitchenTech`;
            titleEl.textContent = product.name;

            const specsList = document.getElementById('product-specs');
            if (specsList) {
                specsList.innerHTML = '';
                const specRows = [
                    ['Тип', product.short_type],
                    ['Характеристика', product.capacity_spec],
                    ['Габариты прибора (ШхВхГ)', product.specs],
                    ['Габариты ниши для встраивания (ШхВхГ)', product.niche_specs]
                ];
                specRows.forEach(([label, value]) => {
                    const li = document.createElement('li');
                    const strong = document.createElement('strong');
                    strong.textContent = `${label}: `;
                    li.appendChild(strong);
                    li.appendChild(document.createTextNode(value));
                    specsList.appendChild(li);
                });
            }

            const descEl = document.getElementById('product-description');
            if (descEl) descEl.textContent = product.description;

            const priceEl = document.getElementById('product-price');
            if (priceEl) {
                priceEl.dataset.basePrice = String(product.price);
                priceEl.textContent = formatPrice(product.price);
            }

            const cartSlot = document.getElementById('product-cart-slot');
            if (cartSlot) {
                cartSlot.innerHTML = '';
                const addBtn = document.createElement('button');
                addBtn.type = 'button';
                addBtn.className = 'btn btn-buy add-cart-btn';
                addBtn.textContent = 'Добавить в корзину';
                addBtn.setAttribute('data-id', String(product.id));
                addBtn.setAttribute('data-name', product.name);
                addBtn.setAttribute('data-price', String(product.price));
                addBtn.setAttribute('data-img', product.image);
                addBtn.setAttribute('data-specs', product.specs);
                cartSlot.appendChild(addBtn);
                initCartButtons(cartSlot);
            }

            const thumbsContainer = document.getElementById('gallery-thumbs');
            if (thumbsContainer) {
                thumbsContainer.innerHTML = '';
                const galleryItems = Array.isArray(product.gallery) && product.gallery.length > 0
                    ? product.gallery
                    : [{ src: product.image, alt: product.name }];

                galleryItems.forEach((item, idx) => {
                    const btn = document.createElement('button');
                    btn.type = 'button';
                    btn.className = idx === 0 ? 'gallery-thumb active' : 'gallery-thumb';
                    btn.dataset.src = item.src;
                    btn.dataset.alt = item.alt || product.name;
                    btn.setAttribute('aria-label', `Показать фото ${idx + 1}`);

                    const thumbImg = document.createElement('img');
                    thumbImg.src = item.src;
                    thumbImg.alt = item.alt || `Миниатюра ${product.name}`;
                    btn.appendChild(thumbImg);
                    thumbsContainer.appendChild(btn);
                });
            }

            if (loadingEl) loadingEl.classList.add('is-hidden');
            productArticle.classList.remove('is-hidden');

            initProductGallery();
            updateAllPricesOnPage();
        } catch (_error) {
            if (loadingEl) loadingEl.classList.add('is-hidden');
            titleEl.textContent = 'Ошибка загрузки';
            if (errorText) errorText.textContent = 'Не удалось связаться с сервером. Проверьте подключение.';
            if (errorBox) errorBox.classList.remove('is-hidden');
        }
    }

    // =========================================================================
    // 9. СТРАНИЦА КОРЗИНЫ И ОФОРМЛЕНИЕ ЗАКАЗА (cart.html)
    // =========================================================================
    function renderCartTable() {
        const cartTbody = document.getElementById('cart-tbody');
        const cartTotal = document.getElementById('cart-total');
        const clearCartBtn = document.getElementById('clear-cart-btn');

        if (!cartTbody || !cartTotal) return;

        const cart = getCart();

        if (cart.length === 0) {
            cartTbody.innerHTML = '<tr><td colspan="4" class="cart-empty-cell">Корзина пуста</td></tr>';
            cartTotal.textContent = `Итоговая сумма: ${formatPrice(0)}`;
            if (clearCartBtn) clearCartBtn.classList.add('is-hidden');
            return;
        }

        if (clearCartBtn) clearCartBtn.classList.remove('is-hidden');
        cartTbody.innerHTML = '';
        let totalSum = 0;

        cart.forEach(item => {
            const rowTotal = item.price * item.qty;
            totalSum += rowTotal;

            const tr = document.createElement('tr');

            const nameTd = document.createElement('td');
            const nameWrap = document.createElement('div');
            nameWrap.className = 'cart-item-name';
            const img = document.createElement('img');
            img.src = item.img;
            img.alt = item.name;
            const span = document.createElement('span');
            span.textContent = item.name;
            nameWrap.appendChild(img);
            nameWrap.appendChild(span);
            nameTd.appendChild(nameWrap);

            const specsTd = document.createElement('td');
            specsTd.textContent = item.specs || '';

            const qtyTd = document.createElement('td');
            qtyTd.textContent = `${item.qty} шт.`;

            const priceTd = document.createElement('td');
            priceTd.textContent = formatPrice(rowTotal);

            tr.appendChild(nameTd);
            tr.appendChild(specsTd);
            tr.appendChild(qtyTd);
            tr.appendChild(priceTd);
            cartTbody.appendChild(tr);
        });

        cartTotal.textContent = `Итоговая сумма: ${formatPrice(totalSum)}`;
    }

    function initCartPage() {
        const cartTbody = document.getElementById('cart-tbody');
        const clearCartBtn = document.getElementById('clear-cart-btn');
        const checkoutBtn = document.getElementById('checkout-btn');
        const cartStatus = document.getElementById('cart-status');

        if (!cartTbody) return;

        function setCartStatus(type, htmlOrText, isHtml = false) {
            if (!cartStatus) return;
            cartStatus.className = `form-status mt-1 is-${type}`;
            if (isHtml) {
                cartStatus.innerHTML = htmlOrText;
            } else {
                cartStatus.textContent = htmlOrText;
            }
        }

        if (clearCartBtn) {
            clearCartBtn.addEventListener('click', () => {
                localStorage.removeItem('cart');
                if (cartStatus) {
                    cartStatus.className = 'form-status is-hidden mt-1';
                    cartStatus.textContent = '';
                }
                renderCartTable();
            });
        }

        if (checkoutBtn && cartStatus) {
            checkoutBtn.addEventListener('click', async () => {
                const cart = getCart();
                if (cart.length === 0) {
                    setCartStatus('error', 'Невозможно оформить заказ: корзина пуста.');
                    return;
                }

                const token = getAuthToken();
                if (!token) {
                    setCartStatus(
                        'error',
                        'Для оформления заказа необходимо войти в аккаунт. <a href="account.html" class="status-link">Перейти ко входу</a>',
                        true
                    );
                    return;
                }

                const invalidItem = cart.find(i => !i.id);
                if (invalidItem) {
                    setCartStatus(
                        'error',
                        'В корзине найдены устаревшие позиции. Очистите корзину и добавьте товары из каталога заново.'
                    );
                    return;
                }

                checkoutBtn.disabled = true;
                try {
                    const response = await fetch('/api/orders', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            Authorization: `Bearer ${token}`
                        },
                        body: JSON.stringify({
                            items: cart.map(item => ({
                                product_id: item.id,
                                quantity: item.qty
                            }))
                        })
                    });

                    const payload = await response.json().catch(() => null);

                    if (response.status === 401) {
                        clearAuthSession();
                        setCartStatus(
                            'error',
                            'Сессия истекла. <a href="account.html" class="status-link">Войдите в аккаунт снова</a>, чтобы оформить заказ.',
                            true
                        );
                        return;
                    }

                    if (!response.ok) {
                        setCartStatus('error', extractApiError(payload, 'Не удалось оформить заказ.'));
                        return;
                    }

                    localStorage.removeItem('cart');
                    renderCartTable();
                    setCartStatus(
                        'success',
                        `Заказ №${payload.id} успешно оформлен! <a href="account.html" class="status-link">Посмотреть в личном кабинете</a>`,
                        true
                    );
                } catch (_error) {
                    setCartStatus('error', 'Ошибка сети при отправке заказа. Проверьте, запущен ли сервер.');
                } finally {
                    checkoutBtn.disabled = false;
                }
            });
        }

        renderCartTable();
    }

    // =========================================================================
    // 10. ЛИЧНЫЙ КАБИНЕТ, РЕГИСТРАЦИЯ, ВХОД И ЗАКАЗЫ (account.html)
    // =========================================================================
    function initAccountPage() {
        const authSection = document.getElementById('auth-section');
        const profileSection = document.getElementById('profile-section');
        const loadingEl = document.getElementById('account-loading');
        const accountPageTitle = document.getElementById('account-page-title');
        const loginForm = document.getElementById('login-form');
        const registerForm = document.getElementById('register-form');
        const showRegisterBtn = document.getElementById('show-register-btn');
        const showLoginBtn = document.getElementById('show-login-btn');
        const ordersListEl = document.getElementById('orders-list');

        if (!authSection || !profileSection) return;

        function showLoginForm() {
            if (registerForm) registerForm.classList.add('is-hidden');
            if (loginForm) loginForm.classList.remove('is-hidden');
        }

        function showRegisterForm() {
            if (loginForm) loginForm.classList.add('is-hidden');
            if (registerForm) registerForm.classList.remove('is-hidden');
        }

        if (showRegisterBtn) {
            showRegisterBtn.addEventListener('click', showRegisterForm);
        }

        if (showLoginBtn) {
            showLoginBtn.addEventListener('click', showLoginForm);
        }

        function showGuestView() {
            if (loadingEl) loadingEl.classList.add('is-hidden');
            profileSection.classList.add('is-hidden');
            authSection.classList.remove('is-hidden');
            if (accountPageTitle) accountPageTitle.textContent = 'Вход и регистрация';
            document.title = 'Вход и регистрация - KitchenTech';
            showLoginForm();
        }

        function renderEmptyOrders() {
            if (!ordersListEl) return;
            ordersListEl.innerHTML = '';
            const empty = document.createElement('p');
            empty.className = 'empty-catalog-msg';
            empty.innerHTML = 'У вас пока нет оформленных заказов. <a href="catalog.html" class="status-link">Перейти в каталог</a>';
            ordersListEl.appendChild(empty);
        }

        async function loadMyOrders() {
            if (!ordersListEl) return;
            ordersListEl.innerHTML = '<p class="empty-catalog-msg">Загрузка истории заказов...</p>';

            try {
                const response = await fetch('/api/orders/my', {
                    headers: {
                        Authorization: `Bearer ${getAuthToken()}`
                    }
                });

                if (response.status === 401) {
                    clearAuthSession();
                    showGuestView();
                    return;
                }

                if (!response.ok) {
                    throw new Error(`HTTP ${response.status}`);
                }

                const orders = await response.json();
                ordersListEl.innerHTML = '';

                if (!Array.isArray(orders) || orders.length === 0) {
                    renderEmptyOrders();
                    return;
                }

                orders.forEach(order => {
                    const card = document.createElement('article');
                    card.className = 'order-card';

                    const header = document.createElement('div');
                    header.className = 'order-header';

                    const leftInfo = document.createElement('div');
                    const title = document.createElement('div');
                    title.className = 'order-title';
                    title.textContent = `Заказ №${order.id}`;
                    const dateEl = document.createElement('div');
                    dateEl.className = 'order-date';
                    dateEl.textContent = formatDateTime(order.created_at);
                    leftInfo.appendChild(title);
                    leftInfo.appendChild(dateEl);

                    let isCancelled = order.status === 'Отменен';

                    const badge = document.createElement('span');
                    badge.className = 'order-badge';
                    if (isCancelled) {
                        badge.classList.add('is-cancelled');
                    }
                    badge.textContent = order.status;

                    header.appendChild(leftInfo);
                    header.appendChild(badge);
                    card.appendChild(header);

                    const ul = document.createElement('ul');
                    ul.className = 'order-items-list';
                    (order.items || []).forEach(item => {
                        const li = document.createElement('li');
                        const itemName = document.createElement('span');
                        itemName.textContent = `${item.product_name} × ${item.quantity} шт.`;

                        const itemPrice = document.createElement('span');
                        const lineTotal = item.price * item.quantity;
                        itemPrice.dataset.basePrice = String(lineTotal);
                        itemPrice.textContent = formatPrice(lineTotal);

                        li.appendChild(itemName);
                        li.appendChild(itemPrice);
                        ul.appendChild(li);
                    });
                    card.appendChild(ul);

                    const total = document.createElement('p');
                    total.className = 'order-total';
                    total.dataset.basePrice = String(order.total_price);
                    total.dataset.pricePrefix = 'Итого: ';
                    total.textContent = `Итого: ${formatPrice(order.total_price)}`;
                    card.appendChild(total);

                    const actionStatus = document.createElement('p');
                    actionStatus.className = 'order-action-status is-hidden';
                    actionStatus.setAttribute('aria-live', 'polite');

                    const footer = document.createElement('div');
                    footer.className = 'order-footer';

                    const cancelBtn = document.createElement('button');
                    cancelBtn.type = 'button';
                    cancelBtn.className = 'btn btn-buy account-action-btn order-cancel-btn';
                    cancelBtn.textContent = 'Отменить заказ';
                    cancelBtn.disabled = isCancelled;

                    const deleteBtn = document.createElement('button');
                    deleteBtn.type = 'button';
                    deleteBtn.className = 'btn btn-danger account-action-btn order-delete-btn';
                    deleteBtn.textContent = 'Удалить заказ';

                    footer.appendChild(cancelBtn);
                    footer.appendChild(deleteBtn);

                    cancelBtn.addEventListener('click', async () => {
                        if (isCancelled) return;
                        cancelBtn.disabled = true;
                        actionStatus.classList.remove('is-hidden', 'is-success', 'is-error');
                        actionStatus.textContent = 'Отмена заказа...';

                        try {
                            const patchResp = await fetch(`/api/orders/${order.id}`, {
                                method: 'PATCH',
                                headers: {
                                    'Content-Type': 'application/json',
                                    Authorization: `Bearer ${getAuthToken()}`
                                },
                                body: JSON.stringify({ status: 'Отменен' })
                            });

                            if (patchResp.status === 401) {
                                clearAuthSession();
                                showGuestView();
                                return;
                            }

                            const payload = await patchResp.json().catch(() => ({}));
                            if (!patchResp.ok) {
                                actionStatus.classList.add('is-error');
                                actionStatus.textContent = extractApiError(payload, 'Не удалось отменить заказ.');
                                cancelBtn.disabled = false;
                                return;
                            }

                            isCancelled = true;
                            badge.textContent = payload.status || 'Отменен';
                            badge.classList.add('is-cancelled');
                            cancelBtn.disabled = true;
                            actionStatus.classList.add('is-success');
                            actionStatus.textContent = 'Заказ отменен.';
                        } catch (_err) {
                            actionStatus.classList.add('is-error');
                            actionStatus.textContent = 'Ошибка соединения с сервером.';
                            cancelBtn.disabled = false;
                        }
                    });

                    deleteBtn.addEventListener('click', async () => {
                        deleteBtn.disabled = true;
                        cancelBtn.disabled = true;
                        actionStatus.classList.remove('is-hidden', 'is-success', 'is-error');
                        actionStatus.textContent = 'Удаление заказа...';

                        try {
                            const delResp = await fetch(`/api/orders/${order.id}`, {
                                method: 'DELETE',
                                headers: {
                                    Authorization: `Bearer ${getAuthToken()}`
                                }
                            });

                            if (delResp.status === 401) {
                                clearAuthSession();
                                showGuestView();
                                return;
                            }

                            if (!delResp.ok) {
                                const payload = await delResp.json().catch(() => ({}));
                                actionStatus.classList.add('is-error');
                                actionStatus.textContent = extractApiError(payload, 'Не удалось удалить заказ.');
                                deleteBtn.disabled = false;
                                cancelBtn.disabled = isCancelled;
                                return;
                            }

                            card.remove();
                            if (ordersListEl.querySelectorAll('.order-card').length === 0) {
                                renderEmptyOrders();
                            }
                        } catch (_err) {
                            actionStatus.classList.add('is-error');
                            actionStatus.textContent = 'Ошибка соединения с сервером.';
                            deleteBtn.disabled = false;
                            cancelBtn.disabled = isCancelled;
                        }
                    });

                    card.appendChild(actionStatus);
                    card.appendChild(footer);

                    ordersListEl.appendChild(card);
                });
            } catch (_error) {
                ordersListEl.innerHTML = '<p class="empty-catalog-msg">Не удалось загрузить историю заказов.</p>';
            }
        }

        function showProfileView(_user) {
            if (loadingEl) loadingEl.classList.add('is-hidden');
            authSection.classList.add('is-hidden');
            profileSection.classList.remove('is-hidden');
            if (accountPageTitle) accountPageTitle.textContent = 'История заказов';
            document.title = 'История заказов - KitchenTech';

            loadMyOrders();
        }

        async function checkSession() {
            const token = getAuthToken();
            if (!token) {
                showGuestView();
                return;
            }

            try {
                const response = await fetch('/api/auth/me', {
                    headers: {
                        Authorization: `Bearer ${token}`
                    }
                });
                if (!response.ok) {
                    clearAuthSession();
                    showGuestView();
                    return;
                }
                const user = await response.json();
                setAuthSession(token, user);
                showProfileView(user);
            } catch (_error) {
                showGuestView();
            }
        }

        // Форма входа
        if (loginForm) {
            const loginInput = document.getElementById('login-identifier');
            const passwordInput = document.getElementById('login-password');
            const statusBox = document.getElementById('login-status');

            [loginInput, passwordInput].forEach(inp => {
                if (!inp) return;
                inp.addEventListener('input', () => {
                    showFieldError(inp, `error-${inp.id}`, '');
                    if (statusBox) statusBox.classList.add('is-hidden');
                });
            });

            loginForm.addEventListener('submit', async e => {
                e.preventDefault();
                let valid = true;

                const loginVal = loginInput.value.trim();
                const passVal = passwordInput.value;

                if (loginVal.length < 2) {
                    showFieldError(loginInput, 'error-login-identifier', 'Введите логин или email.');
                    valid = false;
                } else {
                    showFieldError(loginInput, 'error-login-identifier', '');
                }

                if (!passVal) {
                    showFieldError(passwordInput, 'error-login-password', 'Введите пароль.');
                    valid = false;
                } else {
                    showFieldError(passwordInput, 'error-login-password', '');
                }

                if (!valid) {
                    statusBox.className = 'form-status is-error';
                    statusBox.textContent = 'Проверьте заполнение полей формы входа.';
                    return;
                }

                try {
                    const response = await fetch('/api/auth/login', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ login: loginVal, password: passVal })
                    });
                    const payload = await response.json().catch(() => null);

                    if (!response.ok) {
                        statusBox.className = 'form-status is-error';
                        statusBox.textContent = extractApiError(payload, 'Ошибка входа.');
                        return;
                    }

                    setAuthSession(payload.access_token, payload.user);
                    loginForm.reset();
                    statusBox.className = 'form-status is-hidden';
                    showProfileView(payload.user);
                } catch (_error) {
                    statusBox.className = 'form-status is-error';
                    statusBox.textContent = 'Ошибка соединения с сервером.';
                }
            });
        }

        // Форма регистрации
        if (registerForm) {
            const usernameInput = document.getElementById('reg-username');
            const emailInput = document.getElementById('reg-email');
            const passInput = document.getElementById('reg-password');
            const confirmInput = document.getElementById('reg-password-confirm');
            const statusBox = document.getElementById('register-status');

            [usernameInput, emailInput, passInput, confirmInput].forEach(inp => {
                if (!inp) return;
                inp.addEventListener('input', () => {
                    showFieldError(inp, `error-${inp.id}`, '');
                    if (statusBox) statusBox.classList.add('is-hidden');
                });
            });

            registerForm.addEventListener('submit', async e => {
                e.preventDefault();
                let valid = true;

                const usernameVal = usernameInput.value.trim();
                const emailVal = emailInput.value.trim();
                const passVal = passInput.value;
                const confirmVal = confirmInput.value;

                if (usernameVal.length < 2) {
                    showFieldError(usernameInput, 'error-reg-username', 'Логин должен содержать минимум 2 символа.');
                    valid = false;
                } else {
                    showFieldError(usernameInput, 'error-reg-username', '');
                }

                if (!emailVal || !EMAIL_REGEX.test(emailVal)) {
                    showFieldError(emailInput, 'error-reg-email', 'Укажите корректный email (пример: user@mail.ru).');
                    valid = false;
                } else {
                    showFieldError(emailInput, 'error-reg-email', '');
                }

                if (passVal.length < 6) {
                    showFieldError(passInput, 'error-reg-password', 'Пароль должен содержать минимум 6 символов.');
                    valid = false;
                } else {
                    showFieldError(passInput, 'error-reg-password', '');
                }

                if (confirmVal !== passVal) {
                    showFieldError(confirmInput, 'error-reg-password-confirm', 'Пароли не совпадают.');
                    valid = false;
                } else {
                    showFieldError(confirmInput, 'error-reg-password-confirm', '');
                }

                if (!valid) {
                    statusBox.className = 'form-status is-error';
                    statusBox.textContent = 'Исправьте ошибки в форме регистрации.';
                    return;
                }

                try {
                    const response = await fetch('/api/auth/register', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            username: usernameVal,
                            email: emailVal,
                            password: passVal
                        })
                    });
                    const payload = await response.json().catch(() => null);

                    if (!response.ok) {
                        statusBox.className = 'form-status is-error';
                        statusBox.textContent = extractApiError(payload, 'Не удалось зарегистрироваться.');
                        return;
                    }

                    setAuthSession(payload.access_token, payload.user);
                    registerForm.reset();
                    statusBox.className = 'form-status is-hidden';
                    showProfileView(payload.user);
                } catch (_error) {
                    statusBox.className = 'form-status is-error';
                    statusBox.textContent = 'Ошибка соединения с сервером.';
                }
            });
        }

        onAccountLogout = showGuestView;

        checkSession();
    }

    // =========================================================================
    // 11. ВАЛИДАЦИЯ ФОРМ ОБРАТНОЙ СВЯЗИ (contacts.html И ГЛОБАЛЬНЫЙ FOOTER)
    // =========================================================================
    function initFeedbackForms() {
        const forms = document.querySelectorAll('.js-feedback-form');

        forms.forEach(form => {
            const nameInput = form.querySelector('[name="name"]');
            const emailInput = form.querySelector('[name="email"]');
            const messageInput = form.querySelector('[name="message"]');
            const statusBox = form.querySelector('.form-status');

            function setError(input, message) {
                if (!input) return;
                input.classList.toggle('input-error', Boolean(message));
                const fieldWrapper = input.closest('.form-field');
                const errorSpan = fieldWrapper ? fieldWrapper.querySelector('.field-error') : null;
                if (errorSpan) errorSpan.textContent = message;
            }

            function validateAll() {
                let valid = true;

                const nameVal = nameInput ? nameInput.value.trim() : '';
                if (nameVal.length < 2) {
                    setError(nameInput, 'Введите имя (минимум 2 символа).');
                    valid = false;
                } else if (/^\d+$/.test(nameVal)) {
                    setError(nameInput, 'Имя не может состоять только из цифр.');
                    valid = false;
                } else {
                    setError(nameInput, '');
                }

                const emailVal = emailInput ? emailInput.value.trim() : '';
                if (!emailVal) {
                    setError(emailInput, 'Укажите адрес электронной почты.');
                    valid = false;
                } else if (!EMAIL_REGEX.test(emailVal)) {
                    setError(emailInput, 'Некорректный формат email (пример: user@mail.ru).');
                    valid = false;
                } else {
                    setError(emailInput, '');
                }

                const msgVal = messageInput ? messageInput.value.trim() : '';
                if (msgVal.length < 10) {
                    setError(messageInput, 'Сообщение должно содержать минимум 10 символов.');
                    valid = false;
                } else {
                    setError(messageInput, '');
                }

                return valid;
            }

            [nameInput, emailInput, messageInput].forEach(input => {
                if (!input) return;
                input.addEventListener('input', () => {
                    setError(input, '');
                    if (statusBox) statusBox.classList.add('is-hidden');
                });
            });

            form.addEventListener('submit', e => {
                e.preventDefault();
                if (!validateAll()) {
                    if (statusBox) {
                        statusBox.className = 'form-status is-error';
                        statusBox.textContent = 'Пожалуйста, исправьте ошибки в форме.';
                    }
                    return;
                }

                if (statusBox) {
                    statusBox.className = 'form-status is-success';
                    statusBox.textContent = 'Сообщение прошло проверку и готово к отправке!';
                }
                form.reset();
            });
        });
    }

    // Инициализация всех модулей
    updateNavAuthState();
    initNavProfileMenu();
    initCartButtons();
    initCartPage();
    initPopularProducts();
    initCatalogPage();
    initProductPage();
    initAccountPage();
    initFeedbackForms();
    initCurrencyBar();
});
