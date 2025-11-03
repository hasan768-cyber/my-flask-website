# --- ১. ইমপোর্ট সেকশন ---
from dotenv import load_dotenv
load_dotenv() # .env ফাইল লোড করার জন্য

import os
import sqlite3
import re
import random
from functools import wraps
from flask import (
    Flask, render_template, request, redirect, url_for, session, g,
    flash, abort, cli
)
from flask_mail import Mail, Message
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename # ছবি আপলোডের জন্য

# --- ২. অ্যাপ কনফিগারেশন ---
app = Flask(__name__)

# Load configuration from environment variables (.env file)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'default_secret_key_for_dev')
app.config['DATABASE'] = os.path.join(app.instance_path, 'zyrae.sqlite')
app.config['UPLOAD_FOLDER'] = os.path.join(app.static_folder, 'uploads') # ছবি আপলোডের ফোল্ডার
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # (Optional: 16MB max file size)

# Flask-Mail configuration (reads from .env)
app.config['MAIL_SERVER'] = os.environ.get('MAIL_SERVER')
app.config['MAIL_PORT'] = int(os.environ.get('MAIL_PORT', 587))
app.config['MAIL_USE_TLS'] = os.environ.get('MAIL_USE_TLS', 'true').lower() == 'true'
app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME')
app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD')
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_USERNAME')

mail = Mail(app)

# Ensure instance and upload folders exist
try:
    os.makedirs(app.instance_path)
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True) # Upload ফোল্ডার তৈরি
except OSError:
    pass

