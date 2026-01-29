from flask import Flask, render_template, request, redirect, url_for
import sqlite3
import os

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'static/uploads'

# Database connection
def get_db():
    conn = sqlite3.connect('thrift.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            description TEXT,
            cost_price REAL,
            selling_price REAL,
            previous_price REAL DEFAULT 0,
            image TEXT,
            status TEXT DEFAULT 'AVAILABLE',
            on_sale INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


init_db()

@app.route('/')
def customer():
    conn = get_db()
    products = conn.execute("SELECT * FROM products").fetchall()
    conn.close()
    return render_template('customer.html', products=products)
    search = request.args.get('search', '')

    conn = get_db()
    if search:
        products = conn.execute(
            """
            SELECT * FROM products
            WHERE status IN ('AVAILABLE', 'HOLD')
            AND (name LIKE ? OR description LIKE ?)
            """,
            (f'%{search}%', f'%{search}%')
        ).fetchall()
    else:
        products = conn.execute(
            "SELECT * FROM products WHERE status IN ('AVAILABLE', 'HOLD')"
        ).fetchall()

    conn.close()
    return render_template('customer.html', products=products, search=search)

def add_previous_price_column():
    conn = get_db()
    try:
        conn.execute("ALTER TABLE products ADD COLUMN previous_price REAL DEFAULT 0")
        conn.commit()
    except sqlite3.OperationalError:
        # Column already exists, ignore
        pass
    conn.close()

# Call this after init_db()
init_db()
add_previous_price_column()


@app.route('/product/<int:product_id>')
def product(product_id):
    conn = get_db()
    product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    conn.close()

    if not product:
        return "Product not found", 404

    # Ensure previous_price is not None
    product = dict(product)  # convert Row to dict
    if product.get('previous_price') is None:
        product['previous_price'] = 0

    return render_template('product.html', product=product)


@app.route('/admin', methods=['GET', 'POST'])
def admin():
    conn = get_db()
    if request.method == 'POST':
        # Handle adding a new product
        name = request.form['name']
        description = request.form['description']
        cost_price = int(request.form['cost_price'])
        selling_price = int(request.form['selling_price'])
        image = request.files['image']
        on_sale = 1 if 'on_sale' in request.form else 0

        image_name = image.filename
        if image_name:
            image.save(os.path.join(app.config['UPLOAD_FOLDER'], image_name))
        else:
            image_name = None  # fallback if no image uploaded

        conn.execute(
            "INSERT INTO products (name, description, cost_price, selling_price, image, on_sale) VALUES (?, ?, ?, ?, ?, ?)",
            (name, description, cost_price, selling_price, image_name, on_sale)
        )
        conn.commit()

    products = conn.execute("SELECT * FROM products").fetchall()
    total_cost = sum(p['cost_price'] for p in products if p['status']=='SOLD')
    total_profit = sum((p['selling_price'] - p['cost_price']) for p in products if p['status']=='SOLD')
    conn.close()

    return render_template('admin.html', products=products, total_cost=total_cost, total_profit=total_profit)

@app.route('/update_status', methods=['POST'])
def update_status():
    product_id = request.form['product_id']
    
    # Get updated fields from the form
    name = request.form['name']
    description = request.form['description']
    cost_price = int(request.form['cost_price'])
    selling_price = int(request.form['selling_price'])
    status = request.form['status']
    on_sale = 1 if request.form.get('on_sale') else 0

    conn = get_db()
    # Get current selling price
    current = conn.execute("SELECT selling_price FROM products WHERE id=?", (product_id,)).fetchone()
    previous_price = current['selling_price'] if selling_price != current['selling_price'] and on_sale else 0

    conn.execute(
        "UPDATE products SET status=?, selling_price=?, on_sale=?, previous_price=? WHERE id=?",
        (status, selling_price, on_sale, previous_price, product_id)
    )
    conn.commit()
    conn.close()
    return redirect(url_for('admin'))

    # Handle image update if a new file is uploaded
    image = request.files.get('image')
    if image and image.filename:
        image_name = image.filename
        image.save(os.path.join(app.config['UPLOAD_FOLDER'], image_name))
        image_sql = ", image=?"
    else:
        image_name = None
        image_sql = ""  # do not update image

    conn = get_db()
    if image_name:
        conn.execute(
            f"UPDATE products SET name=?, description=?, cost_price=?, selling_price=?, status=?, on_sale=? {image_sql} WHERE id=?",
            (name, description, cost_price, selling_price, status, on_sale, image_name, product_id)
        )
    else:
        conn.execute(
            "UPDATE products SET name=?, description=?, cost_price=?, selling_price=?, status=?, on_sale=? WHERE id=?",
            (name, description, cost_price, selling_price, status, on_sale, product_id)
        )

    conn.commit()
    conn.close()
    return redirect(url_for('admin'))

@app.route('/add_inventory')
def add_inventory():
    return render_template('add_inventory.html')

import json

@app.route('/get_products')
def get_products():
    conn = get_db()
    products = conn.execute("SELECT * FROM products WHERE status != 'SOLD'").fetchall()
    conn.close()
    # Convert rows to list of dicts
    products_list = [dict(p) for p in products]
    return json.dumps(products_list)

if __name__ == '__main__':
    app.run(debug=True)
