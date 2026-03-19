import os
import secrets
from datetime import timedelta
import uuid
from dotenv import load_dotenv

load_dotenv()

login_attempts = {}
account_lockouts = {}  # Novo: rastrear bloqueios por usuário
MAX_ATTEMPTS = 3
BASE_LOCKOUT_TIME = 5 * 60  # 5 minutos inicial
MAX_LOCKOUT_TIME = 24 * 60 * 60  # Máximo de 24 horas

ALLOWED_DOMAINS = [
    'app.powerbi.com',
    'powerbi.com',
    'app.powerbi.microsoft.com',
    'powerbi.microsoft.com',
    'analysis.windows.net',
    'wabi-brazil-south-b-primary-api.analysis.windows.net'
]

LOGIN_LIMIT = "20 per minute"
API_LIMIT = "60 per minute"
DASHBOARD_LIMIT = "140 per minute"

CONN_MAIN = (
    f"Driver={{{os.environ.get('DB_DRIVER')}}};"
    f"Server={os.environ.get('DB_SERVER')};"
    f"Database={os.environ.get('DB_NAME')};"
    f"Uid={os.environ.get('DB_USER')};"
    f"Pwd={os.environ.get('DB_PASSWORD')};"
    f"TrustServerCertificate={os.environ.get('DB_TRUST_CERT')};"
    f"Connection Timeout={os.environ.get('DB_CONN_TIMEOUT', '30')};"
    f"Login Timeout={os.environ.get('DB_LOGIN_TIMEOUT', '15')};"
)

CONN_LOCAL = CONN_MAIN

SERVER_START_ID = str(uuid.uuid4())

def configure_app(app):
    """Função para configurar a aplicação Flask com as configurações necessárias"""
    
    app.config['ENV'] = 'production'
    app.secret_key = os.environ.get('SECRET_KEY', secrets.token_hex(16))
    
    app.config['SESSION_TYPE'] = 'filesystem'
    app.config['SESSION_FILE_DIR'] = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'instance', 'flask_session')
    app.config['SESSION_PERMANENT'] = True
    app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(minutes=30)
    app.config['SESSION_COOKIE_NAME'] = 'dashboards_session'
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SECURE'] = False
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['SESSION_REFRESH_EACH_REQUEST'] = True
    app.config['SESSION_USE_SIGNER'] = True
    
    if not os.path.exists(app.config['SESSION_FILE_DIR']):
        os.makedirs(app.config['SESSION_FILE_DIR'], exist_ok=True)
    
    app.config['SERVER_START_ID'] = SERVER_START_ID
    
    app.config['LOG_DIR'] = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'logs')
    if not os.path.exists(app.config['LOG_DIR']):
        try:
            os.makedirs(app.config['LOG_DIR'])
        except Exception as e:
            print(f"Erro ao criar diretório de logs: {e}")
            app.config['LOG_DIR'] = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) 