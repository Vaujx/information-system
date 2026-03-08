"""
Botolan MPS Information System
Flask main application
"""

import os
import json
import time
from datetime import timedelta
from functools import wraps
from flask import Flask, render_template, request, jsonify, redirect, url_for, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from config import Config, config
from database import execute_query, execute_update, execute_insert, db
from backup import backup_manager
from email_service import email_service
import excel_handler as excel_module
import pymysql

# Initialize Flask app
app = Flask(__name__)

# Load configuration
env = os.getenv('FLASK_ENV', 'development')
app.config.from_object(config.get(env, 'default'))

# Initialize session
Session(app)

# Create necessary directories
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['BACKUP_FOLDER'], exist_ok=True)
os.makedirs(app.config['EXCEL_TEMPLATES_FOLDER'], exist_ok=True)

# Create officer upload subdirectories
for subdir in ['pictures', 'documents', 'excel_files', 'other']:
    os.makedirs(os.path.join(app.config['UPLOAD_FOLDER'], subdir), exist_ok=True)

# Initialize Excel handler
excel_handler = excel_module.init_excel_handler(app.config['EXCEL_TEMPLATES_FOLDER'])

# ==================== DECORATORS ====================

def login_required(f):
    """Decorator to require login"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def json_error(message, code=400):
    """Return JSON error response"""
    return jsonify({'error': message}), code

# ==================== AUTHENTICATION ROUTES ====================

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Login page and authentication"""
    if request.method == 'POST':
        password = request.form.get('password', '').strip()
        
        if not password:
            return render_template('login.html', error='Password is required')
        
        try:
            # Get admin user
            result = execute_query("SELECT id, password_hash FROM users LIMIT 1")
            
            if not result:
                return render_template('login.html', error='System not initialized. Run setup_db.py')
            
            admin = result[0]
            
            # Check password
            if check_password_hash(admin['password_hash'], password):
                session.permanent = True
                app.permanent_session_lifetime = timedelta(hours=24)
                session['user_id'] = admin['id']
                session['logged_in'] = True
                
                # Update last login
                execute_update(
                    "UPDATE users SET last_login = NOW() WHERE id = %s",
                    (admin['id'],)
                )
                
                return redirect(url_for('dashboard'))
            else:
                return render_template('login.html', error='Invalid password')
                
        except Exception as e:
            print(f"Login error: {e}")
            return render_template('login.html', error='Login error. Please try again.')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    """Logout user"""
    session.clear()
    return redirect(url_for('login'))

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    """Forgot password - request OTP"""
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        
        if not email:
            return render_template('forgot-password.html', error='Email is required')
        
        try:
            # Check if email exists in system
            admin = execute_query("SELECT id, email FROM users WHERE email = %s OR email = '' LIMIT 1", (email,))
            
            if not admin or not admin[0].get('email'):
                return render_template('forgot-password.html', error='Email not configured in system')
            
            # Generate and send OTP
            otp = email_service.create_otp(email)
            success, message = email_service.send_otp_email(email, otp)
            
            if success:
                return render_template('verify-otp.html', email=email, message='OTP sent successfully to your email')
            else:
                return render_template('forgot-password.html', error=message)
        
        except Exception as e:
            print(f"Forgot password error: {e}")
            return render_template('forgot-password.html', error='Error processing request')
    
    return render_template('forgot-password.html')

@app.route('/verify-otp', methods=['GET', 'POST'])
def verify_otp():
    """Verify OTP"""
    email = request.args.get('email') or request.form.get('email')
    
    if request.method == 'POST':
        otp = request.form.get('otp', '').strip()
        
        if not otp:
            return render_template('verify-otp.html', email=email, error='OTP is required')
        
        try:
            success, message = email_service.verify_otp(email, otp)
            
            if success:
                # Create a temporary session to allow password reset
                session['reset_verified'] = True
                session['reset_email'] = email
                return redirect(url_for('reset_password'))
            else:
                return render_template('verify-otp.html', email=email, error=message)
        
        except Exception as e:
            print(f"Verify OTP error: {e}")
            return render_template('verify-otp.html', email=email, error='Error verifying OTP')
    
    return render_template('verify-otp.html', email=email)

