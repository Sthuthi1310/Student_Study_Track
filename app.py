from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

app = Flask(__name__)
app.secret_key = "super_secret_key_change_later"


# -------------------- DATABASE CONNECTION --------------------
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="Sthuthi@sql13",
        database="dbms_db"
    )


# ------------------------ LOGIN ------------------------
@app.route('/', methods=['GET', 'POST'])
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()

        if not username or not password:
            flash("Please enter both username and password", "warning")
            return redirect(url_for('login'))

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT * FROM students WHERE username=%s", (username,))
        student = cursor.fetchone()
        cursor.close()
        db.close()

        if student and check_password_hash(student['password'], password):
            session['student_id'] = student['student_id']
            session['username'] = student['username']
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid username or password", "danger")

    return render_template('login.html')


# ------------------------ REGISTER ------------------------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        usn = request.form.get('usn', '').strip()
        username = request.form.get('username', '').strip()
        year = request.form.get('year', 1)
        semester = request.form.get('semester', 1)
        branch = request.form.get('branch', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        if password != confirm_password:
            flash("Passwords do not match!", "danger")
            return render_template('register.html')

        if not name or not username:
            flash("Name and username are required!", "danger")
            return render_template('register.html')

        hashed_password = generate_password_hash(password)

        db = get_db_connection()
        cursor = db.cursor()
        try:
            cursor.execute("""
                INSERT INTO students
                (name, usn, username, password, year, semester, branch)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (name, usn, username, hashed_password, year, semester, branch))
            db.commit()
            flash("Registration successful! Please login.", "success")
            return redirect(url_for('login'))
        except mysql.connector.Error:
            flash("Username already exists!", "danger")
        finally:
            cursor.close()
            db.close()

    return render_template('register.html')


# ------------------------ DASHBOARD ------------------------
@app.route('/dashboard')
def dashboard():
    if 'student_id' not in session:
        return redirect(url_for('login'))

    student_id = session['student_id']
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT * FROM students WHERE student_id=%s", (student_id,))
    student = cursor.fetchone()

    cursor.execute("SELECT COUNT(*) AS total FROM concepts WHERE student_id=%s", (student_id,))
    total_concepts = cursor.fetchone()['total']

    cursor.execute("SELECT COUNT(*) AS completed FROM concepts WHERE student_id=%s AND status='Completed'", (student_id,))
    completed_concepts = cursor.fetchone()['completed']

    cursor.execute("SELECT COUNT(*) AS pending FROM concepts WHERE student_id=%s AND status='Pending'", (student_id,))
    pending_concepts = cursor.fetchone()['pending']

    cursor.execute("""
        SELECT COUNT(*) AS revisions_today
        FROM revision_log
        WHERE student_id=%s AND DATE(revision_date)=CURDATE()
    """, (student_id,))
    revisions_today = cursor.fetchone()['revisions_today']

    cursor.execute("""
        SELECT c.concept_name, c.status, r.revision_date
        FROM revision_log r
        JOIN concepts c ON r.concept_id = c.concept_id
        WHERE r.student_id=%s
        ORDER BY r.revision_date DESC
        LIMIT 5
    """, (student_id,))
    recent_revisions = cursor.fetchall()

    cursor.close()
    db.close()

    return render_template('dashboard.html',
                           student=student,
                           total_concepts=total_concepts,
                           completed_concepts=completed_concepts,
                           pending_concepts=pending_concepts,
                           revisions_today=revisions_today,
                           recent_revisions=recent_revisions)


# ------------------------ SUBJECTS ------------------------
@app.route('/subjects')
def subjects():
    if 'student_id' not in session:
        return redirect(url_for('login'))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM subjects WHERE student_id=%s", (session['student_id'],))
    subjects_list = cursor.fetchall()
    cursor.close()
    db.close()

    return render_template('subjects.html', subjects=subjects_list)


# ------------------------ ADD SUBJECT ------------------------
@app.route('/add_subject', methods=['GET', 'POST'])
def add_subject():
    if 'student_id' not in session:
        return redirect(url_for('login'))

    if request.method == 'POST':
        subject_name = request.form.get('subject_name', '').strip()
        professor = request.form.get('professor', '').strip()
        credits = request.form.get('credits', '').strip()

        if not subject_name:
            flash("Subject name cannot be empty", "warning")
            return redirect(url_for('add_subject'))

        db = get_db_connection()
        cursor = db.cursor()
        cursor.execute("""
            INSERT INTO subjects (student_id, subject_name, professor, credits)
            VALUES (%s, %s, %s, %s)
        """, (session['student_id'], subject_name, professor, credits))
        db.commit()
        cursor.close()
        db.close()

        flash("Subject added successfully!", "success")
        return redirect(url_for('subjects'))

    return render_template('add_subject.html')


# ------------------------ DELETE SUBJECT (FINAL CORRECT VERSION) ------------------------
@app.route('/delete_subject/<int:subject_id>', methods=['POST'])
def delete_subject(subject_id):
    if 'student_id' not in session:
        return redirect(url_for('login'))

    db = get_db_connection()
    cursor = db.cursor()

    try:
        cursor.execute("""
            DELETE FROM subjects 
            WHERE subject_id=%s AND student_id=%s
        """, (subject_id, session['student_id']))
        db.commit()
        flash("Subject deleted successfully!", "success")

    except Exception as e:
        flash("Error deleting subject: " + str(e), "danger")

    finally:
        cursor.close()
        db.close()

    return redirect(url_for('subjects'))


# ------------------------ ADD CONCEPT ------------------------
@app.route('/concepts/add/<int:subject_id>', methods=['GET', 'POST'])
def add_concept(subject_id):
    if 'student_id' not in session:
        return redirect(url_for('login'))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    cursor.execute(
        "SELECT * FROM subjects WHERE subject_id=%s AND student_id=%s",
        (subject_id, session['student_id'])
    )
    subject = cursor.fetchone()
    if not subject:
        flash("Access denied!", "danger")
        cursor.close()
        db.close()
        return redirect(url_for('subjects'))

    if request.method == 'POST':
        concept_name = request.form.get('concept_name', '').strip()
        if not concept_name:
            flash("Concept name cannot be empty", "warning")
        else:
            cursor.execute("""
                INSERT INTO concepts (student_id, subject_id, concept_name, status)
                VALUES (%s, %s, %s, 'Pending')
            """, (session['student_id'], subject_id, concept_name))
            db.commit()
            flash("Concept added successfully!", "success")
            return redirect(url_for('view_concepts', subject_id=subject_id))

    cursor.close()
    db.close()
    return render_template('add_concept.html', subject=subject)


# ------------------------ UPDATE STATUS ------------------------
@app.route('/update_concept_status/<int:concept_id>', methods=['POST'])
def update_concept_status(concept_id):
    if 'student_id' not in session:
        return jsonify({"success": False, "message": "Login required"}), 401

    data = request.get_json()
    new_status = data.get("status")

    if new_status not in ["Pending", "In Progress", "Completed"]:
        return jsonify({"success": False, "message": "Invalid status"}), 400

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT subject_id FROM concepts 
            WHERE concept_id=%s AND student_id=%s
        """, (concept_id, session['student_id']))
        concept = cursor.fetchone()

        if not concept:
            return jsonify({"success": False, "message": "Concept not found"}), 404

        subject_id = concept['subject_id']

        cursor.execute("""
            UPDATE concepts 
            SET status=%s 
            WHERE concept_id=%s AND student_id=%s
        """, (new_status, concept_id, session['student_id']))

        if new_status == "Completed":
            cursor.execute("""
                INSERT INTO revision_log (student_id, subject_id, concept_id, revision_date)
                VALUES (%s, %s, %s, NOW())
            """, (session['student_id'], subject_id, concept_id))

        db.commit()
        return jsonify({"success": True, "message": "Status updated!"})

    except Exception as e:
        db.rollback()
        return jsonify({"success": False, "message": str(e)})

    finally:
        cursor.close()
        db.close()


# ------------------------ VIEW CONCEPTS ------------------------
@app.route('/concepts/<int:subject_id>')
def view_concepts(subject_id):
    if 'student_id' not in session:
        return redirect(url_for('login'))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    cursor.execute(
        "SELECT * FROM subjects WHERE subject_id=%s AND student_id=%s",
        (subject_id, session['student_id'])
    )
    subject = cursor.fetchone()
    if not subject:
        flash("Access denied!", "danger")
        cursor.close()
        db.close()
        return redirect(url_for('subjects'))

    cursor.execute(
        "SELECT * FROM concepts WHERE subject_id=%s AND student_id=%s",
        (subject_id, session['student_id'])
    )
    concepts = cursor.fetchall()

    cursor.close()
    db.close()

    return render_template('view_concepts.html', subject=subject, concepts=concepts)


# ------------------------ PROFILE ------------------------
@app.route('/profile')
def profile():
    if 'student_id' not in session:
        return redirect(url_for('login'))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM students WHERE student_id=%s", (session['student_id'],))
    student = cursor.fetchone()
    cursor.close()
    db.close()

    return render_template('profile.html', student=student)


# ------------------------ EDIT PROFILE ------------------------
@app.route('/edit_profile', methods=['GET', 'POST'])
def edit_profile():
    print("EDIT PROFILE ROUTE HIT")
    if 'student_id' not in session:
        return redirect(url_for('login'))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        year = request.form.get('year', 1)
        semester = request.form.get('semester', 1)
        branch = request.form.get('branch', '').strip()

        cursor.execute("""
            UPDATE students
            SET name=%s, year=%s, semester=%s, branch=%s
            WHERE student_id=%s
        """, (name, year, semester, branch, session['student_id']))
        db.commit()
        cursor.close()
        db.close()
        flash("Profile updated successfully!", "success")
        return redirect(url_for('profile'))

    cursor.execute("SELECT * FROM students WHERE student_id=%s", (session['student_id'],))
    student = cursor.fetchone()
    cursor.close()
    db.close()

    return render_template('edit_profile.html', student=student)


# ------------------------ LOGOUT ------------------------
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


# ------------------------ RUN ------------------------
if __name__ == '__main__':
    app.run(debug=True)