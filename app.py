from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
from functools import wraps
from supabase import create_client, Client
# WARNING: Storing passwords in plain text is HIGHLY INSECURE. 
from datetime import datetime, date, timedelta
from config import Config
import uuid
import json

app = Flask(__name__)
app.config.from_object(Config)
app.secret_key = app.config['SECRET_KEY']

@app.context_processor
def inject_now():
    return {'now': datetime.utcnow}

# Supabase client
supabase: Client = create_client(app.config['SUPABASE_URL'], app.config['SUPABASE_KEY'])

# ─── Auth Helpers ────────────────────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('role') != 'admin':
            flash('Admin access required.', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated

def get_current_user():
    if 'user_id' in session:
        return {'id': session['user_id'], 'username': session['username'], 'role': session['role'], 'email': session.get('email','')}
    return None

# ─── Bill Number Generator ────────────────────────────────────────────────────
def generate_bill_number():
    prefix = "MMS"
    # Select all bill numbers
    res = supabase.table('bills').select('bill_number').like('bill_number', f'{prefix}%').execute()
    
    max_seq = 0
    if res.data:
        for row in res.data:
            num_part = row['bill_number'].replace(prefix, "")
            # Only consider numbers that are 3-4 digits long (simple sequence)
            # This ignores the long date-based numbers like 202605110001
            if num_part.isdigit() and len(num_part) <= 4:
                max_seq = max(max_seq, int(num_part))
    
    next_seq = max_seq + 1
    return f"{prefix}{next_seq:03d}"

# ─── Number to Words ──────────────────────────────────────────────────────────
def number_to_words(n):
    try:
        from num2words import num2words
        parts = str(round(n, 2)).split('.')
        rupees = int(parts[0])
        paise = int(parts[1]) if len(parts) > 1 else 0
        result = num2words(rupees, lang='en_IN').title() + ' Rupees'
        if paise > 0:
            result += ' And ' + num2words(paise, lang='en_IN').title() + ' Paise'
        return result + ' Only'
    except:
        return f"Rupees {n:.2f} Only"

# ─── LOGIN / LOGOUT ───────────────────────────────────────────────────────────
@app.route('/', methods=['GET', 'POST'])
@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        identifier = request.form.get('identifier', '').strip()
        password = request.form.get('password', '').strip()
        try:
            user_data = None

            # Try by username first
            res = supabase.table('users').select('*').eq('username', identifier).execute()
            print(f"\n[LOGIN DEBUG] username query result: {res.data}")

            if res.data:
                user_data = res.data[0]

            # If not found by username, try by email
            if not user_data:
                res = supabase.table('users').select('*').eq('email', identifier).execute()
                print(f"[LOGIN DEBUG] email query result: {res.data}")
                if res.data:
                    user_data = res.data[0]

            if user_data:
                print(f"[LOGIN DEBUG] Found user: {user_data.get('username')}, is_active: {user_data.get('is_active')}")
                # Direct string comparison
                pass_ok = (user_data['password_hash'] == password)
                print(f"[LOGIN DEBUG] Password check: {pass_ok}")
            else:
                print(f"[LOGIN DEBUG] No user found for identifier: '{identifier}'")

            # Validate password and active status
            if user_data and user_data.get('is_active') and user_data['password_hash'] == password:
                session['user_id'] = user_data['id']
                session['username'] = user_data['username']
                session['role'] = user_data['role']
                session['email'] = user_data['email']
                return redirect(url_for('dashboard'))
            else:
                flash('Invalid credentials. Please try again.', 'error')
        except Exception as e:
            print(f"[LOGIN ERROR] {str(e)}")
            flash(f'Login error: {str(e)}', 'error')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ─── DEBUG ROUTE (remove after login works) ──────────────────────────────────
@app.route('/debug-login')
def debug_login():
    """Shows DB users and tests connection. Remove after debugging."""
    try:
        res = supabase.table('users').select('id,username,email,role,is_active,password_hash').execute()
        rows = res.data or []
        output = "<h2>DB Users Found: {}</h2>".format(len(rows))
        for u in rows:
            ph = u.get('password_hash','')
            is_placeholder = 'placeholder' in ph
            output += f"""
            <div style='border:1px solid #ccc;margin:10px;padding:10px;border-radius:8px;'>
              <b>Username:</b> {u.get('username')}<br>
              <b>Email:</b> {u.get('email')}<br>
              <b>Role:</b> {u.get('role')}<br>
              <b>Active:</b> {u.get('is_active')}<br>
              <b>Hash starts with:</b> {ph[:30]}...<br>
              <b style='color:{"red" if is_placeholder else "green"}'>
                {'⚠️ PLACEHOLDER HASH - needs reset!' if is_placeholder else '✅ Real hash - password was set'}
              </b>
            </div>"""
        output += "<br><a href='/setup'>→ Go to Setup page to reset password</a>"
        output += "&nbsp;&nbsp;<a href='/login'>→ Go to Login</a>"
        return output
    except Exception as e:
        return f"<b>Supabase Error:</b> {str(e)}<br><br>Check your .env SUPABASE_URL and SUPABASE_KEY"


# ─── DASHBOARD ────────────────────────────────────────────────────────────────
@app.route('/dashboard')
@login_required
def dashboard():
    user = get_current_user()
    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)

    try:
        all_bills = supabase.table('bills').select('id,bill_date,subtotal,amount_due,cash_paid').eq('status','active').execute().data or []
        total_bills = len(all_bills)
        total_amount = sum(b.get('subtotal', 0) or 0 for b in all_bills)
        week_bills = [b for b in all_bills if b['bill_date'] >= str(week_start)]
        week_count = len(week_bills)
        week_amount = sum(b.get('subtotal', 0) or 0 for b in week_bills)
        month_bills = [b for b in all_bills if b['bill_date'] >= str(month_start)]
        month_count = len(month_bills)
        month_amount = sum(b.get('subtotal', 0) or 0 for b in month_bills)
        recent = supabase.table('bills').select('*').eq('status','active').order('created_at', desc=True).limit(8).execute().data or []
    except Exception as e:
        total_bills = week_count = month_count = 0
        total_amount = week_amount = month_amount = 0
        recent = []

    stats = {
        'total_bills': total_bills, 'total_amount': total_amount,
        'week_count': week_count, 'week_amount': week_amount,
        'month_count': month_count, 'month_amount': month_amount,
    }
    return render_template('dashboard.html', user=user, stats=stats, recent=recent)

