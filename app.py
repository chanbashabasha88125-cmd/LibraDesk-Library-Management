
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date, timedelta
from functools import wraps
import sqlite3, os

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "replace-this-secret-before-deployment")
DB = os.path.join(os.path.dirname(__file__), "library.db")
FINE_PER_DAY = 2

def connect():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c

def init_db():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS books(id INTEGER PRIMARY KEY, title TEXT NOT NULL, author TEXT NOT NULL,
          isbn TEXT UNIQUE, category TEXT, total INTEGER NOT NULL, available INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS members(id INTEGER PRIMARY KEY, name TEXT NOT NULL, roll_no TEXT UNIQUE NOT NULL,
          department TEXT NOT NULL, email TEXT, phone TEXT);
        CREATE TABLE IF NOT EXISTS loans(id INTEGER PRIMARY KEY, book_id INTEGER NOT NULL REFERENCES books(id),
          member_id INTEGER NOT NULL REFERENCES members(id), issued TEXT NOT NULL, due TEXT NOT NULL,
          returned TEXT, fine REAL NOT NULL DEFAULT 0);
        """)
        if not c.execute("SELECT id FROM users WHERE username='admin'").fetchone():
            c.execute("INSERT INTO users(username,password) VALUES(?,?)",
                      ("admin", generate_password_hash("admin123")))
        if not c.execute("SELECT id FROM books LIMIT 1").fetchone():
            c.executemany("INSERT INTO books(title,author,isbn,category,total,available) VALUES(?,?,?,?,?,?)", [
                ("Python Programming","Reema Thareja","9789352600001","Programming",5,5),
                ("Database System Concepts","Silberschatz","9780073520002","Database",4,4),
                ("Operating System Concepts","Silberschatz","9781119800003","Computer Science",3,3),
                ("Clean Code","Robert C. Martin","9780132350004","Programming",2,2)])

def auth(f):
    @wraps(f)
    def inner(*a, **kw):
        if not session.get("uid"):
            return redirect(url_for("login"))
        return f(*a, **kw)
    return inner

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        with connect() as c:
            u=c.execute("SELECT * FROM users WHERE username=?",(request.form.get("username","").strip(),)).fetchone()
        if u and check_password_hash(u["password"],request.form.get("password","")):
            session.clear(); session["uid"]=u["id"]; session["username"]=u["username"]
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.","error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("login"))

@app.route("/")
@auth
def dashboard():
    today=date.today().isoformat()
    with connect() as c:
        stats={
          "titles":c.execute("SELECT COUNT(*) n FROM books").fetchone()["n"],
          "copies":c.execute("SELECT COALESCE(SUM(total),0) n FROM books").fetchone()["n"],
          "members":c.execute("SELECT COUNT(*) n FROM members").fetchone()["n"],
          "loans":c.execute("SELECT COUNT(*) n FROM loans WHERE returned IS NULL").fetchone()["n"],
          "overdue":c.execute("SELECT COUNT(*) n FROM loans WHERE returned IS NULL AND due<?",(today,)).fetchone()["n"]}
        recent=c.execute("""SELECT l.*,b.title,m.name member FROM loans l JOIN books b ON b.id=l.book_id
          JOIN members m ON m.id=l.member_id ORDER BY l.id DESC LIMIT 7""").fetchall()
    return render_template("dashboard.html",stats=stats,recent=recent,today=today)

@app.route("/books")
@auth
def books():
    q=request.args.get("q","").strip()
    with connect() as c:
        rows=c.execute("""SELECT * FROM books WHERE title LIKE ? OR author LIKE ? OR COALESCE(isbn,'') LIKE ?
          OR COALESCE(category,'') LIKE ? ORDER BY title""",tuple([f"%{q}%"]*4)).fetchall()
    return render_template("books.html",rows=rows,q=q)

@app.route("/books/add",methods=["GET","POST"])
@auth
def book_add():
    if request.method=="POST":
        try:
            title=request.form["title"].strip(); author=request.form["author"].strip()
            n=int(request.form["total"])
            if not title or not author or n<1: raise ValueError
            with connect() as c:
                c.execute("INSERT INTO books(title,author,isbn,category,total,available) VALUES(?,?,?,?,?,?)",
                  (title,author,request.form.get("isbn","").strip() or None,request.form.get("category","").strip(),n,n))
            flash("Book added.","success"); return redirect(url_for("books"))
        except ValueError: flash("Enter a title, author and a copy count of at least 1.","error")
        except sqlite3.IntegrityError: flash("That ISBN already exists.","error")
    return render_template("book_form.html",book=None)

@app.route("/books/<int:id>/edit",methods=["GET","POST"])
@auth
def book_edit(id):
    with connect() as c:
        b=c.execute("SELECT * FROM books WHERE id=?",(id,)).fetchone()
        if not b: return redirect(url_for("books"))
        if request.method=="POST":
            try:
                total=int(request.form["total"]); issued=b["total"]-b["available"]
                if total<issued or total<1: raise ValueError
                c.execute("""UPDATE books SET title=?,author=?,isbn=?,category=?,total=?,available=? WHERE id=?""",
                  (request.form["title"].strip(),request.form["author"].strip(),request.form.get("isbn","").strip() or None,
                   request.form.get("category","").strip(),total,total-issued,id))
                flash("Book updated.","success"); return redirect(url_for("books"))
            except ValueError: flash(f"Total copies cannot be less than copies currently issued ({issued}).","error")
            except sqlite3.IntegrityError: flash("ISBN already belongs to another book.","error")
            b=c.execute("SELECT * FROM books WHERE id=?",(id,)).fetchone()
    return render_template("book_form.html",book=b)

@app.route("/books/<int:id>/delete",methods=["POST"])
@auth
def book_delete(id):
    with connect() as c:
        n=c.execute("SELECT COUNT(*) n FROM loans WHERE book_id=?",(id,)).fetchone()["n"]
        if n: flash("Cannot delete a book with loan history.","error")
        else: c.execute("DELETE FROM books WHERE id=?",(id,)); flash("Book deleted.","success")
    return redirect(url_for("books"))

@app.route("/members")
@auth
def members():
    q=request.args.get("q","").strip()
    with connect() as c:
        rows=c.execute("""SELECT m.*,(SELECT COUNT(*) FROM loans l WHERE l.member_id=m.id AND l.returned IS NULL) active
          FROM members m WHERE m.name LIKE ? OR m.roll_no LIKE ? OR m.department LIKE ? ORDER BY m.name""",
          (f"%{q}%",f"%{q}%",f"%{q}%")).fetchall()
    return render_template("members.html",rows=rows,q=q)

@app.route("/members/add",methods=["GET","POST"])
@auth
def member_add():
    if request.method=="POST":
        try:
            with connect() as c:
                c.execute("INSERT INTO members(name,roll_no,department,email,phone) VALUES(?,?,?,?,?)",
                  (request.form["name"].strip(),request.form["roll_no"].strip(),request.form["department"].strip(),
                   request.form.get("email","").strip(),request.form.get("phone","").strip()))
            flash("Member registered.","success"); return redirect(url_for("members"))
        except sqlite3.IntegrityError: flash("Roll number already registered.","error")
        except KeyError: flash("Complete the required fields.","error")
    return render_template("member_form.html")

@app.route("/members/<int:id>/delete",methods=["POST"])
@auth
def member_delete(id):
    with connect() as c:
        n=c.execute("SELECT COUNT(*) n FROM loans WHERE member_id=?",(id,)).fetchone()["n"]
        if n: flash("Cannot delete a member with loan history.","error")
        else: c.execute("DELETE FROM members WHERE id=?",(id,)); flash("Member deleted.","success")
    return redirect(url_for("members"))

@app.route("/loans")
@auth
def loans():
    status=request.args.get("status","all"); today=date.today().isoformat()
    sql="""SELECT l.*,b.title,m.name member,m.roll_no FROM loans l JOIN books b ON b.id=l.book_id
      JOIN members m ON m.id=l.member_id"""
    params=()
    if status=="active": sql+=" WHERE l.returned IS NULL"
    elif status=="overdue": sql+=" WHERE l.returned IS NULL AND l.due<?"; params=(today,)
    elif status=="returned": sql+=" WHERE l.returned IS NOT NULL"
    sql+=" ORDER BY l.id DESC"
    with connect() as c: rows=c.execute(sql,params).fetchall()
    return render_template("loans.html",rows=rows,status=status)

@app.route("/loans/issue",methods=["GET","POST"])
@auth
def issue():
    with connect() as c:
        available=c.execute("SELECT * FROM books WHERE available>0 ORDER BY title").fetchall()
        members=c.execute("SELECT * FROM members ORDER BY name").fetchall()
        if request.method=="POST":
            try:
                bid=int(request.form["book_id"]); mid=int(request.form["member_id"]); days=int(request.form["days"])
                b=c.execute("SELECT * FROM books WHERE id=?",(bid,)).fetchone()
                m=c.execute("SELECT id FROM members WHERE id=?",(mid,)).fetchone()
                if not b or not m or b["available"]<1 or not 1<=days<=60: raise ValueError
                issued=date.today(); due=issued+timedelta(days=days)
                c.execute("INSERT INTO loans(book_id,member_id,issued,due) VALUES(?,?,?,?)",
                  (bid,mid,issued.isoformat(),due.isoformat()))
                c.execute("UPDATE books SET available=available-1 WHERE id=?",(bid,))
                flash(f"Book issued. Due date: {due.strftime('%d %b %Y')}.","success")
                return redirect(url_for("loans"))
            except (ValueError,KeyError): flash("Select a valid book, member and loan period.","error")
    return render_template("issue_form.html",books=available,members=members)

@app.route("/loans/<int:id>/return",methods=["POST"])
@auth
def loan_return(id):
    with connect() as c:
        l=c.execute("SELECT * FROM loans WHERE id=? AND returned IS NULL",(id,)).fetchone()
        if not l: flash("Active loan not found.","error")
        else:
            today=date.today(); late=max(0,(today-date.fromisoformat(l["due"])).days); fine=late*FINE_PER_DAY
            c.execute("UPDATE loans SET returned=?,fine=? WHERE id=?",(today.isoformat(),fine,id))
            c.execute("UPDATE books SET available=available+1 WHERE id=?",(l["book_id"],))
            flash(f"Book returned. Fine: ₹{fine:.2f}.","success")
    return redirect(url_for("loans"))

@app.route("/reports")
@auth
def reports():
    with connect() as c:
        popular=c.execute("""SELECT b.title,COUNT(l.id) count FROM books b LEFT JOIN loans l ON l.book_id=b.id
          GROUP BY b.id ORDER BY count DESC,b.title LIMIT 10""").fetchall()
        fines=c.execute("SELECT COALESCE(SUM(fine),0) n FROM loans").fetchone()["n"]
        returned=c.execute("SELECT COUNT(*) n FROM loans WHERE returned IS NOT NULL").fetchone()["n"]
        active=c.execute("SELECT COUNT(*) n FROM loans WHERE returned IS NULL").fetchone()["n"]
    return render_template("reports.html",popular=popular,fines=fines,returned=returned,active=active)

@app.route("/password",methods=["GET","POST"])
@auth
def password():
    if request.method=="POST":
        with connect() as c:
            u=c.execute("SELECT * FROM users WHERE id=?",(session["uid"],)).fetchone()
            old=request.form.get("old",""); new=request.form.get("new","")
            if not check_password_hash(u["password"],old): flash("Current password is incorrect.","error")
            elif len(new)<8: flash("New password must be at least 8 characters.","error")
            elif new!=request.form.get("confirm",""): flash("Passwords do not match.","error")
            else:
                c.execute("UPDATE users SET password=? WHERE id=?",(generate_password_hash(new),session["uid"]))
                flash("Password changed.","success"); return redirect(url_for("dashboard"))
    return render_template("password.html")

if __name__=="__main__":
    init_db()
    app.run(debug=True)