# --- ৩. ডেটাবেস ম্যানেজমেন্ট ---
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(
            app.config['DATABASE'],
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    db = get_db()
    with app.open_resource('schema.sql') as f:
        db.executescript(f.read().decode('utf8'))
    print("Initialized the database.")
    insert_sample_products()

def insert_sample_products():
    # Placeholder images, you should replace these in the admin panel
    sample_products = [
        ('Classic Hoodie', 1200, 'https://via.placeholder.com/400x400.png?text=Classic+Hoodie', 'A comfortable classic hoodie.', 'Hoodies', 50),
        ('Oversized Sweatshirt', 1400, 'https://via.placeholder.com/400x400.png?text=Oversized+Sweatshirt', 'A trendy oversized sweatshirt.', 'Sweatshirts', 40),
        ('Acid-wash Hoodie', 1600, 'https://via.placeholder.com/400x400.png?text=Acid-wash+Hoodie', 'Unique acid-wash finish.', 'Acid-wash Hoodies', 30),
        ('Baggy Pants', 1100, 'https://via.placeholder.com/400x400.png?text=Baggy+Pants', 'Relaxed fit baggy pants.', 'Baggy Pants', 60),
        ('Cropped Hoodie', 1250, 'https://via.placeholder.com/400x400.png?text=Cropped+Hoodie', 'Stylish cropped hoodie.', 'Hoodies', 35),
        ('Streetwear Hoodie', 1500, 'https://via.placeholder.com/400x400.png?text=Streetwear+Hoodie', 'Bold streetwear graphic hoodie.', 'Hoodies', 25),
        ('Vintage Wash Hoodie', 1550, 'https://via.placeholder.com/400x400.png?text=Vintage+Wash+Hoodie', 'Faded vintage wash.', 'Acid-wash Hoodies', 20),
        ('Relaxed Fit Pants', 1000, 'https://via.placeholder.com/400x400.png?text=Relaxed+Fit+Pants', 'Comfortable relaxed pants.', 'Baggy Pants', 50)
    ]
    db = get_db()
    cursor = db.cursor()
    # Check if products table is empty before inserting
    count = db.execute('SELECT COUNT(id) FROM products').fetchone()[0]
    if count == 0:
        cursor.executemany(
            'INSERT INTO products (name, price, image_url, description, category, stock) VALUES (?, ?, ?, ?, ?, ?)',
            sample_products
        )
        db.commit()
        print(f"Inserted {len(sample_products)} sample products.")
    else:
        print("Products table already contains data. Skipping sample product insertion.")


@app.cli.command('init-db')
def init_db_command():
    """Clear existing data and create new tables with sample products."""
    # Ensure instance folder exists before initializing DB
    if not os.path.exists(app.instance_path):
        os.makedirs(app.instance_path)
    # Delete existing DB file if it exists
    db_path = app.config['DATABASE']
    if os.path.exists(db_path):
        os.remove(db_path)
        print("Removed existing database file.")
    init_db()


@app.cli.command('create-admin')
@cli.with_appcontext
def create_admin_command():
    """Create a new admin user."""
    print("Creating new admin user...")
    username = input("Username: ")
    email = input("Email: ")
    phone = input("Phone Number (+880...): ")
    password = input("Password: ")

    if not username or not email or not phone or not password:
        print("All fields are required.")
        return

    if not is_valid_phone(phone):
        print("Invalid Bangladeshi phone number.")
        return

    db = get_db()
    try:
        db.execute(
            "INSERT INTO users (username, email, phone_number, password_hash, is_verified, is_admin) VALUES (?, ?, ?, ?, 1, 1)",
            (username, email, phone, generate_password_hash(password)),
        )
        db.commit()
        print(f"Admin user '{username}' created successfully.")
    except db.IntegrityError:
        print(f"Error: Username '{username}' or Email '{email}' already exists.")
    except Exception as e:
        print(f"An error occurred: {e}")

# --- ৪. হেলপার ফাংশন ও ডেকোরেটর ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('You must be logged in to view this page.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('You must be logged in to view this page.', 'error')
            return redirect(url_for('admin_login'))
        if not session.get('is_admin'):
            flash('You do not have permission to access this page.', 'error')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

# --- Validation Helpers ---
def is_valid_email(email):
    return re.match(r'[^@]+@[^@]+\.[^@]+', email)

def is_valid_phone(phone):
    return re.match(r'^(\+?880|0)1[3-9]\d{8}$', phone)

def is_strong_password(password):
    return len(password) >= 6

# --- Authentication (OTP) Helpers ---
def generate_otp():
    return str(random.randint(100000, 999999))

def send_otp_email(email, otp):
    if not app.config['MAIL_USERNAME'] or not app.config['MAIL_PASSWORD']:
        print("MAIL_USERNAME or MAIL_PASSWORD not set. Cannot send email.")
        flash('Email server is not configured. Could not send OTP.', 'error')
        return False
    try:
        msg = Message(
            'Your Zyrae Verification Code',
            recipients=[email]
        )
        msg.body = f'Welcome to Zyrae!\n\nYour One-Time Password (OTP) is: {otp}\n\nThis code is valid for 10 minutes.'
        mail.send(msg)
        return True
    except Exception as e:
        print(f"Error sending email: {e}")
        flash(f'Error sending verification email: {e}', 'error')
        return False

# --- ৫. প্রধান রুট (Public Pages) ---
@app.route('/')
def index():
    db = get_db()
    featured_products = db.execute('SELECT * FROM products ORDER BY id DESC LIMIT 4').fetchall()
    return render_template('index.html', products=featured_products)

@app.route('/products')
@login_required # লগইন করা না থাকলে দেখাবে না
def products():
    db = get_db()
    category = request.args.get('category')
    
    query = 'SELECT * FROM products'
    params = ()
    
    if category:
        query += ' WHERE category = ?'
        params = (category,)
        
    all_products = db.execute(query, params).fetchall()
    categories = db.execute('SELECT DISTINCT category FROM products').fetchall()
    
    return render_template('products.html', products=all_products, categories=categories, selected_category=category)

@app.route('/product/<int:product_id>')
@login_required # লগইন করা না থাকলে দেখাবে না
def product_detail(product_id):
    db = get_db()
    product = db.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    if product is None:
        abort(404)
    return render_template('product_detail.html', product=product)

# --- ৬. সার্চ রুট ---
@app.route('/search')
@login_required
def search():
    query = request.args.get('query', '')
    if not query:
        return redirect(url_for('products'))

    db = get_db()
    search_term = f'%{query}%'
    results = db.execute(
        'SELECT * FROM products WHERE name LIKE ? OR description LIKE ?',
        (search_term, search_term)
    ).fetchall()
    results_count = len(results)
    
    return render_template('search_results.html', products=results, query=query, results_count=results_count)

# --- ৭. কন্টাক্ট রুট ---
@app.route('/contact', methods=['GET', 'POST'])
@login_required
def contact():
    if request.method == 'POST':
        customer_name = request.form['name']
        customer_email = request.form['email']
        customer_message = request.form['message']
        admin_email = app.config['MAIL_USERNAME']
        msg_body = f"""
        New Contact Form Message from Zyrae Website
        ----------------------------------------------
        From: {customer_name}
        Email: {customer_email}
        
        Message:
        {customer_message}
        """
        try:
            msg = Message(
                subject=f"New Contact Message from {customer_name}",
                body=msg_body,
                sender=app.config['MAIL_DEFAULT_SENDER'],
                recipients=[admin_email],
                reply_to=customer_email
            )
            mail.send(msg)
            flash('Your message has been sent successfully!', 'success')
        except Exception as e:
            print(f"Error sending contact email: {e}")
            flash('Sorry, there was an error sending your message.', 'error')
        return redirect(url_for('contact'))
    return render_template('contact.html')


# --- ৮. অথেন্টিকেশন রুট (রেজিস্টার, লগইন, OTP, পাসওয়ার্ড রিসেট) ---
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        phone_number = request.form['phone_number']
        password = request.form['password']
        db = get_db()
        error = None

        if not username: error = 'Username is required.'
        elif not email or not is_valid_email(email): error = 'A valid email is required.'
        elif not phone_number or not is_valid_phone(phone_number): error = 'A valid BD phone number is required.'
        elif not password or not is_strong_password(password): error = 'Password must be at least 6 characters.'
        
        if error is None:
            user_by_email = db.execute('SELECT id FROM users WHERE email = ?', (email,)).fetchone()
            user_by_username = db.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
            if user_by_email: error = f"Email {email} is already registered."
            elif user_by_username: error = f"Username {username} is already taken."
            else:
                otp = generate_otp()
                if send_otp_email(email, otp):
                    session['registration_data'] = {
                        'username': username, 'email': email, 'phone_number': phone_number,
                        'password_hash': generate_password_hash(password)
                    }
                    session['otp'] = otp
                    flash('A 6-digit OTP sent to your email. Please verify.', 'success')
                    return redirect(url_for('verify_otp'))
                else:
                    error = 'Failed to send verification email.'
        if error: flash(error, 'error')
    return render_template('register.html')

@app.route('/verify_otp', methods=['GET', 'POST'])
def verify_otp():
    if 'registration_data' not in session or 'otp' not in session:
        flash('No registration data found. Please register again.', 'error')
        return redirect(url_for('register'))

    if request.method == 'POST':
        user_otp = request.form['otp']
        if user_otp == session['otp']:
            data = session['registration_data']
            db = get_db()
            try:
                db.execute(
                    'INSERT INTO users (username, email, phone_number, password_hash, is_verified) VALUES (?, ?, ?, ?, 1)',
                    (data['username'], data['email'], data['phone_number'], data['password_hash'])
                )
                db.commit()
                session.pop('registration_data', None)
                session.pop('otp', None)
                flash('Registration successful! You can now log in.', 'success')
                return redirect(url_for('login'))
            except db.IntegrityError:
                flash('Error: Email or username may already be registered.', 'error')
                return redirect(url_for('register'))
        else:
            flash('Invalid OTP. Please try again.', 'error')
    return render_template('verify_otp.html', email=session['registration_data']['email'])

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email_or_username = request.form['email_or_username']
        password = request.form['password']
        db = get_db()
        error = None
        user = db.execute('SELECT * FROM users WHERE email = ? OR username = ?', (email_or_username, email_or_username)).fetchone()

        if user is None: error = 'Invalid email/username or password.'
        elif not check_password_hash(user['password_hash'], password): error = 'Invalid email/username or password.'
        elif not user['is_verified']: error = 'Account not verified. Check email or register again.'
        
        if error is None:
            session.clear()
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['is_admin'] = user['is_admin']
            flash(f'Welcome back, {user["username"]}!', 'success')
            if user['is_admin']: return redirect(url_for('admin_dashboard'))
            else: return redirect(url_for('index'))
        flash(error, 'error')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'success')
    return redirect(url_for('index'))