@app.route('/reset-password', methods=['GET', 'POST'])
def reset_password():
    """Reset password"""
    # Check if user verified OTP
    if not session.get('reset_verified'):
        return redirect(url_for('forgot_password'))
    
    email = session.get('reset_email')
    
    if request.method == 'POST':
        new_password = request.form.get('new_password', '').strip()
        confirm_password = request.form.get('confirm_password', '').strip()
        
        if not new_password or not confirm_password:
            return render_template('reset-password.html', error='All fields are required')
        
        if new_password != confirm_password:
            return render_template('reset-password.html', error='Passwords do not match')
        
        if len(new_password) < 4:
            return render_template('reset-password.html', error='Password must be at least 4 characters')
        
        try:
            # Update password
            password_hash = generate_password_hash(new_password)
            execute_update(
                "UPDATE users SET password_hash = %s WHERE email = %s OR id = (SELECT id FROM users LIMIT 1)",
                (password_hash, email)
            )
            
            # Send notification email
            email_service.send_password_change_notification(email)
            
            # Clear session
            session.clear()
            
            return render_template('login.html', success='Password reset successfully. Please login with your new password.')
        
        except Exception as e:
            print(f"Reset password error: {e}")
            return render_template('reset-password.html', error='Error resetting password')
    
    return render_template('reset-password.html')

# ==================== MAIN ROUTES ====================

@app.route('/')
def index():
    """Redirect to dashboard or login"""
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    """Main dashboard"""
    try:
        # Get officer statistics
        total_officers = execute_query("SELECT COUNT(*) as count FROM officers")[0]['count']
        officers_with_pds = execute_query("SELECT COUNT(*) as count FROM officer_pds")[0]['count']
        officers_with_saln = execute_query("SELECT COUNT(*) as count FROM officer_saln")[0]['count']
        
        stats = {
            'total_officers': total_officers,
            'officers_with_pds': officers_with_pds,
            'officers_with_saln': officers_with_saln
        }
        
        return render_template('dashboard.html', stats=stats)
    except Exception as e:
        print(f"Dashboard error: {e}")
        return render_template('dashboard.html', stats={})

# ==================== OFFICER ROUTES ====================

@app.route('/officers', methods=['GET'])
@login_required
def get_officers():
    """Get all officers with optional filtering and advanced search"""
    try:
        # Get filter parameters
        search_query = request.args.get('q', '').strip()
        rank_filter = request.args.get('rank', '').strip()
        position_filter = request.args.get('position', '').strip()
        has_pds = request.args.get('has_pds')
        has_saln = request.args.get('has_saln')
        
        # Build base query
        query = """
        SELECT DISTINCT o.* FROM officers o
        LEFT JOIN officer_pds p ON o.id = p.officer_id
        LEFT JOIN officer_saln s ON o.id = s.officer_id
        WHERE 1=1
        """
        params = []
        
        # Add search condition
        if search_query:
            query += " AND (o.first_name LIKE %s OR o.last_name LIKE %s OR o.badge_number LIKE %s OR o.position LIKE %s)"
            search_param = f"%{search_query}%"
            params.extend([search_param, search_param, search_param, search_param])
        
        # Add rank filter
        if rank_filter:
            query += " AND o.rank = %s"
            params.append(rank_filter)
        
        # Add position filter
        if position_filter:
            query += " AND o.position = %s"
            params.append(position_filter)
        
        # Add PDS filter
        if has_pds == 'true':
            query += " AND p.id IS NOT NULL"
        elif has_pds == 'false':
            query += " AND p.id IS NULL"
        
        # Add SALN filter
        if has_saln == 'true':
            query += " AND s.id IS NOT NULL"
        elif has_saln == 'false':
            query += " AND s.id IS NULL"
        
        # Add ordering
        query += " ORDER BY o.last_name, o.first_name"
        
        officers = execute_query(query, params)
        return jsonify(officers)
    except Exception as e:
        print(f"Get officers error: {e}")
        return json_error(str(e), 500)

@app.route('/api/officers/filter/ranks', methods=['GET'])
@login_required
def get_unique_ranks():
    """Get unique ranks for filter dropdown"""
    try:
        ranks = execute_query("SELECT DISTINCT rank FROM officers WHERE rank IS NOT NULL AND rank != '' ORDER BY rank")
        return jsonify([r['rank'] for r in ranks])
    except Exception as e:
        print(f"Get ranks error: {e}")
        return json_error(str(e), 500)

@app.route('/api/officers/filter/positions', methods=['GET'])
@login_required
def get_unique_positions():
    """Get unique positions for filter dropdown"""
    try:
        positions = execute_query("SELECT DISTINCT position FROM officers WHERE position IS NOT NULL AND position != '' ORDER BY position")
        return jsonify([p['position'] for p in positions])
    except Exception as e:
        print(f"Get positions error: {e}")
        return json_error(str(e), 500)

