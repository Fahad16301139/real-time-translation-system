"""
Text Ingestion Service
Receives incoming text for translation via REST API
"""
import sys
import os
# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uuid
import logging
from flask import Flask, request, jsonify, send_from_directory, make_response
from flask_cors import CORS
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime

from config import config
from shared.auth import init_jwt, generate_token, validate_user_credentials, get_current_user
from shared.rate_limiter import init_rate_limiter, translation_rate_limit
from shared.message_queue import message_queue
from shared.database import db

# Configure logging
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)
CORS(app)

# Initialize JWT authentication
jwt = init_jwt(app)

# Initialize rate limiter
limiter = init_rate_limiter(app)


@app.route('/test', methods=['GET'])
def test_page():
    """Test page to verify server is working"""
    static_folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'static')
    return send_from_directory(static_folder, 'test.html')

@app.route('/', methods=['GET'])
@app.route('/translate', methods=['GET'])
def index():
    """
    ENDPOINT: Serve the translation web page
    When user visits http://localhost:5001/translate in browser
    Returns the HTML page with translation interface
    """
    import time
    static_folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'static')
    
    # Read the HTML file from disk
    with open(os.path.join(static_folder, 'translate.html'), 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Create response with anti-caching headers
    # This forces browser to always get fresh version (no old cached page)
    resp = make_response(content)
    resp.headers['Content-Type'] = 'text/html; charset=utf-8'
    resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, post-check=0, pre-check=0, max-age=0'
    resp.headers['Pragma'] = 'no-cache'
    resp.headers['Expires'] = 'Thu, 01 Jan 1970 00:00:00 GMT'
    resp.headers['Last-Modified'] = time.strftime('%a, %d %b %Y %H:%M:%S GMT', time.gmtime())
    resp.headers['ETag'] = str(int(time.time()))
    return resp

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'service': 'text-ingestion',
        'timestamp': datetime.utcnow().isoformat()
    }), 200


@app.route('/auth/login', methods=['POST'])
@limiter.limit("10 per minute")  # Rate limit: only 10 login attempts per minute (prevent brute force attacks)
def login():
    """
    ENDPOINT: User login - Get JWT token for authentication
    Browser sends: {"username": "demo_user", "password": "demo_password"}
    Returns: {"token": "eyJ0eXAi..."} if successful
    This token is used for all future requests
    """
    data = request.get_json()
    
    # Validate request has username and password
    if not data or 'username' not in data or 'password' not in data:
        return jsonify({
            'error': 'Missing credentials',
            'message': 'Username and password are required'
        }), 400
    
    username = data['username']
    password = data['password']
    
    # Check if credentials are correct (validates against hardcoded demo_user or database)
    if validate_user_credentials(username, password):
        # Generate JWT token (like a temporary password that expires in 1 hour)
        token = generate_token(username)
        logger.info(f"User {username} authenticated successfully")
        
        return jsonify({
            'message': 'Login successful',
            'token': token,  # Browser saves this and sends with every request
            'user_id': username
        }), 200
    else:
        logger.warning(f"Failed login attempt for user {username}")
        return jsonify({
            'error': 'Invalid credentials',
            'message': 'Username or password is incorrect'
        }), 401


