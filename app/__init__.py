from flask import Flask
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect
from flask_session import Session
from flask_compress import Compress
from werkzeug.middleware.proxy_fix import ProxyFix
import os
import logging
from logging.handlers import RotatingFileHandler

from app.config.config import configure_app
from app.utils.logging_setup import setup_logger

app = Flask(__name__, template_folder='templates')
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1, x_prefix=1)

configure_app(app)

_allowed_origins = [
    origin.strip() for origin in os.environ.get(
        "ALLOWED_ORIGINS", "http://localhost:5500,https://dashboard.oxen.local"
    ).split(",") if origin.strip()
]
CORS(app, resources={r"/*": {"origins": _allowed_origins}}, supports_credentials=True)

compress = Compress()
compress.init_app(app)

app.config['COMPRESS_MIMETYPES'] = [
    'text/html', 
    'text/css', 
    'text/javascript',
    'application/javascript',
    'application/json',
    'application/xml'
]
app.config['COMPRESS_LEVEL'] = 6
app.config['COMPRESS_MIN_SIZE'] = 500

limiter = Limiter(
    app=app,
    key_func=get_remote_address,
    default_limits=["500 per day", "100 per hour"],
    storage_uri=os.environ.get('REDIS_URL', 'redis://redis:6379/0'),
    storage_options={},
    strategy="fixed-window"
)

csrf = CSRFProtect(app)
csrf.exempt("auth.login")
csrf.exempt("dashboard.dashboard")

sess = Session(app)

auth_logger, error_logger = setup_logger()

app.config['ENV'] = 'production'

# Importa as rotas da aplicação
from app.routes import auth, dashboard, admin, security

from app.models.dashboard import atualizar_dashboards, DASHBOARDS

atualizar_dashboards()


if hasattr(security, 'initialize_security_components'):
    security.initialize_security_components()

from app.utils.logging_setup import log_info, log_error
log_info("Aplicação inicializada com sucesso")
 