# --- Password Reset Routes (OTP System) ---
@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form['email']
        db = get_db()
        user = db.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
        if user:
            otp = generate_otp()
            session['reset_otp'] = otp
            session['reset_email'] = email
            try:
                send_otp_email(email, otp) # Use the same OTP email function
                flash(f'An OTP has been sent to {email}. It is valid for 10 minutes.', 'success')
                return redirect(url_for('verify_reset_otp'))
            except Exception as e:
                print(f"Error sending reset OTP: {e}")
                flash('Failed to send OTP email. Please try again.', 'error')
        else:
            flash('If an account exists, an OTP will be sent.', 'success')
    return render_template('forgot_password.html')

@app.route('/verify_reset_otp', methods=['GET', 'POST'])
def verify_reset_otp():
    if 'reset_email' not in session or 'reset_otp' not in session:
        flash('Invalid request. Please try again.', 'error')
        return redirect(url_for('forgot_password'))
    email = session['reset_email']
    if request.method == 'POST':
        user_otp = request.form['otp']
        if user_otp == session['reset_otp']:
            flash('OTP verified. Set new password.', 'success')
            session.pop('reset_otp', None)
            session['reset_otp_verified'] = True
            return redirect(url_for('reset_password'))
        else:
            flash('Invalid OTP.', 'error')
    return render_template('verify_reset_otp.html', email=email)