@app.route('/officers/list')
@login_required
def officers_list():
    """Officers list page"""
    return render_template('officers-list.html')

@app.route('/officers/<int:officer_id>')
@login_required
def get_officer(officer_id):
    """Get single officer details"""
    try:
        officer = execute_query("SELECT * FROM officers WHERE id = %s", (officer_id,))
        if not officer:
            return json_error('Officer not found', 404)
        
        # Get attachments
        attachments = execute_query(
            "SELECT * FROM officer_attachments WHERE officer_id = %s ORDER BY uploaded_date DESC",
            (officer_id,)
        )
        
        # Get PDS
        pds = execute_query("SELECT * FROM officer_pds WHERE officer_id = %s", (officer_id,))
        
        # Get SALN
        saln = execute_query("SELECT * FROM officer_saln WHERE officer_id = %s", (officer_id,))
        
        officer_data = officer[0]
        officer_data['attachments'] = attachments
        officer_data['pds'] = pds[0] if pds else None
        officer_data['saln'] = saln[0] if saln else None
        
        return jsonify(officer_data)
    except Exception as e:
        print(f"Get officer error: {e}")
        return json_error(str(e), 500)

@app.route('/officers/<int:officer_id>/detail')
@login_required
def officer_detail(officer_id):
    """Officer detail page"""
    return render_template('officer-detail.html', officer_id=officer_id)

@app.route('/api/officers', methods=['POST'])
@login_required
def create_officer():
    """Create new officer"""
    try:
        data = request.form
        
        # Validate required fields
        if not data.get('last_name') or not data.get('first_name'):
            return json_error('Last name and first name are required')
        
        query = """
        INSERT INTO officers 
        (last_name, first_name, middle_name, badge_number, rank, position, 
         date_birth, place_birth, blood_type, height, weight, civil_status, 
         contact_mobile, email)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        
        params = (
            data.get('last_name'),
            data.get('first_name'),
            data.get('middle_name', ''),
            data.get('badge_number', ''),
            data.get('rank', ''),
            data.get('position', ''),
            data.get('date_birth', None) or None,
            data.get('place_birth', ''),
            data.get('blood_type', ''),
            data.get('height', None) or None,
            data.get('weight', None) or None,
            data.get('civil_status', ''),
            data.get('contact_mobile', ''),
            data.get('email', '')
        )
        
        officer_id = execute_insert(query, params)
        
        return jsonify({'id': officer_id, 'message': 'Officer created successfully'})
    except Exception as e:
        print(f"Create officer error: {e}")
        return json_error(str(e), 500)

@app.route('/api/officers/<int:officer_id>', methods=['PUT'])
@login_required
def update_officer(officer_id):
    """Update officer"""
    try:
        # Support both form data and JSON
        data = request.get_json() or request.form
        
        # Build update query dynamically
        updates = []
        params = []
        
        fields = ['last_name', 'first_name', 'middle_name', 'badge_number', 'rank', 'position',
                  'date_birth', 'place_birth', 'blood_type', 'height', 'weight', 'civil_status',
                  'contact_mobile', 'email']
        
        for field in fields:
            if field in data and data.get(field) is not None and data.get(field) != '-':
                updates.append(f"{field} = %s")
                value = data.get(field)
                params.append(value if value else None)
        
        if not updates:
            return json_error('No fields to update')
        
        params.append(officer_id)
        query = f"UPDATE officers SET {', '.join(updates)} WHERE id = %s"
        
        execute_update(query, params)
        
        return jsonify({'message': 'Officer updated successfully'})
    except Exception as e:
        print(f"Update officer error: {e}")
        return json_error(str(e), 500)

@app.route('/api/officers/<int:officer_id>', methods=['DELETE'])
@login_required
def delete_officer(officer_id):
    """Delete officer"""
    try:
        execute_update("DELETE FROM officers WHERE id = %s", (officer_id,))
        return jsonify({'message': 'Officer deleted successfully'})
    except Exception as e:
        print(f"Delete officer error: {e}")
        return json_error(str(e), 500)

@app.route('/api/officers/<int:officer_id>/pds', methods=['GET'])
@login_required
def get_officer_pds(officer_id):
    """Get officer's PDS data"""
    try:
        pds = execute_query("SELECT * FROM officer_pds WHERE officer_id = %s", (officer_id,))
        if not pds:
            return json_error('PDS not found', 404)
        return jsonify(pds[0])
    except Exception as e:
        print(f"Get PDS error: {e}")
        return json_error(str(e), 500)