# ─── BILLING ──────────────────────────────────────────────────────────────────
@app.route('/billing')
@login_required
def billing():
    user = get_current_user()
    products = supabase.table('products').select('*').eq('is_active', True).order('category').order('name').execute().data or []
    vegetables = [p for p in products if p['category'] == 'vegetable']
    flowers = [p for p in products if p['category'] == 'flower']
    bill_number = generate_bill_number()
    today_str = date.today().strftime('%Y-%m-%d')
    return render_template('billing.html', user=user, vegetables=vegetables, flowers=flowers,
                           bill_number=bill_number, today=today_str)

@app.route('/billing/save', methods=['POST'])
@login_required
def save_bill():
    try:
        data = request.get_json()
        bill_number = generate_bill_number()
        subtotal = float(data.get('subtotal', 0))
        old_balance = float(data.get('old_balance', 0))
        cash_paid = float(data.get('cash_paid', 0))
        amount_due = subtotal + old_balance - cash_paid
        total_words = number_to_words(amount_due if amount_due > 0 else subtotal)

        bill_res = supabase.table('bills').insert({
            'bill_number': bill_number,
            'customer_name': data['customer_name'],
            'customer_phone': data['customer_phone'],
            'bill_date': data.get('bill_date', str(date.today())),
            'subtotal': subtotal,
            'old_balance': old_balance,
            'cash_paid': cash_paid,
            'amount_due': amount_due,
            'total_words': total_words,
            'notes': data.get('notes', ''),
            'created_by': session['user_id']
        }).execute()

        bill_id = bill_res.data[0]['id']

        for item in data.get('items', []):
            supabase.table('bill_items').insert({
                'bill_id': bill_id,
                'product_id': item.get('product_id'),
                'product_name': item['name'],
                'category': item['category'],
                'qty': float(item['qty']),
                'rate': float(item['rate']),
                'total': float(item['total'])
            }).execute()

        for lug in data.get('luggage', []):
            supabase.table('bill_luggage').insert({
                'bill_id': bill_id,
                'description': lug['description'],
                'qty': float(lug['qty']),
                'rate': float(lug['rate']),
                'total': float(lug['total'])
            }).execute()

        # ── Upsert customer record ─────────────────────────────────────
        cust_phone = data['customer_phone']
        cust_name  = data['customer_name']
        existing   = supabase.table('customers').select('*').eq('phone', cust_phone).execute().data
        customer_id = None
        if existing:
            cust = existing[0]
            customer_id = cust['id']
            new_outstanding = round(float(cust.get('outstanding_balance') or 0) - old_balance + amount_due, 2)
            new_outstanding = max(new_outstanding, 0)
            supabase.table('customers').update({
                'name': cust_name,
                'outstanding_balance': new_outstanding,
                'total_billed': round(float(cust.get('total_billed') or 0) + subtotal, 2),
                'total_paid':   round(float(cust.get('total_paid')   or 0) + cash_paid, 2),
                'bill_count':   (cust.get('bill_count') or 0) + 1,
                'updated_at': datetime.utcnow().isoformat()
            }).eq('id', customer_id).execute()
        else:
            new_cust = supabase.table('customers').insert({
                'name': cust_name,
                'phone': cust_phone,
                'outstanding_balance': round(amount_due, 2),
                'total_billed': round(subtotal, 2),
                'total_paid':   round(cash_paid, 2),
                'bill_count': 1
            }).execute()
            customer_id = new_cust.data[0]['id']

        # Link bill to customer
        supabase.table('bills').update({'customer_id': customer_id}).eq('id', bill_id).execute()
        # ─────────────────────────────────────────────────────────────────

        return jsonify({'success': True, 'bill_id': bill_id, 'bill_number': bill_number,
                        'customer_phone': data['customer_phone'], 'amount_due': amount_due})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/billing/<bill_id>/view')
