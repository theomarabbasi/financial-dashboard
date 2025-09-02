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
    
    metrics = {'total_income': total_income,
        'total_expenses': total_expenses, 
        'net_savings': net_savings,
        'savings_rate': savings_rate,
        'recent_transactions': recent_transactions
    }
    
    return render_template('dashboard.html', metrics=metrics)