@app.route('/reset_password', methods=['GET', 'POST'])
def reset_password():
    if 'reset_email' not in session or not session.get('reset_otp_verified'):
        flash('Verify OTP first.', 'error')
        return redirect(url_for('forgot_password'))
    email = session['reset_email']
    if request.method == 'POST':
        new_password = request.form['password']
        if not is_strong_password(new_password):
            flash('Password must be >= 6 characters.', 'error')
            return render_template('reset_password.html')
        password_hash = generate_password_hash(new_password)
        db = get_db()
        db.execute('UPDATE users SET password_hash = ? WHERE email = ?', (password_hash, email))
        db.commit()
        session.pop('reset_email', None)
        session.pop('reset_otp_verified', None)
        flash('Password updated! Log in with new password.', 'success')
        return redirect(url_for('login'))
    return render_template('reset_password.html')


# --- ৯. কার্ট রুট ---
@app.route('/cart')
@login_required
def cart():
    user_id = session['user_id']
    db = get_db()
    cart_items = db.execute(
        '''SELECT p.id, p.name, p.price, p.image_url, c.quantity
           FROM cart c JOIN products p ON c.product_id = p.id WHERE c.user_id = ?''', (user_id,)
    ).fetchall()
    total_price = sum(item['price'] * item['quantity'] for item in cart_items)
    return render_template('cart.html', cart_items=cart_items, total_price=total_price)

@app.route('/add_to_cart/<int:product_id>', methods=['POST'])
@login_required
def add_to_cart(product_id):
    user_id = session['user_id']
    db = get_db()
    existing_item = db.execute('SELECT * FROM cart WHERE user_id = ? AND product_id = ?', (user_id, product_id)).fetchone()
    if existing_item:
        db.execute('UPDATE cart SET quantity = quantity + 1 WHERE user_id = ? AND product_id = ?', (user_id, product_id))
    else:
        db.execute('INSERT INTO cart (user_id, product_id, quantity) VALUES (?, ?, 1)', (user_id, product_id))
    db.commit()
    flash('Item added to cart!', 'success')
    return redirect(request.referrer or url_for('products'))

@app.route('/update_cart/<int:product_id>', methods=['POST'])
@login_required
def update_cart(product_id):
    user_id = session['user_id']
    try: quantity = int(request.form['quantity'])
    except ValueError:
        flash('Invalid quantity.', 'error')
        return redirect(url_for('cart'))
    if quantity <= 0: return redirect(url_for('remove_from_cart', product_id=product_id)) # POST needed?
    db = get_db()
    db.execute('UPDATE cart SET quantity = ? WHERE user_id = ? AND product_id = ?', (quantity, user_id, product_id))
    db.commit()
    flash('Cart updated.', 'success')
    return redirect(url_for('cart'))

# GET method allowed for simplicity, but POST is better
@app.route('/remove_from_cart/<int:product_id>')
@login_required
def remove_from_cart(product_id):
    user_id = session['user_id']
    db = get_db()
    db.execute('DELETE FROM cart WHERE user_id = ? AND product_id = ?', (user_id, product_id))
    db.commit()
    flash('Item removed from cart.', 'success')
    return redirect(url_for('cart'))


