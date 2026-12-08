"""
Auth Routes Patch for app.py
=============================
Paste this block into app.py after the existing route definitions,
or include it via:  from auth_routes import register_auth_routes
then call:         register_auth_routes(app)

Also add to app.py top:
    from auth_routes import register_auth_routes
    from auth import init_db

And in the __main__ block (before app.run):
    try:
        init_db()
        print("✓ Database initialized")
    except Exception as e:
        print(f"✗ DB init failed: {e} — check DATABASE_URL in .env")

And set a secret key:
    app.secret_key = os.environ.get("SECRET_KEY", "change-me-in-production")
"""

from flask import Blueprint, request, jsonify, session
from auth import register_user, login_user, get_user_by_id

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/api/auth/register', methods=['POST'])
def api_register():
    """Register a new user. Body: {username, email, password, crop_name, plant_date, soil_type}"""
    data = request.json or {}
    result = register_user(
        username=data.get('username', ''),
        email=data.get('email', ''),
        password=data.get('password', ''),
        crop_name=data.get('crop_name', ''),
        plant_date=data.get('plant_date', ''),
        soil_type=data.get('soil_type', ''),
    )
    return jsonify(result), 200 if result['success'] else 400


@auth_bp.route('/api/auth/login', methods=['POST'])
def api_login():
    """Login. Body: {username_or_email, password}"""
    data = request.json or {}
    result = login_user(
        username_or_email=data.get('username_or_email', ''),
        password=data.get('password', '')
    )
    if result['success']:
        session['user_id'] = result['user']['id']
        session.permanent = True
    return jsonify(result), 200 if result['success'] else 401


@auth_bp.route('/api/auth/logout', methods=['POST'])
def api_logout():
    """Logout current user."""
    session.clear()
    return jsonify({'success': True})


@auth_bp.route('/api/auth/me', methods=['GET'])
def api_me():
    """Return current logged-in user."""
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'error': 'Not authenticated'}), 401
    user = get_user_by_id(user_id)
    if not user:
        session.clear()
        return jsonify({'success': False, 'error': 'User not found'}), 401
    return jsonify({'success': True, 'user': {
        'id': user['user_uuid'],
        'username': user['username'],
        'email': user['email'],
        'crop_name': user.get('crop_name'),
        'soil_type': user.get('soil_type'),
        'plant_date': user.get('plant_date'),
    }})


def register_auth_routes(app):
    """Call this in app.py to wire up auth endpoints."""
    app.register_blueprint(auth_bp)