@app.route('/api/officers/<int:officer_id>/saln', methods=['GET'])
@login_required
def get_officer_saln(officer_id):
    """Get officer's SALN data"""
    try:
        saln = execute_query("SELECT * FROM officer_saln WHERE officer_id = %s", (officer_id,))
        if not saln:
            return json_error('SALN not found', 404)
        return jsonify(saln[0])
    except Exception as e:
        print(f"Get SALN error: {e}")
        return json_error(str(e), 500)

# ==================== FILE UPLOAD ROUTES ====================

def allowed_file(filename):
    """Check if file extension is allowed"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

@app.route('/api/officers/<int:officer_id>/upload-picture', methods=['POST'])
@login_required
def upload_picture(officer_id):
    """Upload officer profile picture"""
    try:
        # Check if officer exists
        officer = execute_query("SELECT id FROM officers WHERE id = %s", (officer_id,))
        if not officer:
            return json_error('Officer not found', 404)
        
        # Check if file in request
        if 'picture' not in request.files:
            return json_error('No file selected')
        
        file = request.files['picture']
        if file.filename == '':
            return json_error('No file selected')
        
        if not allowed_file(file.filename):
            return json_error('File type not allowed. Allowed: jpg, jpeg, png, gif')
        
        # Create officer pictures directory
        pictures_dir = os.path.join(app.config['UPLOAD_FOLDER'], 'pictures')
        os.makedirs(pictures_dir, exist_ok=True)
        
        # Save file with officer ID
        filename = secure_filename(f"officer_{officer_id}_{file.filename}")
        filepath = os.path.join(pictures_dir, filename)
        file.save(filepath)
        
        # Update officer profile_picture_path
        relative_path = filepath.replace('\\', '/')
        execute_update(
            "UPDATE officers SET profile_picture_path = %s WHERE id = %s",
            (relative_path, officer_id)
        )
        
        return jsonify({
            'message': 'Picture uploaded successfully',
            'path': relative_path
        })
    except Exception as e:
        print(f"Upload picture error: {e}")
        return json_error(str(e), 500)

@app.route('/api/officers/<int:officer_id>/upload-attachment', methods=['POST'])
@login_required
def upload_attachment(officer_id):
    """Upload officer attachment (documents, files, etc.)"""
    try:
        # Check if officer exists
        officer = execute_query("SELECT id FROM officers WHERE id = %s", (officer_id,))
        if not officer:
            return json_error('Officer not found', 404)
        
        if 'file' not in request.files:
            return json_error('No file selected')
        
        file = request.files['file']
        if file.filename == '':
            return json_error('No file selected')
        
        if not allowed_file(file.filename):
            return json_error('File type not allowed')
        
        # Determine category based on file extension
        ext = file.filename.rsplit('.', 1)[1].lower()
        if ext in {'png', 'jpg', 'jpeg', 'gif'}:
            category = 'pictures'
        elif ext in {'pdf', 'doc', 'docx'}:
            category = 'documents'
        elif ext in {'xls', 'xlsx'}:
            category = 'excel_files'
        else:
            category = 'other'
        
        # Create officer attachment directory
        attachments_dir = os.path.join(app.config['UPLOAD_FOLDER'], f'officer_{officer_id}', category)
        os.makedirs(attachments_dir, exist_ok=True)
        
        # Save file
        filename = secure_filename(file.filename)
        # Add timestamp to prevent overwrites
        timestamp = int(time.time())
        filename = f"{timestamp}_{filename}"
        filepath = os.path.join(attachments_dir, filename)
        file.save(filepath)
        
        # Record in database
        relative_path = filepath.replace('\\', '/')
        query = """
        INSERT INTO officer_attachments 
        (officer_id, file_name, file_path, file_type, category)
        VALUES (%s, %s, %s, %s, %s)
        """
        attachment_id = execute_insert(
            query,
            (officer_id, file.filename, relative_path, ext, category)
        )
        
        return jsonify({
            'message': 'File uploaded successfully',
            'attachment_id': attachment_id,
            'path': relative_path
        })
    except Exception as e:
        print(f"Upload attachment error: {e}")
        return json_error(str(e), 500)

@app.route('/api/attachments/<int:attachment_id>/delete', methods=['DELETE'])
@login_required
def delete_attachment(attachment_id):
    """Delete attachment"""
    try:
        # Get attachment info
        attachment = execute_query(
            "SELECT file_path FROM officer_attachments WHERE id = %s",
            (attachment_id,)
        )
        
        if not attachment:
            return json_error('Attachment not found', 404)
        
        # Delete file
        file_path = attachment[0]['file_path']
        if os.path.exists(file_path):
            os.remove(file_path)
        
        # Delete from database
        execute_update("DELETE FROM officer_attachments WHERE id = %s", (attachment_id,))
        
        return jsonify({'message': 'Attachment deleted successfully'})
    except Exception as e:
        print(f"Delete attachment error: {e}")
        return json_error(str(e), 500)

@app.route('/uploads/<path:filepath>')
def download_file(filepath):
    """Serve uploaded files"""
    full_path = os.path.join(app.config['UPLOAD_FOLDER'], filepath)
    
    # Security check - prevent directory traversal
    full_path = os.path.abspath(full_path)
    upload_folder = os.path.abspath(app.config['UPLOAD_FOLDER'])
    
    if not full_path.startswith(upload_folder):
        return json_error('Unauthorized', 403)
    
    if not os.path.exists(full_path):
        return json_error('File not found', 404)
    
    from flask import send_file
    return send_file(full_path, as_attachment=True)

# ==================== PDS ROUTES ====================

@app.route('/pds', methods=['GET'])
@login_required
def pds_form():
    """PDS form page"""
    officer_id = request.args.get('officer_id')
    return render_template('pds-form.html', officer_id=officer_id)

@app.route('/saln', methods=['GET'])
@login_required
def saln_form():
    """SALN form page"""
    officer_id = request.args.get('officer_id')
    return render_template('saln-form.html', officer_id=officer_id)

@app.route('/api/officers/<int:officer_id>/pds', methods=['GET'])
@login_required
def get_pds(officer_id):
    """Get officer PDS"""
    try:
        pds = execute_query("SELECT * FROM officer_pds WHERE officer_id = %s", (officer_id,))
        if not pds:
            return json_error('PDS not found', 404)
        
        pds_data = pds[0]
        # Parse JSON fields
        if pds_data['personal_info']:
            pds_data['personal_info'] = json.loads(pds_data['personal_info'])
        if pds_data['family_info']:
            pds_data['family_info'] = json.loads(pds_data['family_info'])
        if pds_data['education']:
            pds_data['education'] = json.loads(pds_data['education'])
        if pds_data['eligibility']:
            pds_data['eligibility'] = json.loads(pds_data['eligibility'])
        if pds_data['work_experience']:
            pds_data['work_experience'] = json.loads(pds_data['work_experience'])
        
        return jsonify(pds_data)
    except Exception as e:
        print(f"Get PDS error: {e}")
        return json_error(str(e), 500)

@app.route('/api/officers/<int:officer_id>/pds', methods=['POST'])
@login_required
def save_pds(officer_id):
    """Save or update officer PDS"""
    try:
        data = request.get_json()
        
        # Check if officer exists
        officer = execute_query("SELECT id FROM officers WHERE id = %s", (officer_id,))
        if not officer:
            return json_error('Officer not found', 404)
        
        # Separate data into sections
        personal_info = {}
        family_info = {}
        education = {}
        eligibility = {}
        work_experience = {}
        
        # Categorize fields
        for key, value in data.items():
            if key.startswith('surname') or key in ['first_name', 'middle_name', 'name_extension', 
                                                      'date_of_birth', 'place_of_birth', 'sex_at_birth',
                                                      'height', 'weight', 'blood_type', 'civil_status',
                                                      'citizenship', 'gsis_no', 'pagibig_no', 'philhealth_no',
                                                      'tin_no', 'agency_employee_no', 'residential_address',
                                                      'permanent_address', 'telephone_no', 'mobile_no', 'email_address']:
                personal_info[key] = value
            elif key.startswith('spouse') or key.startswith('children') or key.startswith('father') or key.startswith('mother'):
                family_info[key] = value
            elif key.startswith('education'):
                education[key] = value
            elif key.startswith('civil_service') or key == 'eligibility':
                eligibility[key] = value
            elif key.startswith('work_experience') or key.startswith('special_skills') or key.startswith('awards'):
                work_experience[key] = value
        
        # Check if PDS exists
        existing_pds = execute_query("SELECT id FROM officer_pds WHERE officer_id = %s", (officer_id,))
        
        if existing_pds:
            # Update existing PDS
            query = """
            UPDATE officer_pds
            SET personal_info = %s, family_info = %s, education = %s, eligibility = %s, work_experience = %s
            WHERE officer_id = %s
            """
            execute_update(query, (
                json.dumps(personal_info),
                json.dumps(family_info),
                json.dumps(education),
                json.dumps(eligibility),
                json.dumps(work_experience),
                officer_id
            ))
        else:
            # Insert new PDS
            query = """
            INSERT INTO officer_pds
            (officer_id, personal_info, family_info, education, eligibility, work_experience)
            VALUES (%s, %s, %s, %s, %s, %s)
            """
            execute_insert(query, (
                officer_id,
                json.dumps(personal_info),
                json.dumps(family_info),
                json.dumps(education),
                json.dumps(eligibility),
                json.dumps(work_experience)
            ))
        
        return jsonify({'message': 'PDS saved successfully'})
    except Exception as e:
        print(f"Save PDS error: {e}")
        return json_error(str(e), 500)

# ==================== SALN ROUTES ====================

@app.route('/api/officers/<int:officer_id>/saln', methods=['GET'])
@login_required
def get_saln(officer_id):
    """Get officer SALN"""
    try:
        saln = execute_query("SELECT * FROM officer_saln WHERE officer_id = %s", (officer_id,))
        if not saln:
            return json_error('SALN not found', 404)
        
        saln_data = saln[0]
        if saln_data['saln_data']:
            saln_data['saln_data'] = json.loads(saln_data['saln_data'])
        
        return jsonify(saln_data)
    except Exception as e:
        print(f"Get SALN error: {e}")
        return json_error(str(e), 500)

@app.route('/api/officers/<int:officer_id>/saln', methods=['POST'])
@login_required
def save_saln(officer_id):
    """Save or update officer SALN"""
    try:
        data = request.get_json()
        
        # Check if officer exists
        officer = execute_query("SELECT id FROM officers WHERE id = %s", (officer_id,))
        if not officer:
            return json_error('Officer not found', 404)
        
        # Check if SALN exists
        existing_saln = execute_query("SELECT id FROM officer_saln WHERE officer_id = %s", (officer_id,))
        
        if existing_saln:
            # Update existing SALN
            query = "UPDATE officer_saln SET saln_data = %s WHERE officer_id = %s"
            execute_update(query, (json.dumps(data), officer_id))
        else:
            # Insert new SALN
            query = "INSERT INTO officer_saln (officer_id, saln_data) VALUES (%s, %s)"
            execute_insert(query, (officer_id, json.dumps(data)))
        
        return jsonify({'message': 'SALN saved successfully'})
    except Exception as e:
        print(f"Save SALN error: {e}")
        return json_error(str(e), 500)

# ==================== BACKUP & RESTORE ROUTES ====================

@app.route('/settings')
@login_required
def settings():
    """Settings page"""
    return render_template('settings.html')

@app.route('/api/backup/create', methods=['POST'])
@login_required
def create_backup():
    """Create a new system backup"""
    try:
        data = request.get_json() or {}
        description = data.get('description', 'Manual backup')
        
        result = backup_manager.create_backup(description)
        
        if result['success']:
            return jsonify({
                'success': True,
                'message': 'Backup created successfully',
                'backup_file': result['backup_file']
            })
        else:
            return json_error(result['error'], 500)
    except Exception as e:
        print(f"Create backup error: {e}")
        return json_error(str(e), 500)

@app.route('/api/backup/list', methods=['GET'])
@login_required
def list_backups():
    """List all backups"""
    try:
        backups = backup_manager.list_backups()
        return jsonify(backups)
    except Exception as e:
        print(f"List backups error: {e}")
        return json_error(str(e), 500)

@app.route('/api/backup/restore', methods=['POST'])
@login_required
def restore_backup():
    """Restore system from backup"""
    try:
        # Check if file in request
        if 'backup_file' not in request.files:
            return json_error('No backup file provided')
        
        backup_file = request.files['backup_file']
        if backup_file.filename == '':
            return json_error('No file selected')
        
        if not backup_file.filename.endswith('.zip'):
            return json_error('Invalid backup file. Must be .zip format')
        
        # Save uploaded file to backups folder
        timestamp = int(time.time())
        filename = secure_filename(f"restore_{timestamp}_{backup_file.filename}")
        filepath = os.path.join(app.config['BACKUP_FOLDER'], filename)
        backup_file.save(filepath)
        
        # Restore from backup
        result = backup_manager.restore_backup(filepath)
        
        # Clean up uploaded file
        if os.path.exists(filepath):
            os.remove(filepath)
        
        if result['success']:
            return jsonify({
                'success': True,
                'message': 'System restored successfully from backup'
            })
        else:
            return json_error(result['error'], 500)
    except Exception as e:
        print(f"Restore backup error: {e}")
        return json_error(str(e), 500)

@app.route('/api/backup/<int:backup_id>/delete', methods=['DELETE'])
@login_required
def delete_backup(backup_id):
    """Delete a backup"""
    try:
        result = backup_manager.delete_backup(backup_id)
        
        if result['success']:
            return jsonify({'message': result['message']})
        else:
            return json_error(result['error'], 500)
    except Exception as e:
        print(f"Delete backup error: {e}")
        return json_error(str(e), 500)

@app.route('/api/backup/<int:backup_id>/download', methods=['GET'])
@login_required
def download_backup(backup_id):
    """Download a backup file"""
    try:
        from flask import send_file
        
        # Get backup file path
        backup = execute_query("SELECT backup_file_path FROM system_backups WHERE id = %s", (backup_id,))
        if not backup:
            return json_error('Backup not found', 404)
        
        backup_file = backup[0]['backup_file_path']
        if not os.path.exists(backup_file):
            return json_error('Backup file not found', 404)
        
        return send_file(backup_file, as_attachment=True, download_name=os.path.basename(backup_file))
    except Exception as e:
        print(f"Download backup error: {e}")
        return json_error(str(e), 500)

# ==================== EXCEL & EXPORT ROUTES ====================

@app.route('/excel-templates')
@login_required
def excel_templates():
    """Excel templates management page"""
    return render_template('excel-templates.html')

@app.route('/api/excel/create-pds/<int:officer_id>', methods=['GET'])
@login_required
def create_pds_excel(officer_id):
    """Generate Excel file with officer's PDS data"""
    try:
        officer = execute_query("SELECT first_name, last_name FROM officers WHERE id = %s", (officer_id,))
        if not officer:
            return json_error('Officer not found', 404)
        
        officer_name = f"{officer[0]['first_name']} {officer[0]['last_name']}"
        result = excel_handler.create_pds_excel(officer_id, officer_name)
        
        if result['success']:
            return jsonify({
                'success': True,
                'filename': result['filename'],
                'download_url': f"/download-excel/{os.path.basename(result['filepath'])}"
            })
        else:
            return json_error(result['error'], 500)
    except Exception as e:
        print(f"Create PDS Excel error: {e}")
        return json_error(str(e), 500)

