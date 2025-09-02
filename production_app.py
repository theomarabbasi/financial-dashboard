from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

# Use environment variable for database URL or default to SQLite
database_url = os.environ.get('DATABASE_URL')
if database_url:
    # Railway provides PostgreSQL, but we need to handle the URL format
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)
    app.config['SQLALCHEMY_DATABASE_URI'] = database_url
else:
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///finance.db'

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    date = db.Column(db.Date, nullable=False, default=datetime.now().date())
    category = db.Column(db.String(50), nullable=False)
    type = db.Column(db.String(10), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    description = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.now)

@app.route('/')
def home():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return render_template('home.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            session['user_id'] = user.id
            session['username'] = user.username
            return redirect(url_for('dashboard'))
        flash('Invalid username or password')
    
    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # Calculate real financial metrics
    user_id = session['user_id']
    transactions = Transaction.query.filter_by(user_id=user_id).all()
    
    # Calculate totals
    total_income = sum(t.amount for t in transactions if t.amount > 0)
    total_expenses = sum(abs(t.amount) for t in transactions if t.amount < 0)
    net_savings = total_income - total_expenses
    savings_rate = (net_savings / total_income * 100) if total_income > 0 else 0
    
    # Get recent transactions
    recent_transactions = Transaction.query.filter_by(user_id=user_id).order_by(
        Transaction.date.desc()).limit(5).all()
    
    metrics = {
        'total_income': total_income,
        'total_expenses': total_expenses, 
        'net_savings': net_savings,
        'savings_rate': savings_rate,
        'recent_transactions': recent_transactions
    }
    
    return render_template('dashboard.html', metrics=metrics)

@app.route('/transactions', methods=['GET', 'POST'])
def transactions():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        transaction_type = request.form['type']
        category = request.form['category']
        amount = float(request.form['amount'])
        description = request.form.get('description', '')
        date_str = request.form['date']
        
        if date_str:
            date = datetime.strptime(date_str, '%Y-%m-%d').date()
        else:
            date = datetime.now().date()
        
        if transaction_type == 'Expense':
            amount = -amount
            
        transaction = Transaction(
            user_id=session['user_id'],
            date=date,
            category=category,
            type=transaction_type,
            amount=amount,
            description=description
        )
        
        db.session.add(transaction)
        db.session.commit()
        flash('Transaction added successfully!')
        return redirect(url_for('transactions'))
    
    user_transactions = Transaction.query.filter_by(user_id=session['user_id']).order_by(
        Transaction.date.desc()).all()
    
    return render_template('transactions.html', transactions=user_transactions)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

def init_db():
    """Initialize database with sample data"""
    with app.app_context():
        db.create_all()
        
        # Create demo user if it doesn't exist
        if not User.query.filter_by(username='demo').first():
            demo_user = User(username='demo', email='demo@example.com')
            demo_user.set_password('demo123')
            db.session.add(demo_user)
            db.session.commit()
            
            # Add sample transactions for demo
            sample_transactions = [
                Transaction(user_id=demo_user.id, date=datetime.now().date(), 
                           type='Income', category='Salary', amount=3000, description='Monthly salary'),
                Transaction(user_id=demo_user.id, date=datetime.now().date(), 
                           type='Expense', category='Food', amount=-150, description='Groceries'),
                Transaction(user_id=demo_user.id, date=datetime.now().date(), 
                           type='Expense', category='Transportation', amount=-80, description='Gas'),
                Transaction(user_id=demo_user.id, date=datetime.now().date(), 
                           type='Expense', category='Entertainment', amount=-50, description='Movie tickets'),
            ]
            
            for transaction in sample_transactions:
                db.session.add(transaction)
            
            db.session.commit()
            print("Demo user and sample data created!")

if __name__ == '__main__':
    init_db()
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=os.environ.get('DEBUG', 'False').lower() == 'true')
