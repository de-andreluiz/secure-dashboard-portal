import os
from datetime import timedelta
import uuid
from dotenv import load_dotenv

load_dotenv()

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

DB_SCHEMA = os.environ.get('DB_SCHEMA', 'secure_dashboard_portal')

DB_CONFIG = {
    "host": os.environ.get('DB_HOST'),
    "port": int(os.environ.get('DB_PORT', '5432')),
    "dbname": os.environ.get('DB_NAME'),
    "user": os.environ.get('DB_USER'),
    "password": os.environ.get('DB_PASSWORD'),
    "sslmode": os.environ.get('DB_SSLMODE', 'prefer'),
    # Isola as tabelas deste app num schema próprio dentro do banco compartilhado,
    # em vez de misturá-las no "public" junto com outros projetos.
    "options": f"-c search_path={DB_SCHEMA}",
}

DB_CONN_TIMEOUT = int(os.environ.get('DB_CONN_TIMEOUT', '10'))

SERVER_START_ID = str(uuid.uuid4())

def configure_app(app):
    """Função para configurar a aplicação Flask com as configurações necessárias"""
    
    app.config['ENV'] = 'production'

    _secret_key = os.environ.get('SECRET_KEY')
    if not _secret_key:
        raise RuntimeError(
            "SECRET_KEY não configurada. Defina a variável de ambiente SECRET_KEY "
            "(veja .env.example) antes de iniciar a aplicação - sem isso, cada "
            "reinício do processo invalidaria todas as sessões e tokens CSRF "
            "ativos silenciosamente."
        )
    app.secret_key = _secret_key
    
    # Sessão em Redis (compartilhado entre todos os workers/containers) em vez de
    # arquivo local - evita I/O de disco por requisição e permite escalar para
    # mais de uma instância da aplicação sem perder sessões.
    from app.utils.redis_client import redis_client_binary
    app.config['SESSION_TYPE'] = 'redis'
    app.config['SESSION_REDIS'] = redis_client_binary
    app.config['SESSION_KEY_PREFIX'] = 'session:'
    app.config['SESSION_PERMANENT'] = True
    app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(minutes=30)
    app.config['SESSION_COOKIE_NAME'] = 'dashboards_session'
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    # True por padrão (produção normalmente roda atrás de TLS/proxy). Só desligar
    # via SESSION_COOKIE_SECURE=false em .env para testes locais sem HTTPS.
    app.config['SESSION_COOKIE_SECURE'] = os.environ.get('SESSION_COOKIE_SECURE', 'true').lower() != 'false'
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['SESSION_REFRESH_EACH_REQUEST'] = True
    app.config['SESSION_USE_SIGNER'] = True

    app.config['SERVER_START_ID'] = SERVER_START_ID
    
    app.config['LOG_DIR'] = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'logs')
    if not os.path.exists(app.config['LOG_DIR']):
        try:
            os.makedirs(app.config['LOG_DIR'])
        except Exception as e:
            print(f"Erro ao criar diretório de logs: {e}")
            app.config['LOG_DIR'] = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) 