@app.route('/api/excel/create-custom-template', methods=['POST'])
@login_required
def create_custom_excel_template():
    """Create a custom Excel template with specified fields"""
    try:
        data = request.get_json()
        template_name = data.get('template_name', 'Custom Template')
        fields = data.get('fields', [])
        
        if not fields:
            return json_error('No fields specified', 400)
        
        result = excel_handler.create_custom_template(template_name, fields)
        
        if result['success']:
            # Save template info to database
            execute_insert(
                "INSERT INTO excel_templates (template_name, template_fields, template_file_path) VALUES (%s, %s, %s)",
                (template_name, json.dumps(fields), result['filepath'])
            )
            
            return jsonify({
                'success': True,
                'message': result['message'],
                'filename': result['filename'],
                'download_url': f"/download-excel/{result['filename']}"
            })
        else:
            return json_error(result['error'], 500)
    except Exception as e:
        print(f"Create custom template error: {e}")
        return json_error(str(e), 500)

@app.route('/api/excel/bulk-export', methods=['POST'])
@login_required
def bulk_export_excel():
    """Export multiple officers to Excel with tabs"""
    try:
        data = request.get_json()
        officer_ids = data.get('officer_ids', [])
        export_type = data.get('export_type', 'pds')  # 'pds', 'saln', or 'combined'
        
        if not officer_ids:
            return json_error('No officers selected', 400)
        
        result = excel_handler.create_bulk_export(officer_ids, export_type)
        
        if result['success']:
            return jsonify({
                'success': True,
                'filename': result['filename'],
                'download_url': f"/download-excel/{result['filename']}"
            })
        else:
            return json_error(result['error'], 500)
    except Exception as e:
        print(f"Bulk export error: {e}")
        return json_error(str(e), 500)