@login_required
def view_bill(bill_id):
    user = get_current_user()
    bill = supabase.table('bills').select('*').eq('id', bill_id).single().execute().data
    items = supabase.table('bill_items').select('*').eq('bill_id', bill_id).execute().data or []
    luggage = supabase.table('bill_luggage').select('*').eq('bill_id', bill_id).execute().data or []
    return render_template('view_bill.html', user=user, bill=bill, items=items, luggage=luggage)

# ─── CUSTOMER ROUTES ──────────────────────────────────────────────────────────
@app.route('/customers')
@login_required
def customers_page():
    user = get_current_user()
    custs = supabase.table('customers').select('*').eq('is_active', True).order('name').execute().data or []
    return render_template('customers.html', user=user, customers=custs)

@app.route('/customers/list')
@login_required
def customers_list():
    """Returns all active customers as JSON for the billing autocomplete."""
    custs = supabase.table('customers').select('id,name,phone,outstanding_balance').eq('is_active', True).order('name').execute().data or []
    return jsonify(custs)

@app.route('/customers/lookup')
@login_required
def customer_lookup():
    """Look up a single customer by phone — used to auto-fill old balance."""
    phone = request.args.get('phone', '').strip()
    if not phone:
        return jsonify({'found': False})
    res = supabase.table('customers').select('*').eq('phone', phone).execute().data
    if res:
        c = res[0]
        return jsonify({'found': True, 'id': c['id'], 'name': c['name'],
                        'phone': c['phone'], 'outstanding_balance': c.get('outstanding_balance', 0)})
    return jsonify({'found': False})