@app.route('/translate', methods=['POST'])
@jwt_required()  # Must be logged in (have valid JWT token)
@translation_rate_limit(limiter)  # Max 60 translations per minute per user
def translate_text():
    """
    ENDPOINT: Main translation endpoint - THE HEART OF THE SYSTEM
    Browser sends: {"text": "Hello", "source_language": "en", "target_language": "de"}
    This service publishes request to Redis queue
    Translation Service (Terminal 2) picks it up and translates
    Returns: {"translation_id": "abc123", "status": "pending"}
    Browser then polls /translation/abc123 to get result
    """
    # Get username from JWT token
    current_user = get_jwt_identity()
    data = request.get_json()
    
    # Validate request has all required fields
    if not data:
        return jsonify({
            'error': 'Invalid request',
            'message': 'Request body is required'
        }), 400
    
    text = data.get('text')  # "Hello, how are you?"
    source_lang = data.get('source_language', 'en')  # Default English
    target_lang = data.get('target_language', 'de')  # Default German
    
    if not text:
        return jsonify({
            'error': 'Missing text',
            'message': 'Text field is required'
        }), 400
    
    if len(text) > config.MAX_LENGTH:
        return jsonify({
            'error': 'Text too long',
            'message': f'Maximum text length is {config.MAX_LENGTH} characters'
        }), 400
    
    # STEP 1: Check Redis cache - already translated this exact text before?
    cached_translation = message_queue.get_cached_translation(text, source_lang, target_lang)
    if cached_translation:
        # Cache hit! Return immediately without going to Translation Service
        logger.info(f"Cache hit for user {current_user}")
        return jsonify({
            'translation_id': str(uuid.uuid4()),
            'translated_text': cached_translation,  # Return cached result instantly
            'source_language': source_lang,
            'target_language': target_lang,
            'cached': True,
            'status': 'completed'
        }), 200
    
    # STEP 2: Not in cache - need to translate
    # Generate unique ID for this translation (like a tracking number)
    translation_id = str(uuid.uuid4())  # Example: "f47ac10b-58cc-4372-a567-0e02b2c3d479"
    
    # STEP 3: Publish to Redis message queue
    # This sends the request to Translation Service (Terminal 2)
    # Uses Pub/Sub pattern - we publish, Translation Service subscribes
    success = message_queue.publish_translation_request(
        translation_id=translation_id,
        text=text,
        source_lang=source_lang,
        target_lang=target_lang,
        user_id=current_user,
        metadata={
            'request_time': datetime.utcnow().isoformat(),
            'client_ip': request.remote_addr
        }
    )
    
    if not success:
        # Redis connection failed
        logger.error(f"Failed to publish translation request {translation_id}")
        return jsonify({
            'error': 'Service unavailable',
            'message': 'Failed to process translation request'
        }), 503
    
    logger.info(f"Translation request {translation_id} published by user {current_user}")
    
    # STEP 4: Tell browser "we got your request, come back later for result"
    # Browser will poll GET /translation/{translation_id} every 2 seconds
    return jsonify({
        'translation_id': translation_id,  # Browser needs this to check status
        'status': 'pending',  # Not done yet, still processing
        'message': 'Translation request received',
        'source_language': source_lang,
        'target_language': target_lang
    }), 202  # HTTP 202 = Accepted (request received but not completed)


@app.route('/translation/<translation_id>', methods=['GET'])
@jwt_required()
def get_translation_status(translation_id):
    """
    ENDPOINT: Check if translation is done (POLLING)
    Browser calls this every 2 seconds: GET /translation/abc123
    Checks MongoDB: Is translation completed yet?
    Returns: {"status": "pending"} or {"status": "completed", "translated_text": "Hallo"}
    This is how browser knows when Translation Service finished the work
    """
    current_user = get_jwt_identity()
    
    # Retrieve translation from MongoDB database
    translation = db.get_translation(translation_id)
    
    if not translation:
        return jsonify({
            'error': 'Not found',
            'message': 'Translation not found'
        }), 404
    
    # Security: Check if this user owns this translation (can't see other users' translations)
    if translation.get('user_id') != current_user:
        return jsonify({
            'error': 'Unauthorized',
            'message': 'Access denied'
        }), 403
    
    # Build response with translation details
    response_data = {
        'translation_id': translation['translation_id'],
        'status': translation.get('status', 'pending'),  # 'pending', 'processing', or 'completed'
        'source_language': translation.get('source_language'),
        'target_language': translation.get('target_language')
    }
    
    # If translation is done, include the translated text
    if translation.get('status') == 'completed':
        response_data['original_text'] = translation.get('original_text')
        response_data['translated_text'] = translation.get('translated_text')  # The result!
    
    # If translation failed, include error message
    if translation.get('error_message'):
        response_data['error_message'] = translation['error_message']
    
    return jsonify(response_data), 200


@app.route('/translations/history', methods=['GET'])
@jwt_required()
def get_translation_history():
    """
    ENDPOINT: Get all past translations for this user
    Returns list of all translations from MongoDB
    Supports pagination (limit=50 means show 50 at a time, skip=0 means start from beginning)
    """
    current_user = get_jwt_identity()
    
    # Get pagination parameters from URL query: /translations/history?limit=50&skip=0
    limit = request.args.get('limit', 50, type=int)  # How many to return
    skip = request.args.get('skip', 0, type=int)  # How many to skip (for page 2, 3, etc)
    
    # Fetch from MongoDB
    translations = db.get_user_translations(current_user, limit=limit, skip=skip)
    
    return jsonify({
        'user_id': current_user,
        'count': len(translations),
        'translations': translations  # Array of translation objects
    }), 200


@app.route('/stats', methods=['GET'])
@jwt_required()
def get_stats():
    """Get system statistics"""
    stats = db.get_translation_stats()
    
    return jsonify({
        'statistics': stats,
        'timestamp': datetime.utcnow().isoformat()
    }), 200


if __name__ == '__main__':
    logger.info(f"Starting Text Ingestion Service on port {config.TEXT_INGESTION_PORT}")
    app.run(
        host='0.0.0.0',
        port=config.TEXT_INGESTION_PORT,
        debug=False
    )

