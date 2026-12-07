# LibraDesk – Library Management System

A working BCA project built with Python, Flask, HTML, CSS and SQLite.

## Modules
- Admin login and password change
- Dashboard statistics
- Book catalogue: add, edit, search, delete
- Member registration, search and delete (when no loan history exists)
- Issue books and record returns
- Due-date calculation and late fine calculation
- Loan filters: all, active, overdue, returned
- Reports: popular books, active/returned loans and fines
- SQLite database automatically created with sample books

## Run on Windows
1. Extract the ZIP and open the `LibraDesk` folder in VS Code.
2. Open Terminal → New Terminal.
3. Run these commands one by one:

```powershell
py -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
py app.py
```

4. Open `http://127.0.0.1:5000` in your browser.

## Demo login
Username: `admin`
Password: `admin123`

Change the demo password after the first login.

## Project settings
- Default issue period: 14 days (can be adjusted on the issue form).
- Fine: ₹2 per late day (`FINE_PER_DAY` in app.py).
- SQLite needs no separate database server; `library.db` is created automatically.

## Before college submission
Confirm your guide's requirements, especially whether MySQL is mandatory. This starter uses SQLite for easy setup. Test all features, replace sample data, take screenshots, and prepare your own project report and viva explanation. For real deployment, use a strong secret key, CSRF protection and a production server.