# --- ১০. অর্ডার প্লেসমেন্ট এবং পেমেন্ট রুট ---
@app.route('/buy_now_form/<int:product_id>')
@login_required
def buy_now_form(product_id):
    user_id = session['user_id']
    db = get_db()
    
    product = db.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    if product is None: abort(404)
    
    addresses = db.execute('SELECT * FROM addresses WHERE user_id = ? ORDER BY is_default DESC, id DESC', (user_id,)).fetchall()
    
    # --- নতুন কোড: সাইজগুলো লিস্টে কনভার্ট করা ---
    available_sizes = []
    if product['sizes_available']:
        # কমা দিয়ে ভাগ করা এবং খালি স্পেস বাদ দেওয়া
        available_sizes = [size.strip() for size in product['sizes_available'].split(',') if size.strip()]
    # --- কোড শেষ ---
    
    return render_template('buy_now_form.html',
                           product=product,
                           addresses=addresses,
                           available_sizes=available_sizes) # <-- লিস্টটি টেমপ্লেটে পাঠানো

@app.route('/place_order', methods=['POST'])
def place_order():
    if 'user_id' not in session:
        flash('You must be logged in to place an order.', 'error')
        return redirect(url_for('login'))
    user_id = session['user_id']
    try:
        payment_method = request.form['payment_method']
        product_id = request.form['product_id']
        name = request.form['name']
        full_address = request.form['full_address']
        mobile = request.form['mobile']
        email = request.form.get('email', '')
        size = request.form['size']
        quantity = int(request.form['quantity'])
        delivery_location = request.form['delivery_location']
        
        db = get_db()
        product = db.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
        if not product:
            flash('Error: Product not found.', 'error')
            return redirect(url_for('index'))
        
        if delivery_location == "Inside Dhaka": delivery_charge = 80
        elif delivery_location == "Outside Dhaka": delivery_charge = 140
        else: delivery_charge = 0
        subtotal = product['price'] * quantity
        grand_total = subtotal + delivery_charge

        order_data = {
            'user_id': user_id, 'name': name, 'email': email, 'address': full_address, 'phone': mobile,
            'product_id': product_id, 'product_name': product['name'], 'quantity': quantity, 'size': size, 
            'grand_total': grand_total, 'payment_method': payment_method
        }

        if payment_method == 'Cash on Delivery':
            db.execute(
                '''INSERT INTO orders (user_id, customer_name, customer_email, customer_address, customer_phone, 
                   product_id, product_name, quantity, size, grand_total, payment_method, status) 
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Confirmed')''',
                (user_id, name, email, full_address, mobile, product_id, product['name'], 
                 quantity, size, grand_total, payment_method)
            )
            db.commit()
            send_order_email_to_admin(order_data) # type: ignore
            session['last_order_details'] = {'name': name, 'product_name': product['name'], 'grand_total': grand_total, 'address': full_address}
            return redirect(url_for('order_confirmation'))
        elif payment_method == 'Online Payment':
            session['pending_online_order'] = order_data
            return redirect(url_for('online_payment_options'))
    except Exception as e:
        print(f"Error placing order: {e}")
        flash('There was an error processing your order.', 'error')
        return redirect(request.referrer or url_for('index'))

@app.route('/online_payment_options')
@login_required
def online_payment_options():
    if 'pending_online_order' not in session:
        flash('No pending order found.', 'error')
        return redirect(url_for('index'))
    order_data = session['pending_online_order']
    return render_template('online_payment_options.html', order=order_data)

@app.route('/enter_transaction_id/<payment_gateway>')
@login_required
def enter_transaction_id(payment_gateway):
    if 'pending_online_order' not in session:
        flash('No pending order found.', 'error')
        return redirect(url_for('index'))
    order_data = session['pending_online_order']
    payment_numbers = {'bKash': '01740242123', 'Nagad': '01740242123', 'Rocket': '01740242123'} # আপনার নম্বর
    if payment_gateway not in payment_numbers:
        flash('Invalid payment gateway.', 'error')
        return redirect(url_for('online_payment_options'))
    payment_number = payment_numbers[payment_gateway]
    return render_template('enter_transaction_id.html', order=order_data, gateway=payment_gateway, payment_number=payment_number)