@app.route('/api/excel/import-pds', methods=['POST'])
@login_required
def import_pds_excel():
    """Import PDS data from Excel file"""
    try:
        officer_id = request.form.get('officer_id')
        
        if 'file' not in request.files:
            return json_error('No file provided', 400)
        
        file = request.files['file']
        if file.filename == '':
            return json_error('No file selected', 400)
        
        if not file.filename.endswith(('.xlsx', '.xls')):
            return json_error('Only Excel files (.xlsx, .xls) are allowed', 400)
        
        # Save uploaded file temporarily
        import tempfile
        temp_dir = tempfile.gettempdir()
        temp_path = os.path.join(temp_dir, secure_filename(file.filename))
        file.save(temp_path)
        
        # Import data
        result = excel_handler.import_pds_from_excel(temp_path, int(officer_id))
        
        # Clean up temp file
        if os.path.exists(temp_path):
            os.remove(temp_path)
        
        if result['success']:
            return jsonify({
                'success': True,
                'message': result['message']
            })
        else:
            return json_error(result['error'], 500)
    except Exception as e:
        print(f"Import PDS error: {e}")
        return json_error(str(e), 500)

@app.route('/api/excel/templates', methods=['GET'])
@login_required
def get_excel_templates():
    """Get list of all Excel templates"""
    try:
        templates = execute_query("SELECT * FROM excel_templates ORDER BY created_date DESC")
        return jsonify(templates)
    except Exception as e:
        print(f"Get templates error: {e}")
        return json_error(str(e), 500)

