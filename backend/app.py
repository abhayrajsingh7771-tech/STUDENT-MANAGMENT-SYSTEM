# SMS/backend/app.py
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
import os

# Configure paths to frontend folders
base_dir = os.path.abspath(os.path.dirname(__file__))
template_dir = os.path.join(base_dir, '../frontend/templates')
static_dir = os.path.join(base_dir, '../frontend/static')

app = Flask(__name__, template_folder=template_dir, static_folder=static_dir)
app.secret_key = 'super_secret_academic_key'

# Database Configuration (SQLite)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(base_dir, 'sms.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# --- Database Models ---
class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    course = db.Column(db.String(10), nullable=False)
    password = db.Column(db.String(200), nullable=False)
    marks = db.relationship('Marks', backref='student', uselist=False, cascade="all, delete-orphan")

class Marks(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    sem1 = db.Column(db.Float, nullable=False)
    sem2 = db.Column(db.Float, nullable=False)
    sem3 = db.Column(db.Float, nullable=False)
    sem4 = db.Column(db.Float, nullable=False)
    sem5 = db.Column(db.Float, nullable=False)

# Create DB
with app.app_context():
    db.create_all()

# --- Routes ---

@app.route('/')
def home():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return render_template('index.html')

@app.route('/admin-login')
def admin_login_page():
    return render_template('admin.html')

# --- API Endpoints ---

@app.route('/api/signup', methods=['POST'])
def signup():
    data = request.json
    if len(data['password']) < 6:
        return jsonify({'error': 'Password must be at least 6 characters'}), 400
    
    hashed_pw = generate_password_hash(data['password'], method='pbkdf2:sha256')
    
    try:
        new_student = Student(name=data['name'], email=data['email'], course=data['course'], password=hashed_pw)
        db.session.add(new_student)
        db.session.commit()
        session['temp_user_id'] = new_student.id
        return jsonify({'message': 'Signup successful', 'redirect': '/marks-entry'})
    except:
        return jsonify({'error': 'Email already exists'}), 400

@app.route('/marks-entry')
def marks_entry_page():
    if 'temp_user_id' not in session:
        return redirect(url_for('home'))
    return render_template('marks.html')

@app.route('/api/submit-marks', methods=['POST'])
def submit_marks():
    if 'temp_user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    
    data = request.json
    try:
        new_marks = Marks(
            student_id=session['temp_user_id'],
            sem1=float(data['sem1']), sem2=float(data['sem2']),
            sem3=float(data['sem3']), sem4=float(data['sem4']),
            sem5=float(data['sem5'])
        )
        db.session.add(new_marks)
        db.session.commit()
        
        # Log them in fully
        session['user_id'] = session['temp_user_id']
        session.pop('temp_user_id', None)
        return jsonify({'message': 'Marks saved', 'redirect': '/dashboard'})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    user = Student.query.filter_by(email=data['email']).first()
    
    if user and check_password_hash(user.password, data['password']):
        session['user_id'] = user.id
        # Check if marks exist, if not redirect to marks entry
        if not user.marks:
            session['temp_user_id'] = user.id
            return jsonify({'redirect': '/marks-entry'})
        return jsonify({'redirect': '/dashboard'})
    
    return jsonify({'error': 'Invalid credentials'}), 401

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('home'))
    return render_template('dashboard.html')

@app.route('/api/student-data')
def get_student_data():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    
    student = Student.query.get(session['user_id'])
    marks = student.marks
    
    if not marks:
        return jsonify({'error': 'No marks found'}), 404

    my_marks = [marks.sem1, marks.sem2, marks.sem3, marks.sem4, marks.sem5]
    my_avg = sum(my_marks) / 5

    # Comparative Data (Average of all other students)
    all_marks = Marks.query.filter(Marks.student_id != student.id).limit(10).all()
    others_avg = []
    
    if all_marks:
        for m in all_marks:
            others_avg.append((m.sem1 + m.sem2 + m.sem3 + m.sem4 + m.sem5) / 5)
        batch_avg = sum(others_avg) / len(others_avg)
    else:
        batch_avg = my_avg # Fallback if no other students

    return jsonify({
        'name': student.name,
        'course': student.course,
        'marks': my_marks,
        'average': round(my_avg, 2),
        'batch_average': round(batch_avg, 2)
    })

# --- Admin Routes ---

@app.route('/api/admin/login', methods=['POST'])
def admin_login():
    data = request.json
    if data['username'] == 'Admin' and data['password'] == 'admin123':
        session['admin_logged_in'] = True
        return jsonify({'redirect': '/admin-dashboard'})
    return jsonify({'error': 'Invalid Admin Credentials'}), 401

@app.route('/admin-dashboard')
def admin_dashboard():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login_page'))
    
    students = Student.query.all()
    student_list = []
    for s in students:
        avg = 0
        if s.marks:
            avg = (s.marks.sem1 + s.marks.sem2 + s.marks.sem3 + s.marks.sem4 + s.marks.sem5) / 5
        student_list.append({
            'id': s.id,
            'name': s.name,
            'email': s.email,
            'course': s.course,
            'average': round(avg, 2)
        })
    return render_template('admin.html', students=student_list, view_mode=True)

@app.route('/api/admin/delete/<int:id>', methods=['DELETE'])
def delete_student(id):
    if not session.get('admin_logged_in'):
        return jsonify({'error': 'Unauthorized'}), 403
    
    student = Student.query.get(id)
    if student:
        db.session.delete(student)
        db.session.commit()
        return jsonify({'message': 'Deleted'})
    return jsonify({'error': 'Not found'}), 404

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

if __name__ == '__main__':
    app.run(debug=True)