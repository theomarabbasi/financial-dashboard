# Full-Stack Financial Dashboard Web Application
# Tech Stack: Flask + SQLAlchemy + Bootstrap + Chart.js + PostgreSQL

from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import FlaskForm
from wtforms import StringField, FloatField, SelectField, DateField, TextAreaField, PasswordField
from wtforms.validators import DataRequired, Email, Length, NumberRange
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import pandas as pd
import json
import os
from functools import wraps
import sqlite3

# Initialize Flask app
app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'

# Database configuration (SQLite for development, PostgreSQL for production)
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{os.path.join(basedir, "finance.db")}'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# =================== DATABASE MODELS ===================

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    transactions = db.relationship('Transaction', backref='user', lazy=True)
    budgets = db.relationship('Budget', backref='user', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    date = db.Column(db.Date, nullable=False, default=datetime.utcnow().date())
    category = db.Column(db.String(50), nullable=False)
    type = db.Column(db.String(10), nullable=False)  # 'Income' or 'Expense'
    amount = db.Column(db.Float, nullable=False)
    description = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Budget(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    monthly_limit = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# =================== FORMS ===================

class TransactionForm(FlaskForm):
    date = DateField('Date', validators=[DataRequired()], default=datetime.today)
    type = SelectField('Type', choices=[('Income', 'Income'), ('Expense', 'Expense')], validators=[DataRequired()])
    category = SelectField('Category', validators=[DataRequired()])
    amount = FloatField('Amount', validators=[DataRequired(), NumberRange(min=0.01)])
    description = TextAreaField('Description', validators=[Length(max=200)])

class BudgetForm(FlaskForm):
    category = SelectField('Category', validators=[DataRequired()])
    monthly_limit = FloatField('Monthly Limit', validators=[DataRequired(), NumberRange(min=0.01)])

class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired()])
    password = PasswordField('Password', validators=[DataRequired()])

class RegisterForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=4, max=20)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])

# =================== HELPER FUNCTIONS ===================

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def get_categories():
    income_categories = ['Salary', 'Freelance', 'Investment Returns', 'Business', 'Other Income']
    expense_categories = ['Food', 'Transportation', 'Housing', 'Entertainment', 'Healthcare', 
                         'Shopping', 'Utilities', 'Education', 'Insurance', 'Other Expenses']
    return income_categories, expense_categories

def calculate_dashboard_metrics(user_id):
    """Calculate key financial metrics for dashboard"""
    transactions = Transaction.query.filter_by(user_id=user_id).all()
    
    if not transactions:
        return {
            'total_income': 0,
            'total_expenses': 0,
            'net_savings': 0,
            'savings_rate': 0,
            'monthly_data': [],
            'category_data': [],
            'recent_transactions': []
        }
    
    # Convert to DataFrame for easier analysis
    data = []
    for t in transactions:
        data.append({
            'date': t.date,
            'type': t.type,
            'category': t.category,
            'amount': t.amount,
            'description': t.description
        })
    
    df = pd.DataFrame(data)
    df['date'] = pd.to_datetime(df['date'])
    
    # Calculate totals
    total_income = df[df['type'] == 'Income']['amount'].sum()
    total_expenses = abs(df[df['type'] == 'Expense']['amount'].sum())
    net_savings = total_income - total_expenses
    savings_rate = (net_savings / total_income * 100) if total_income > 0 else 0
    
    # Monthly data for charts
    df['month'] = df['date'].dt.to_period('M').astype(str)
    monthly_summary = df.groupby(['month', 'type'])['amount'].sum().unstack(fill_value=0)
    
    monthly_data = []
    if not monthly_summary.empty:
        for month in monthly_summary.index:
            income = monthly_summary.loc[month, 'Income'] if 'Income' in monthly_summary.columns else 0
            expenses = abs(monthly_summary.loc[month, 'Expense']) if 'Expense' in monthly_summary.columns else 0
            monthly_data.append({
                'month': month,
                'income': income,
                'expenses': expenses,
                'net': income - expenses
            })
    
    # Category data for pie chart
    category_expenses = df[df['type'] == 'Expense'].groupby('category')['amount'].sum().abs()
    category_data = [{'category': cat, 'amount': amount} for cat, amount in category_expenses.items()]
    
    # Recent transactions
    recent_transactions = Transaction.query.filter_by(user_id=user_id).order_by(
        Transaction.date.desc(), Transaction.created_at.desc()).limit(10).all()
    
    return {
        'total_income': total_income,
        'total_expenses': total_expenses,
        'net_savings': net_savings,
        'savings_rate': savings_rate,
        'monthly_data': monthly_data,
        'category_data': category_data,
        'recent_transactions': recent_transactions
    }

# =================== ROUTES ===================