@app.route('/customers/<cid>/edit', methods=['POST'])
@login_required
def edit_customer(cid):
    try:
        data = request.get_json()
        supabase.table('customers').update({
            'name': data['name'],
            'outstanding_balance': float(data.get('outstanding_balance', 0)),
            'updated_at': datetime.utcnow().isoformat()
        }).eq('id', cid).execute()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/customers/<cid>/toggle', methods=['POST'])
@login_required
def toggle_customer(cid):
    try:
        c = supabase.table('customers').select('is_active').eq('id', cid).single().execute().data
        supabase.table('customers').update({'is_active': not c['is_active']}).eq('id', cid).execute()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ─── HISTORY ──────────────────────────────────────────────────────────────────
@app.route('/history')
@login_required
def history():
    user = get_current_user()
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    search = request.args.get('search', '')
    try:
        q = supabase.table('bills').select('*').eq('status','active').order('created_at', desc=True)
        if date_from:
            q = q.gte('bill_date', date_from)
        if date_to:
            q = q.lte('bill_date', date_to)
        bills = q.execute().data or []
        if search:
            s = search.lower()
            bills = [b for b in bills if s in b.get('customer_name','').lower() or s in b.get('customer_phone','')]
    except Exception as e:
        bills = []
        flash(str(e), 'error')
    return render_template('history.html', user=user, bills=bills,
                           date_from=date_from, date_to=date_to, search=search)

@app.route('/history/<bill_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_bill(bill_id):
    user = get_current_user()
    bill = supabase.table('bills').select('*').eq('id', bill_id).single().execute().data
    items = supabase.table('bill_items').select('*').eq('bill_id', bill_id).execute().data or []
    luggage = supabase.table('bill_luggage').select('*').eq('bill_id', bill_id).execute().data or []
    products = supabase.table('products').select('*').eq('is_active', True).order('category').order('name').execute().data or []
    vegetables = [p for p in products if p['category'] == 'vegetable']
    flowers = [p for p in products if p['category'] == 'flower']
    if request.method == 'POST':
        try:
            data = request.get_json()
            subtotal = float(data.get('subtotal', 0))
            old_balance = float(data.get('old_balance', 0))
            cash_paid = float(data.get('cash_paid', 0))
            amount_due = subtotal + old_balance - cash_paid
            total_words = number_to_words(amount_due if amount_due > 0 else subtotal)
            supabase.table('bills').update({
                'customer_name': data['customer_name'],
                'customer_phone': data['customer_phone'],
                'bill_date': data.get('bill_date'),
                'subtotal': subtotal, 'old_balance': old_balance,
                'cash_paid': cash_paid, 'amount_due': amount_due,
                'total_words': total_words, 'notes': data.get('notes',''),
                'updated_at': datetime.utcnow().isoformat()
            }).eq('id', bill_id).execute()
            supabase.table('bill_items').delete().eq('bill_id', bill_id).execute()
            supabase.table('bill_luggage').delete().eq('bill_id', bill_id).execute()
            for item in data.get('items', []):
                supabase.table('bill_items').insert({
                    'bill_id': bill_id, 'product_id': item.get('product_id'),
                    'product_name': item['name'], 'category': item['category'],
                    'qty': float(item['qty']), 'rate': float(item['rate']), 'total': float(item['total'])
                }).execute()
            for lug in data.get('luggage', []):
                supabase.table('bill_luggage').insert({
                    'bill_id': bill_id, 'description': lug['description'],
                    'qty': float(lug['qty']), 'rate': float(lug['rate']), 'total': float(lug['total'])
                }).execute()
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)}), 500
    return render_template('edit_bill.html', user=user, bill=bill, items=items, luggage=luggage,
                           vegetables=vegetables, flowers=flowers)