@app.route('/submit_transaction_id', methods=['POST'])
@login_required
def submit_transaction_id():
    if 'pending_online_order' not in session:
        flash('Order session expired.', 'error')
        return redirect(url_for('index'))
    order_data = session['pending_online_order']
    try:
        trx_id = request.form['trx_id']
        payment_gateway = request.form['payment_gateway']
        if not trx_id:
             flash('Transaction ID required.', 'error')
             return redirect(url_for('enter_transaction_id', payment_gateway=payment_gateway))

        db = get_db()
        db.execute(
            '''INSERT INTO orders (user_id, customer_name, customer_email, customer_address, customer_phone, 
               product_id, product_name, quantity, size, grand_total, payment_method, trx_id, status) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending')''',
            (order_data['user_id'], order_data['name'], order_data['email'], order_data['address'], 
             order_data['phone'], order_data['product_id'], order_data['product_name'], 
             order_data['quantity'], order_data['size'], order_data['grand_total'], 
             payment_gateway, trx_id) # পেমেন্ট মেথড হিসেবে Gateway নাম সেভ হবে
        )
        db.commit()
        send_order_email_to_admin(order_data, trx_id=trx_id) # type: ignore
        session.pop('pending_online_order', None)
        flash('Order submitted, pending verification.', 'success')
        return redirect(url_for('index'))
    except Exception as e:
        print(f"Error in submit_transaction_id POST: {e}")
        flash('Error submitting order. Contact support.', 'error')
        return redirect(url_for('index'))

@app.route('/order_confirmation')
@login_required
def order_confirmation():
    return render_template('order_confirmation.html')

@app.route('/my_orders')
@login_required
def my_orders():
    user_id = session['user_id']
    db = get_db()
    pending_orders = db.execute("SELECT * FROM orders WHERE user_id = ? AND status = 'Pending' ORDER BY created_at DESC", (user_id,)).fetchall()
    other_orders = db.execute("SELECT * FROM orders WHERE user_id = ? AND status != 'Pending' ORDER BY created_at DESC", (user_id,)).fetchall()
    return render_template('my_orders.html', pending_orders=pending_orders, other_orders=other_orders)


# --- ১১. প্রোফাইল এবং অ্যাড্রেস ম্যানেজমেন্ট রুট ---
@app.route('/profile')
@login_required
def profile():
    user_id = session['user_id']
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    addresses = db.execute('SELECT * FROM addresses WHERE user_id = ? ORDER BY is_default DESC, id DESC', (user_id,)).fetchall()
    return render_template('profile.html', user=user, addresses=addresses)

@app.route('/profile/update', methods=['POST'])
@login_required
def update_profile():
    user_id = session['user_id']
    if request.method == 'POST':
        email = request.form['email']
        phone_number = request.form['phone_number']
        if not is_valid_email(email): flash('Invalid email.', 'error'); return redirect(url_for('profile'))
        if not is_valid_phone(phone_number): flash('Invalid phone.', 'error'); return redirect(url_for('profile'))
        db = get_db()
        existing_user = db.execute('SELECT id FROM users WHERE email = ? AND id != ?', (email, user_id)).fetchone()
        if existing_user: flash('Email already in use.', 'error'); return redirect(url_for('profile'))
        db.execute('UPDATE users SET email = ?, phone_number = ? WHERE id = ?', (email, phone_number, user_id))
        db.commit()
        flash('Profile updated!', 'success')
    return redirect(url_for('profile'))

@app.route('/profile/update_password', methods=['POST'])
@login_required
def update_password():
    user_id = session['user_id']
    if request.method == 'POST':
        current_password = request.form['current_password']
        new_password = request.form['new_password']
        db = get_db()
        user = db.execute('SELECT password_hash FROM users WHERE id = ?', (user_id,)).fetchone()
        if not user or not check_password_hash(user['password_hash'], current_password):
            flash('Incorrect current password.', 'error'); return redirect(url_for('profile'))
        if not is_strong_password(new_password):
            flash('New password too short.', 'error'); return redirect(url_for('profile'))
        new_password_hash = generate_password_hash(new_password)
        db.execute('UPDATE users SET password_hash = ? WHERE id = ?', (new_password_hash, user_id))
        db.commit()
        flash('Password updated!', 'success')
    return redirect(url_for('profile'))

