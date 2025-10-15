from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import pandas as pd
import os
from functools import wraps
import re  # for phone number validation

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this-in-production'

# File paths
USERS_FILE = 'users.xlsx'
INTERNS_FILE = 'interns.xlsx'

# Initialize Excel files
def init_excel_files():
    if not os.path.exists(USERS_FILE):
        users_df = pd.DataFrame(columns=['id', 'username', 'email', 'password_hash', 'created_at'])
        users_df.to_excel(USERS_FILE, index=False)
    if not os.path.exists(INTERNS_FILE):
        interns_df = pd.DataFrame(columns=[
            'id', 'name', 'email', 'department', 'start_date', 'end_date', 
            'status', 'skills', 'mentor', 'phone', 'university', 'created_at'
        ])
        interns_df.to_excel(INTERNS_FILE, index=False)

# Helper functions
def read_excel_safe(file_path):
    try:
        return pd.read_excel(file_path)
    except:
        return pd.DataFrame()

def get_next_id(df):
    if df.empty or 'id' not in df.columns:
        return 1
    return int(df['id'].max()) + 1 if not df['id'].empty else 1

# Authentication decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# -------------------- ROUTES --------------------

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        users_df = read_excel_safe(USERS_FILE)
        if not users_df.empty:
            user = users_df[users_df['email'] == email]
            if not user.empty and check_password_hash(user.iloc[0]['password_hash'], password):
                session['user_id'] = int(user.iloc[0]['id'])
                session['username'] = user.iloc[0]['username']
                flash('Login successful!', 'success')
                return redirect(url_for('dashboard'))
        flash('Invalid email or password', 'error')
    return render_template('login.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        if len(password) < 6:
            flash('Password must be at least 6 characters long', 'error')
            return render_template('signup.html')
        users_df = read_excel_safe(USERS_FILE)
        if not users_df.empty and ((users_df['username'] == username) | (users_df['email'] == email)).any():
            flash('Username or email already exists', 'error')
            return render_template('signup.html')
        new_id = get_next_id(users_df)
        password_hash = generate_password_hash(password)
        new_user = pd.DataFrame({
            'id': [new_id],
            'username': [username],
            'email': [email],
            'password_hash': [password_hash],
            'created_at': [datetime.now().strftime('%Y-%m-%d %H:%M:%S')]
        })
        users_df = pd.concat([users_df, new_user], ignore_index=True)
        users_df.to_excel(USERS_FILE, index=False)
        flash('Account created successfully! Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('signup.html')

# -------------------- Forgot Password --------------------
@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form['email']
        users_df = read_excel_safe(USERS_FILE)
        if not users_df.empty:
            user = users_df[users_df['email'] == email]
            if not user.empty:
                # For demo: just show flash message
                flash('Password reset link sent to your email (demo)', 'info')
                return redirect(url_for('login'))
        flash('Email not found', 'error')
    return render_template('forgot_password.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out', 'info')
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    interns_df = read_excel_safe(INTERNS_FILE)
    stats = {'total': 0, 'active': 0, 'completed': 0, 'departments': {}}
    recent_interns = []
    if not interns_df.empty:
        stats['total'] = len(interns_df)
        stats['active'] = len(interns_df[interns_df['status'] == 'Active']) if 'status' in interns_df.columns else 0
        stats['completed'] = len(interns_df[interns_df['status'] == 'Completed']) if 'status' in interns_df.columns else 0
        stats['departments'] = interns_df['department'].value_counts().to_dict() if 'department' in interns_df.columns else {}
        recent_interns = interns_df.tail(5).to_dict('records')
    return render_template('dashboard.html', stats=stats, recent_interns=recent_interns)

# -------------------- Interns CRUD --------------------
@app.route('/interns')
@login_required
def interns_list():
    interns_df = read_excel_safe(INTERNS_FILE)
    interns = []
    if not interns_df.empty:
        q = request.args.get('q', '').strip().lower()
        status_filter = request.args.get('status', '').strip()
        filtered_df = interns_df
        if q:
            mask = (
                interns_df['name'].astype(str).str.lower().str.contains(q) |
                interns_df['email'].astype(str).str.lower().str.contains(q) |
                interns_df['department'].astype(str).str.lower().str.contains(q)
            )
            filtered_df = filtered_df[mask]
        if status_filter:
            filtered_df = filtered_df[filtered_df['status'] == status_filter]
        interns = filtered_df.to_dict('records')
    return render_template('interns_list.html', interns=interns)

@app.route('/add_intern', methods=['GET', 'POST'])
@login_required
def add_intern():
    if request.method == 'POST':
        data = request.form
        phone = data.get('phone', '').strip()
        if not re.fullmatch(r'\d{10}', phone):
            flash('Phone number must be exactly 10 digits', 'error')
            return render_template('add_intern.html', data=data)

        interns_df = read_excel_safe(INTERNS_FILE)
        if not interns_df.empty and (interns_df['email'] == data['email']).any():
            flash('Intern with this email already exists', 'error')
            return render_template('add_intern.html', data=data)

        new_id = get_next_id(interns_df)
        new_intern = pd.DataFrame({
            'id': [new_id],
            'name': [data['name']],
            'email': [data['email']],
            'department': [data['department']],
            'start_date': [data['start_date']],
            'end_date': [data.get('end_date', '')],
            'status': [data.get('status', 'Active')],
            'skills': [data.get('skills', '')],
            'mentor': [data.get('mentor', '')],
            'phone': [phone],
            'university': [data.get('university', '')],
            'created_at': [datetime.now().strftime('%Y-%m-%d %H:%M:%S')]
        })
        interns_df = pd.concat([interns_df, new_intern], ignore_index=True)
        interns_df.to_excel(INTERNS_FILE, index=False)
        flash('Intern added successfully!', 'success')
        return redirect(url_for('interns_list'))
    return render_template('add_intern.html')

@app.route('/edit_intern/<int:intern_id>', methods=['GET', 'POST'])
@login_required
def edit_intern(intern_id):
    interns_df = read_excel_safe(INTERNS_FILE)
    if interns_df.empty or intern_id not in interns_df['id'].values:
        flash('Intern not found', 'error')
        return redirect(url_for('interns_list'))
    if request.method == 'POST':
        data = request.form
        phone = data.get('phone', '').strip()
        if not re.fullmatch(r'\d{10}', phone):
            flash('Phone number must be exactly 10 digits', 'error')
            return render_template('edit_intern.html', intern=data)

        idx = interns_df[interns_df['id'] == intern_id].index[0]
        interns_df.loc[idx, ['name','email','department','start_date','end_date','status','skills','mentor','phone','university']] = [
            data['name'], data['email'], data['department'], data['start_date'], data.get('end_date',''),
            data.get('status','Active'), data.get('skills',''), data.get('mentor',''), phone, data.get('university','')
        ]
        interns_df.to_excel(INTERNS_FILE, index=False)
        flash('Intern updated successfully!', 'success')
        return redirect(url_for('interns_list'))
    intern = interns_df[interns_df['id'] == intern_id].iloc[0].to_dict()
    return render_template('edit_intern.html', intern=intern)

@app.route('/delete_intern/<int:intern_id>')
@login_required
def delete_intern(intern_id):
    interns_df = read_excel_safe(INTERNS_FILE)
    if not interns_df.empty and intern_id in interns_df['id'].values:
        interns_df = interns_df[interns_df['id'] != intern_id]
        interns_df.to_excel(INTERNS_FILE, index=False)
        flash('Intern deleted successfully!', 'success')
    else:
        flash('Intern not found', 'error')
    return redirect(url_for('interns_list'))

# -------------------- API Stats --------------------
@app.route('/api/stats')
@login_required
def api_stats():
    interns_df = read_excel_safe(INTERNS_FILE)
    if interns_df.empty:
        return jsonify({'total': 0, 'active': 0, 'completed': 0, 'departments': []})
    stats = {
        'total': len(interns_df),
        'active': len(interns_df[interns_df['status'] == 'Active']) if 'status' in interns_df.columns else 0,
        'completed': len(interns_df[interns_df['status'] == 'Completed']) if 'status' in interns_df.columns else 0,
        'departments': interns_df['department'].value_counts().to_dict() if 'department' in interns_df.columns else {}
    }
    return jsonify(stats)

if __name__ == '__main__':
    init_excel_files()
    app.run(host="0.0.0.0", port=5000, debug=True)