@app.route('/history/<bill_id>/delete', methods=['POST'])
@login_required
def delete_bill(bill_id):
    try:
        # 1. Fetch the bill details first
        bill_res = supabase.table('bills').select('*').eq('id', bill_id).execute()
        if not bill_res.data:
            flash('Bill not found.', 'error')
            return redirect(url_for('history'))
        
        bill = bill_res.data[0]
        customer_id = bill.get('customer_id')
        
        # 2. If it was an active bill and linked to a customer, revert the totals
        if bill.get('status') == 'active' and customer_id:
            cust_res = supabase.table('customers').select('*').eq('id', customer_id).execute()
            if cust_res.data:
                cust = cust_res.data[0]
                
                # Subtract bill values from customer totals
                new_billed = max(0, round(float(cust.get('total_billed') or 0) - float(bill.get('subtotal') or 0), 2))
                new_paid = max(0, round(float(cust.get('total_paid') or 0) - float(bill.get('cash_paid') or 0), 2))
                new_count = max(0, (cust.get('bill_count') or 0) - 1)
                
                bill_net_impact = float(bill.get('subtotal') or 0) - float(bill.get('cash_paid') or 0)
                new_outstanding = round(float(cust.get('outstanding_balance') or 0) - bill_net_impact, 2)
                new_outstanding = max(0, new_outstanding)

                supabase.table('customers').update({
                    'total_billed': new_billed,
                    'total_paid': new_paid,
                    'bill_count': new_count,
                    'outstanding_balance': new_outstanding,
                    'updated_at': datetime.utcnow().isoformat()
                }).eq('id', customer_id).execute()

        # 3. Move to bin (change status to 'deleted')
        supabase.table('bills').update({'status': 'deleted'}).eq('id', bill_id).execute()
        
        flash('Bill moved to Recycle Bin.', 'success')
    except Exception as e:
        flash(f'Error moving bill to bin: {str(e)}', 'error')
        
    return redirect(url_for('history'))

@app.route('/bin')
@login_required
def bin_page():
    user = get_current_user()
    try:
        bills = supabase.table('bills').select('*').eq('status', 'deleted').order('updated_at', desc=True).execute().data or []
    except:
        bills = []
    return render_template('bin.html', user=user, bills=bills)

@app.route('/bin/<bill_id>/restore', methods=['POST'])
@login_required
def restore_bill(bill_id):
    try:
        # 1. Fetch the bill
        bill_res = supabase.table('bills').select('*').eq('id', bill_id).execute()
        if not bill_res.data:
            flash('Bill not found.', 'error')
            return redirect(url_for('bin_page'))
        
        bill = bill_res.data[0]
        customer_id = bill.get('customer_id')
        
        # 2. Re-apply totals to customer
        if customer_id:
            cust_res = supabase.table('customers').select('*').eq('id', customer_id).execute()
            if cust_res.data:
                cust = cust_res.data[0]
                
                new_billed = round(float(cust.get('total_billed') or 0) + float(bill.get('subtotal') or 0), 2)
                new_paid = round(float(cust.get('total_paid') or 0) + float(bill.get('cash_paid') or 0), 2)
                new_count = (cust.get('bill_count') or 0) + 1
                
                bill_net_impact = float(bill.get('subtotal') or 0) - float(bill.get('cash_paid') or 0)
                new_outstanding = round(float(cust.get('outstanding_balance') or 0) + bill_net_impact, 2)
                new_outstanding = max(0, new_outstanding)

                supabase.table('customers').update({
                    'total_billed': new_billed,
                    'total_paid': new_paid,
                    'bill_count': new_count,
                    'outstanding_balance': new_outstanding,
                    'updated_at': datetime.utcnow().isoformat()
                }).eq('id', customer_id).execute()

        # 3. Restore status to 'active'
        supabase.table('bills').update({'status': 'active'}).eq('id', bill_id).execute()
        
        flash('Bill restored successfully.', 'success')
    except Exception as e:
        flash(f'Error restoring bill: {str(e)}', 'error')
        
    return redirect(url_for('bin_page'))