@app.route('/')
def home():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return render_template('home.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        # Check if user already exists
        if User.query.filter_by(username=form.username.data).first():
            flash('Username already exists')
            return render_template('register.html', form=form)
        
        if User.query.filter_by(email=form.email.data).first():
            flash('Email already registered')
            return render_template('register.html', form=form)
        
        # Create new user
        user = User(username=form.username.data, email=form.email.data)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        
        flash('Registration successful!')
        return redirect(url_for('login'))
    
    return render_template('register.html', form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.check_password(form.password.data):
            session['user_id'] = user.id
            session['username'] = user.username
            return redirect(url_for('dashboard'))
        flash('Invalid username or password')
    
    return render_template('login.html', form=form)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

@app.route('/dashboard')
@login_required
def dashboard():
    metrics = calculate_dashboard_metrics(session['user_id'])
    return render_template('dashboard.html', metrics=metrics)

@app.route('/transactions', methods=['GET', 'POST'])
@login_required
def transactions():
    form = TransactionForm()
    income_categories, expense_categories = get_categories()
    
    # Set form choices based on type
    if request.method == 'POST' and form.type.data == 'Income':
        form.category.choices = [(cat, cat) for cat in income_categories]
    else:
        form.category.choices = [(cat, cat) for cat in expense_categories]
    
    if form.validate_on_submit():
        transaction = Transaction(
            user_id=session['user_id'],
            date=form.date.data,
            type=form.type.data,
            category=form.category.data,
            amount=form.amount.data if form.type.data == 'Income' else -form.amount.data,
            description=form.description.data
        )
        db.session.add(transaction)
        db.session.commit()
        flash('Transaction added successfully!')
        return redirect(url_for('transactions'))
    
    # Get user's transactions
    user_transactions = Transaction.query.filter_by(user_id=session['user_id']).order_by(
        Transaction.date.desc()).all()
    
    return render_template('transactions.html', form=form, transactions=user_transactions)

@app.route('/budgets', methods=['GET', 'POST'])
@login_required
def budgets():
    form = BudgetForm()
    _, expense_categories = get_categories()
    form.category.choices = [(cat, cat) for cat in expense_categories]
    
    if form.validate_on_submit():
        # Check if budget already exists for this category
        existing_budget = Budget.query.filter_by(
            user_id=session['user_id'], 
            category=form.category.data
        ).first()
        
        if existing_budget:
            existing_budget.monthly_limit = form.monthly_limit.data
        else:
            budget = Budget(
                user_id=session['user_id'],
                category=form.category.data,
                monthly_limit=form.monthly_limit.data
            )
            db.session.add(budget)
        
        db.session.commit()
        flash('Budget updated successfully!')
        return redirect(url_for('budgets'))
    
    # Get user's budgets with current spending
    user_budgets = Budget.query.filter_by(user_id=session['user_id']).all()
    
    # Calculate current month spending for each budget category
    current_month = datetime.now().replace(day=1)
    budget_data = []
    
    for budget in user_budgets:
        spent = db.session.query(db.func.sum(Transaction.amount)).filter(
            Transaction.user_id == session['user_id'],
            Transaction.category == budget.category,
            Transaction.type == 'Expense',
            Transaction.date >= current_month
        ).scalar() or 0
        
        budget_data.append({
            'budget': budget,
            'spent': abs(spent),
            'remaining': budget.monthly_limit - abs(spent),
            'percentage': (abs(spent) / budget.monthly_limit * 100) if budget.monthly_limit > 0 else 0
        })
    
    return render_template('budgets.html', form=form, budget_data=budget_data)

@app.route('/api/chart-data')
@login_required
def chart_data():
    """API endpoint for chart data"""
    metrics = calculate_dashboard_metrics(session['user_id'])
    return jsonify({
        'monthly_data': metrics['monthly_data'],
        'category_data': metrics['category_data']
    })

@app.route('/delete_transaction/<int:transaction_id>')
@login_required
def delete_transaction(transaction_id):
    transaction = Transaction.query.get_or_404(transaction_id)
    if transaction.user_id != session['user_id']:
        flash('Unauthorized action')
        return redirect(url_for('transactions'))
    
    db.session.delete(transaction)
    db.session.commit()
    flash('Transaction deleted successfully!')
    return redirect(url_for('transactions'))

# =================== INITIALIZE DATABASE ===================

def init_db():
    """Initialize database with sample data"""
    db.create_all()
    
    # Create a demo user if it doesn't exist
    if not User.query.filter_by(username='demo').first():
        demo_user = User(username='demo', email='demo@example.com')
        demo_user.set_password('demo123')
        db.session.add(demo_user)
        db.session.commit()
        
        # Add sample transactions
        sample_transactions = [
            Transaction(user_id=demo_user.id, date=datetime.now().date(), 
                       type='Income', category='Salary', amount=3000, description='Monthly salary'),
            Transaction(user_id=demo_user.id, date=datetime.now().date(), 
                       type='Expense', category='Food', amount=-150, description='Groceries'),
            Transaction(user_id=demo_user.id, date=datetime.now().date(), 
                       type='Expense', category='Transportation', amount=-80, description='Gas'),
        ]
        
        for transaction in sample_transactions:
            db.session.add(transaction)
        
        db.session.commit()
        print("Demo user created with sample data!")

if __name__ == '__main__':
    with app.app_context():
        init_db()
    app.run(debug=True)