@app.route('/api/excel/templates/<int:template_id>', methods=['DELETE'])
@login_required
def delete_template(template_id):
    """Delete a custom Excel template"""
    try:
        template = execute_query("SELECT template_file_path FROM excel_templates WHERE id = %s", (template_id,))
        if not template:
            return json_error('Template not found', 404)
        
        # Delete file from disk if it exists
        file_path = template[0].get('template_file_path')
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception as e:
                print(f"Error deleting file: {e}")
        
        # Delete from database
        execute_update("DELETE FROM excel_templates WHERE id = %s", (template_id,))
        
        return jsonify({'success': True, 'message': 'Template deleted successfully'})
    except Exception as e:
        print(f"Delete template error: {e}")
        return json_error(str(e), 500)

@app.route('/api/excel/templates/<int:template_id>', methods=['PUT'])
@login_required
def update_template(template_id):
    """Update template name or details"""
    try:
        data = request.get_json()
        new_name = data.get('template_name', '').strip()
        
        if not new_name:
            return json_error('Template name is required', 400)
        
        execute_update(
            "UPDATE excel_templates SET template_name = %s WHERE id = %s",
            (new_name, template_id)
        )
        
        return jsonify({'success': True, 'message': 'Template updated successfully'})
    except Exception as e:
        print(f"Update template error: {e}")
        return json_error(str(e), 500)