@app.route('/profile/add_address', methods=['POST'])
@login_required
def add_address():
    user_id = session['user_id']
    if request.method == 'POST':
        label = request.form['label']
        recipient_name = request.form['recipient_name']
        full_address = request.form['full_address']
        phone = request.form['phone']
        if not label or not recipient_name or not full_address or not phone:
            flash('All address fields required.', 'error'); return redirect(url_for('profile'))
        db = get_db()
        db.execute('INSERT INTO addresses (user_id, label, recipient_name, full_address, phone) VALUES (?, ?, ?, ?, ?)',
                   (user_id, label, recipient_name, full_address, phone))
        db.commit()
        flash('Address added!', 'success')
    return redirect(url_for('profile'))

@app.route('/profile/delete_address/<int:address_id>', methods=['POST'])
@login_required
def delete_address(address_id):
    user_id = session['user_id']
    db = get_db()
    db.execute('DELETE FROM addresses WHERE id = ? AND user_id = ?', (address_id, user_id))
    db.commit()
    flash('Address deleted.', 'success')
    return redirect(url_for('profile'))


# --- ১২. অ্যাডমিন রুট ---
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        email_or_username = request.form['email_or_username']
        password = request.form['password']
        db = get_db()
        error = None
        user = db.execute('SELECT * FROM users WHERE (email = ? OR username = ?) AND is_admin = 1', (email_or_username, email_or_username)).fetchone()
        if user is None: error = 'Invalid credentials or not an admin.'
        elif not check_password_hash(user['password_hash'], password): error = 'Invalid credentials.'
        if error is None:
            session.clear(); session['user_id'] = user['id']; session['username'] = user['username']; session['is_admin'] = user['is_admin']
            flash('Admin login successful.', 'success'); return redirect(url_for('admin_dashboard'))
        flash(error, 'error')
    return render_template('admin_login.html')

@app.route('/admin')
@app.route('/admin_dashboard')
@admin_required
def admin_dashboard():
    db = get_db()
    products = db.execute('SELECT * FROM products ORDER BY id DESC').fetchall()
    all_orders = db.execute("SELECT * FROM orders ORDER BY CASE status WHEN 'Pending' THEN 0 ELSE 1 END, created_at DESC").fetchall()
    return render_template('admin_dashboard.html', products=products, all_orders=all_orders)

@app.route('/admin/add', methods=['GET', 'POST'])
@admin_required
def admin_add_product():
    if request.method == 'POST':
        # Collect form data
        name = request.form['name']
        price = float(request.form['price'])
        description = request.form['description']
        category = request.form['category']
        stock = int(request.form['stock'])
        sizes_available = request.form.get('sizes_available', '').strip().upper() # Get sizes, remove spaces, make uppercase

        # Image handling (file priority)
        file = request.files.get('image_file')
        image_url = request.form.get('image_url', '').strip()
        final_image_path = ""
        if file and file.filename != '':
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            final_image_path = f"uploads/{filename}"
        elif image_url:
            final_image_path = image_url
        else:
            flash('Provide image file or URL.', 'error')
            return redirect(request.url)

        if not name or not price or not category or not stock:
            flash('Required fields missing.', 'error')
        else:
            db = get_db()
            db.execute(
                # Add sizes_available to INSERT
                'INSERT INTO products (name, price, image_url, description, category, stock, sizes_available) VALUES (?, ?, ?, ?, ?, ?, ?)',
                (name, price, final_image_path, description, category, stock, sizes_available)
            )
            db.commit()
            flash('Product added successfully.', 'success')
            return redirect(url_for('admin_dashboard'))

    return render_template('admin_add_product.html')