@app.route('/bin/<bill_id>/permanent-delete', methods=['POST'])
@login_required
def permanent_delete_bill(bill_id):
    try:
        supabase.table('bills').delete().eq('id', bill_id).execute()
        flash('Bill permanently deleted.', 'success')
    except Exception as e:
        flash(f'Error: {str(e)}', 'error')
    return redirect(url_for('bin_page'))

# ─── INVENTORY ────────────────────────────────────────────────────────────────
@app.route('/inventory')
@login_required
def inventory():
    user = get_current_user()
    products = supabase.table('products').select('*').order('category').order('name').execute().data or []
    return render_template('inventory.html', user=user, products=products)

@app.route('/inventory/add', methods=['POST'])
@login_required
def add_product():
    try:
        data = request.get_json()
        supabase.table('products').insert({
            'name': data['name'], 'category': data['category'],
            'default_rate': float(data.get('default_rate', 0)),
            'unit': data.get('unit', 'kg'), 'is_active': True
        }).execute()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/inventory/<pid>/update', methods=['POST'])
@login_required
def update_product(pid):
    try:
        data = request.get_json()
        supabase.table('products').update({
            'name': data['name'], 'category': data['category'],
            'default_rate': float(data.get('default_rate', 0)),
            'unit': data.get('unit', 'kg'),
            'updated_at': datetime.utcnow().isoformat()
        }).eq('id', pid).execute()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/inventory/<pid>/toggle', methods=['POST'])
@login_required
def toggle_product(pid):
    try:
        prod = supabase.table('products').select('is_active').eq('id', pid).single().execute().data
        supabase.table('products').update({'is_active': not prod['is_active']}).eq('id', pid).execute()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ─── ANALYTICS ────────────────────────────────────────────────────────────────
@app.route('/analytics')
@login_required
def analytics():
    user = get_current_user()
    return render_template('analytics.html', user=user)