@app.route('/download-excel/<filename>')
@login_required
def download_excel(filename):
    """Download Excel file"""
    try:
        from flask import send_file
        
        filepath = os.path.join(app.config['EXCEL_TEMPLATES_FOLDER'], secure_filename(filename))
        
        # Security check
        excel_folder = os.path.abspath(app.config['EXCEL_TEMPLATES_FOLDER'])
        full_path = os.path.abspath(filepath)
        
        if not full_path.startswith(excel_folder):
            return json_error('Unauthorized', 403)
        
        if not os.path.exists(full_path):
            return json_error('File not found', 404)
        
        return send_file(full_path, as_attachment=True, download_name=filename)
    except Exception as e:
        print(f"Download Excel error: {e}")
        return json_error(str(e), 500)

# ==================== UTILITY ROUTES ====================

@app.route('/api/health')
def health_check():
    """Health check endpoint"""
    return jsonify({'status': 'ok'})

@app.errorhandler(404)
def not_found(error):
    """Handle 404 errors"""
    return render_template('404.html'), 404

@app.errorhandler(500)
def server_error(error):
    """Handle 500 errors"""
    print(f"Server error: {error}")
    return render_template('500.html'), 500

# ==================== START APPLICATION ====================

if __name__ == '__main__':
    print(f"""
    {'='*60}
    Botolan MPS Information System
    {'='*60}
    Starting on http://localhost:{app.config['PORT']}
    Network access: http://<your-pc-ip>:{app.config['PORT']}
    {'='*60}
    """)
    
    try:
        app.run(
            host='0.0.0.0',
            port=app.config['PORT'],
            debug=app.config['DEBUG']
        )
    except Exception as e:
        print(f"Error starting application: {e}")
        print("Make sure XAMPP MySQL is running!")
