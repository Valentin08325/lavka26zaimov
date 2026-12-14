import sqlite3
import random
import string
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'lavka26zaimov_super_secret_key'  # Ключ за сигурност на сесиите
DB_NAME = 'database.db'


# --- ПОМОЩНИ ФУНКЦИИ ЗА БАЗАТА ДАННИ ---

def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row  # Позволява достъп до колоните по име
    return conn


def init_db():
    """Създава таблиците и зарежда начални данни, ако базата е празна."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Таблица за администратори
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
    ''')

    # 2. Таблица за категории
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL
        )
    ''')

    # 3. Таблица за продукти
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            price REAL NOT NULL,
            stock_quantity INTEGER NOT NULL DEFAULT 0,
            image_url TEXT,
            category_id INTEGER,
            FOREIGN KEY (category_id) REFERENCES categories (id)
        )
    ''')

    # 4. Таблица за поръчки
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_code TEXT UNIQUE NOT NULL,
            customer_name TEXT NOT NULL,
            pickup_time TEXT NOT NULL,
            total_price REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'Нова',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 5. Таблица за артикулите в поръчката
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders (id),
            FOREIGN KEY (product_id) REFERENCES products (id)
        )
    ''')

    # Проверка дали има създаден админ, ако не -> създаваме по подразбиране
    cursor.execute('SELECT COUNT(*) FROM users')
    if cursor.fetchone()[0] == 0:
        admin_pass = generate_password_hash('admin123')
        cursor.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)', ('admin', admin_pass))

    # Проверка дали има категории и продукти, ако не -> добавяме примерни
    cursor.execute('SELECT COUNT(*) FROM categories')
    if cursor.fetchone()[0] == 0:
        categories = [('Сандвичи',), ('Тестени изделия',), ('Напитки',), ('Десерти и плодове',)]
        cursor.executemany('INSERT INTO categories (name) VALUES (?)', categories)

        sample_products = [
            ('Клуб сандвич с пиле', 'Пълнозърнест хляб, пилешко филе, кашкавал, домат и зелена салата', 3.50, 15, 'sandwich.jpg', 1),
            ('Тост с шунка и кашкавал', 'Топъл препечен сандвич с качествена шунка и кашкавал', 2.80, 20, 'toast.jpg', 1),
            ('Баничка със сирене', 'Прясно изпечена домашна баница с краве сирене (180 гр.)', 2.20, 25, 'banitsa.jpg', 2),
            ('Кроасан с шоколад', 'Пухкав маслен кроасан с пълнеж от течен шоколад', 1.90, 18, 'croissant.jpg', 2),
            ('Айрян 330 мл', 'Охладен домашен айрян', 1.30, 30, 'ayran.jpg', 3),
            ('Минерална вода 500 мл', 'Изворна вода', 1.00, 40, 'water.jpg', 3),
            ('Ябълка (Червена превъзходна)', 'Свежа българска ябълка', 0.90, 12, 'apple.jpg', 4)
        ]
        cursor.executemany('''
            INSERT INTO products (name, description, price, stock_quantity, image_url, category_id)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', sample_products)

    conn.commit()
    conn.close()


def generate_order_code():
    """Генерира кратък уникален код за поръчка (напр. LVK-482)."""
    digits = ''.join(random.choices(string.digits, k=3))
    return f"LVK-{digits}"


# ==========================================
# 1. ПУБЛИЧНА ЧАСТ (ЗА УЧЕНИЦИ И УЧИТЕЛИ)
# ==========================================

@app.route('/')
def index():
    """Начална страница с менюто и филтри по категории."""
    category_id = request.args.get('category')
    search_query = request.args.get('q', '').strip()

    conn = get_db_connection()
    categories = conn.execute('SELECT * FROM categories').fetchall()

    query = '''
        SELECT p.*, c.name as category_name 
        FROM products p 
        LEFT JOIN categories c ON p.category_id = c.id 
        WHERE 1=1
    '''
    params = []

    if category_id:
        query += ' AND p.category_id = ?'
        params.append(category_id)

    if search_query:
        query += ' AND p.name LIKE ?'
        params.append(f'%{search_query}%')

    products = conn.execute(query, params).fetchall()
    conn.close()

    # Брой артикули в количката за визуализация в навигацията
    cart = session.get('cart', {})
    cart_count = sum(cart.values())

    return render_template(
        'public/index.html',
        products=products,
        categories=categories,
        selected_category=category_id,
        search_query=search_query,
        cart_count=cart_count
    )


@app.route('/cart/add/<int:product_id>', methods=['POST'])
def add_to_cart(product_id):
    """Добавяне на продукт в количката (сесията)."""
    quantity = int(request.form.get('quantity', 1))
    cart = session.get('cart', {})

    product_key = str(product_id)
    cart[product_key] = cart.get(product_key, 0) + quantity
    session['cart'] = cart

    flash('Продуктът беше добавен в количката!', 'success')
    return redirect(request.referrer or url_for('index'))


@app.route('/cart/remove/<int:product_id>')
def remove_from_cart(product_id):
    """Премахване на продукт от количката."""
    cart = session.get('cart', {})
    product_key = str(product_id)
    if product_key in cart:
        del cart[product_key]
        session['cart'] = cart
    return redirect(url_for('view_cart'))


@app.route('/cart')
def view_cart():
    """Преглед на количката и форма за финализиране на поръчката."""
    cart = session.get('cart', {})
    conn = get_db_connection()

    cart_items = []
    total_price = 0.0

    for product_id, qty in cart.items():
        product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
        if product:
            subtotal = product['price'] * qty
            total_price += subtotal
            cart_items.append({
                'product': product,
                'quantity': qty,
                'subtotal': subtotal
            })

    conn.close()
    return render_template('public/cart.html', cart_items=cart_items, total_price=total_price)


@app.route('/checkout', methods=['POST'])
def checkout():
    """Записване на поръчката в базата данни и намаляване на наличностите."""
    cart = session.get('cart', {})
    if not cart:
        flash('Количката ви е празна.', 'warning')
        return redirect(url_for('index'))

    customer_name = request.form.get('customer_name', '').strip()
    pickup_time = request.form.get('pickup_time', '').strip()

    if not customer_name or not pickup_time:
        flash('Моля, въведете име/клас и час за взимане.', 'danger')
        return redirect(url_for('view_cart'))

    conn = get_db_connection()
    cursor = conn.cursor()

    total_price = 0.0
    order_items_data = []

    # Проверка на наличности и изчисляване на общата сума
    for product_id, qty in cart.items():
        product = cursor.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
        if not product or product['stock_quantity'] < qty:
            conn.close()
            flash(f'Недостатъчна наличност за продукт: {product["name"] if product else "Неизвестен"}', 'danger')
            return redirect(url_for('view_cart'))

        subtotal = product['price'] * qty
        total_price += subtotal
        order_items_data.append((product['id'], qty, product['price']))

    # Създаване на поръчката
    order_code = generate_order_code()
    cursor.execute('''
        INSERT INTO orders (order_code, customer_name, pickup_time, total_price, status)
        VALUES (?, ?, ?, ?, 'Нова')
    ''', (order_code, customer_name, pickup_time, total_price))
    order_id = cursor.lastrowid

    # Записване на артикулите и обновяване на складовата наличност
    for prod_id, qty, unit_price in order_items_data:
        cursor.execute('''
            INSERT INTO order_items (order_id, product_id, quantity, unit_price)
            VALUES (?, ?, ?, ?)
        ''', (order_id, prod_id, qty, unit_price))

        cursor.execute('''
            UPDATE products SET stock_quantity = stock_quantity - ? WHERE id = ?
        ''', (qty, prod_id))

    conn.commit()
    conn.close()

    # Изчистване на количката
    session.pop('cart', None)

    flash(f'Поръчката е приета успешно! Вашият код за получаване е: {order_code}', 'success')
    return redirect(url_for('index'))


# ==========================================
# 2. АДМИНИСТРАТИВНА ЧАСТ (ЗА ПЕРСОНАЛА)
# ==========================================

def is_admin_logged_in():
    return 'admin_id' in session


@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    """Вход в административния панел."""
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()

        if user and check_password_hash(user['password_hash'], password):
            session['admin_id'] = user['id']
            session['admin_username'] = user['username']
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Грешно потребителско име или парола!', 'danger')

    return render_template('admin/login.html')


@app.route('/admin/logout')
def admin_logout():
    """Изход от административния панел."""
    session.pop('admin_id', None)
    session.pop('admin_username', None)
    return redirect(url_for('index'))


@app.route('/admin')
def admin_dashboard():
    """Административно табло: статистика и списък с поръчки."""
    if not is_admin_logged_in():
        return redirect(url_for('admin_login'))

    conn = get_db_connection()

    # Статистика
    total_orders = conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]
    pending_orders = conn.execute("SELECT COUNT(*) FROM orders WHERE status != 'Предадена'").fetchone()[0]
    total_revenue = conn.execute('SELECT COALESCE(SUM(total_price), 0) FROM orders').fetchone()[0]

    # Всички поръчки (най-новите първи)
    orders_raw = conn.execute('SELECT * FROM orders ORDER BY created_at DESC').fetchall()
    orders = []

    for o in orders_raw:
        items = conn.execute('''
            SELECT oi.quantity, oi.unit_price, p.name 
            FROM order_items oi 
            JOIN products p ON oi.product_id = p.id 
            WHERE oi.order_id = ?
        ''', (o['id'],)).fetchall()
        orders.append({'info': o, 'items': items})

    conn.close()
    return render_template(
        'admin/dashboard.html',
        orders=orders,
        total_orders=total_orders,
        pending_orders=pending_orders,
        total_revenue=total_revenue
    )


@app.route('/admin/order/<int:order_id>/status', methods=['POST'])
def update_order_status(order_id):
    """Промяна на статуса на поръчка (Нова -> В процес -> Готова -> Предадена)."""
    if not is_admin_logged_in():
        return redirect(url_for('admin_login'))

    new_status = request.form.get('status')
    conn = get_db_connection()
    conn.execute('UPDATE orders SET status = ? WHERE id = ?', (new_status, order_id))
    conn.commit()
    conn.close()

    flash('Статусът на поръчката беше обновен.', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/products', methods=['GET', 'POST'])
def admin_products():
    """Управление на продуктите (Преглед и Добавяне)."""
    if not is_admin_logged_in():
        return redirect(url_for('admin_login'))

    conn = get_db_connection()

    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        price = float(request.form.get('price', 0))
        stock_quantity = int(request.form.get('stock_quantity', 0))
        category_id = int(request.form.get('category_id'))
        image_url = request.form.get('image_url') or 'default.jpg'

        conn.execute('''
            INSERT INTO products (name, description, price, stock_quantity, image_url, category_id)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (name, description, price, stock_quantity, image_url, category_id))
        conn.commit()
        flash('Новият продукт беше добавен успешно!', 'success')
        return redirect(url_for('admin_products'))

    products = conn.execute('''
        SELECT p.*, c.name as category_name 
        FROM products p 
        LEFT JOIN categories c ON p.category_id = c.id
        ORDER BY p.id DESC
    ''').fetchall()
    categories = conn.execute('SELECT * FROM categories').fetchall()
    conn.close()

    return render_template('admin/products.html', products=products, categories=categories)


@app.route('/admin/products/update/<int:product_id>', methods=['POST'])
def update_product(product_id):
    """Бърза редакция на цена и наличност на продукт."""
    if not is_admin_logged_in():
        return redirect(url_for('admin_login'))

    price = float(request.form.get('price'))
    stock_quantity = int(request.form.get('stock_quantity'))

    conn = get_db_connection()
    conn.execute('''
        UPDATE products SET price = ?, stock_quantity = ? WHERE id = ?
    ''', (price, stock_quantity, product_id))
    conn.commit()
    conn.close()

    flash('Продуктът беше обновен.', 'success')
    return redirect(url_for('admin_products'))


@app.route('/admin/products/delete/<int:product_id>', methods=['POST'])
def delete_product(product_id):
    """Изтриване на продукт от менюто."""
    if not is_admin_logged_in():
        return redirect(url_for('admin_login'))

    conn = get_db_connection()
    conn.execute('DELETE FROM products WHERE id = ?', (product_id,))
    conn.commit()
    conn.close()

    flash('Продуктът беше изтрит.', 'info')
    return redirect(url_for('admin_products'))


# --- СТАРТИРАНЕ НА ПРИЛОЖЕНИЕТО ---

if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