@app.route('/admin/edit/<int:product_id>', methods=['GET', 'POST'])
@admin_required
def admin_edit_product(product_id):
    db = get_db()
    product = db.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    if product is None: abort(404)

    if request.method == 'POST':
        # Collect form data
        name = request.form['name']
        price = float(request.form['price'])
        description = request.form['description']
        category = request.form['category']
        stock = int(request.form['stock'])
        sizes_available = request.form.get('sizes_available', '').strip().upper() # Get updated sizes

        # Image handling (file priority)
        old_image_path = request.form['old_image_url']
        file = request.files.get('image_file')
        image_url = request.form.get('image_url', '').strip()
        final_image_path = old_image_path
        if file and file.filename != '':
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            final_image_path = f"uploads/{filename}"
        elif image_url and image_url != old_image_path:
            final_image_path = image_url
        elif not image_url and old_image_path.startswith('uploads/'):
            final_image_path = old_image_path
        elif not image_url and old_image_path.startswith('http'):
            final_image_path = "" # Clear if URL removed

        if not name or not price or not category or not stock:
            flash('Required fields missing.', 'error')
        else:
            db.execute(
                # Add sizes_available to UPDATE
                '''UPDATE products SET name = ?, price = ?, image_url = ?, description = ?,
                   category = ?, stock = ?, sizes_available = ? WHERE id = ?''',
                (name, price, final_image_path, description, category, stock, sizes_available, product_id)
            )
            db.commit()
            flash('Product updated.', 'success')
            return redirect(url_for('admin_dashboard'))

    return render_template('admin_edit_product.html', product=product)

@app.route('/admin/delete/<int:product_id>', methods=['POST'])
@admin_required
def admin_delete_product(product_id):
    db = get_db()
    # Check if image is local before deleting
    product = db.execute('SELECT image_url FROM products WHERE id = ?', (product_id,)).fetchone()
    if product and product['image_url'] and product['image_url'].startswith('uploads/'):
        try: os.remove(os.path.join(app.static_folder, product['image_url']))
        except OSError as e: print(f"Error deleting image file: {e}") # Log error but continue
            
    db.execute('DELETE FROM products WHERE id = ?', (product_id,))
    db.execute('DELETE FROM cart WHERE product_id = ?', (product_id,)) # Also remove from carts
    db.execute('DELETE FROM orders WHERE product_id = ?', (product_id,)) # Also remove from orders? Maybe not?
    db.commit()
    flash('Product deleted.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/confirm_order/<int:order_id>', methods=['POST'])
@admin_required
def admin_confirm_order(order_id):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id = ? AND status = 'Pending'", (order_id,)).fetchone()
    if order:
        db.execute("UPDATE orders SET status = 'Confirmed' WHERE id = ?", (order_id,))
        db.commit()
        try:
            customer_email = order['customer_email']
            if customer_email:
                msg_body = f"Hello {order['customer_name']},\n\nYour order #{order_id} for '{order['product_name']}' has been confirmed!\nPayment (TrxID: {order['trx_id']}) verified.\n\nThank you!"
                msg = Message(subject="Your Zyrae Order is Confirmed!", body=msg_body, recipients=[customer_email])
                mail.send(msg)
                flash(f"Order #{order_id} confirmed. Email sent.", 'success')
        except Exception as e:
            print(f"Error sending confirmation email: {e}")
            flash(f"Order #{order_id} confirmed, but failed to send email.", 'warning')
    else: flash('Order not found or already confirmed.', 'error')
    return redirect(url_for('admin_dashboard'))


# --- ১৩. কনটেক্সট প্রসেসর ---
@app.context_processor
def inject_counts():
    cart_count = 0; user_pending_order_count = 0; admin_total_pending_count = 0
    db = get_db()
    if 'user_id' in session:
        user_id = session['user_id']
        count_result = db.execute('SELECT SUM(quantity) as total FROM cart WHERE user_id = ?', (user_id,)).fetchone()
        if count_result and count_result['total']: cart_count = count_result['total']
        user_pending_result = db.execute("SELECT COUNT(id) as pending_total FROM orders WHERE user_id = ? AND status = 'Pending'", (user_id,)).fetchone()
        if user_pending_result and user_pending_result['pending_total']: user_pending_order_count = user_pending_result['pending_total']
    if session.get('is_admin'):
        admin_pending_result = db.execute("SELECT COUNT(id) as total_pending FROM orders WHERE status = 'Pending'").fetchone()
        if admin_pending_result and admin_pending_result['total_pending']: admin_total_pending_count = admin_pending_result['total_pending']
    return dict(cart_count=cart_count, pending_order_count=user_pending_order_count, admin_pending_count=admin_total_pending_count)

# --- ১৪. সার্ভার রান ---
# if __name__ == '__main__':
#     app.run(debug=True) # debug=True শুধু ডেভেলপমেন্টের জন্য
# python -m flask run কমান্ডটি ব্যবহার করাই ভালো