@app.route('/analytics/data')
@login_required
def analytics_data():
    try:
        bills = supabase.table('bills').select('*').eq('status','active').execute().data or []
        items = supabase.table('bill_items').select('*').execute().data or []

        # Monthly revenue (last 6 months)
        monthly = {}
        for b in bills:
            m = b['bill_date'][:7]
            monthly[m] = monthly.get(m, 0) + (b.get('subtotal') or 0)
        monthly_sorted = dict(sorted(monthly.items())[-6:])

        # Top products
        prod_sales = {}
        for i in items:
            n = i['product_name']
            prod_sales[n] = prod_sales.get(n, 0) + (i.get('total') or 0)
        top_products = sorted(prod_sales.items(), key=lambda x: x[1], reverse=True)[:10]

        # Top customers
        cust = {}
        for b in bills:
            n = b['customer_name']
            cust[n] = cust.get(n, 0) + (b.get('subtotal') or 0)
        top_customers = sorted(cust.items(), key=lambda x: x[1], reverse=True)[:10]

        # Category split
        veg_total = sum(i.get('total', 0) or 0 for i in items if i['category'] == 'vegetable')
        flower_total = sum(i.get('total', 0) or 0 for i in items if i['category'] == 'flower')

        return jsonify({
            'monthly': {'labels': list(monthly_sorted.keys()), 'values': list(monthly_sorted.values())},
            'top_products': {'labels': [x[0] for x in top_products], 'values': [x[1] for x in top_products]},
            'top_customers': {'labels': [x[0] for x in top_customers], 'values': [x[1] for x in top_customers]},
            'category': {'vegetable': veg_total, 'flower': flower_total}
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ─── USER MANAGEMENT ──────────────────────────────────────────────────────────
@app.route('/users')
@admin_required
def users():
    user = get_current_user()
    all_users = supabase.table('users').select('id,username,email,role,is_active,created_at').order('created_at', desc=True).execute().data or []
    return render_template('users.html', user=user, all_users=all_users)

@app.route('/users/add', methods=['POST'])
@admin_required
def add_user():
    try:
        data = request.get_json()
        supabase.table('users').insert({
            'username': data['username'], 'email': data['email'],
            'password_hash': data['password'], 'role': data.get('role', 'user'), 'is_active': True
        }).execute()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/users/<uid>/update', methods=['POST'])
@admin_required
def update_user(uid):
    try:
        data = request.get_json()
        update_data = {'username': data['username'], 'email': data['email'],
                       'role': data.get('role', 'user'), 'updated_at': datetime.utcnow().isoformat()}
        if data.get('password'):
            update_data['password_hash'] = data['password']
        supabase.table('users').update(update_data).eq('id', uid).execute()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/users/<uid>/toggle', methods=['POST'])
@admin_required
def toggle_user(uid):
    try:
        u = supabase.table('users').select('is_active').eq('id', uid).single().execute().data
        supabase.table('users').update({'is_active': not u['is_active']}).eq('id', uid).execute()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/users/<uid>/delete', methods=['POST'])
@admin_required
def delete_user(uid):
    try:
        if uid == session['user_id']:
            return jsonify({'success': False, 'error': 'Cannot delete your own account'}), 400
        supabase.table('users').delete().eq('id', uid).execute()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/change-password', methods=['POST'])
@login_required
def change_password():
    try:
        data = request.get_json()
        u = supabase.table('users').select('password_hash').eq('id', session['user_id']).single().execute().data
        if u['password_hash'] != data['current_password']:
            return jsonify({'success': False, 'error': 'Current password is incorrect'}), 400
        supabase.table('users').update({'password_hash': data['new_password']}).eq('id', session['user_id']).execute()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ─── SETUP (Create first admin) ───────────────────────────────────────────────
@app.route('/setup', methods=['GET', 'POST'])
def setup():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        try:
            # Check if username/email already exists
            existing = supabase.table('users').select('id,username,email').execute().data or []
            usernames = [u['username'] for u in existing]
            emails = [u['email'] for u in existing]

            if username in usernames or email in emails:
                # Update existing user's password instead
                for u in existing:
                    if u['username'] == username or u['email'] == email:
                        supabase.table('users').update({
                            'password_hash': generate_password_hash(password),
                            'role': 'admin', 'is_active': True
                        }).eq('id', u['id']).execute()
                        flash('Admin password updated! Please login.', 'success')
                        return redirect(url_for('login'))
            else:
                supabase.table('users').insert({
                    'username': username, 'email': email,
                    'password_hash': password,
                    'role': 'admin', 'is_active': True
                }).execute()
                flash('Admin account created! Please login.', 'success')
                return redirect(url_for('login'))
        except Exception as e:
            flash(f'Setup error: {str(e)}', 'error')
    return render_template('setup.html')


# ─── RESET ADMIN (Emergency use) ─────────────────────────────────────────────
@app.route('/reset-admin/<username>/<password>')
def reset_admin(username, password):
    """Emergency: reset any user's password. Remove this route in production."""
    try:
        res = supabase.table('users').select('*').eq('username', username).execute()
        if res.data:
            supabase.table('users').update({
                'password_hash': password,
                'is_active': True, 'role': 'admin'
            }).eq('id', res.data[0]['id']).execute()
            return f"✅ Password reset for user '{username}'. <a href='/login'>Login now</a>"
        else:
            return f"❌ User '{username}' not found. <a href='/setup'>Go to Setup</a>"
    except Exception as e:
        return f"Error: {str(e)}"


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)

