import os
import logging
from logging.handlers import RotatingFileHandler

def setup_logger():
    """Configura os loggers da aplicação"""
    try:
        log_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'logs')
        if not os.path.exists(log_dir):
            try:
                os.makedirs(log_dir)
            except Exception:
                log_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

        formatter = logging.Formatter(
            '%(asctime)s - %(levelname)s - %(message)s',
            '%Y-%m-%d %H:%M:%S'
        )
        
        try:
            file_handler = RotatingFileHandler(
                os.path.join(log_dir, 'auth.log'),
                maxBytes=5 * 1024 * 1024,
                backupCount=5,
                encoding='utf-8',
                delay=True
            )
            file_handler.setFormatter(formatter)
        except Exception:
            file_handler = logging.NullHandler()
        
        logger = logging.getLogger('auth_logger')
        logger.setLevel(logging.WARNING)
        
        if logger.handlers:
            logger.handlers.clear()
        
        logger.addHandler(file_handler)
        
        try:
            error_handler = RotatingFileHandler(
                os.path.join(log_dir, 'error.log'),
                maxBytes=5 * 1024 * 1024,
                backupCount=5,
                encoding='utf-8',
                delay=True
            )
            error_handler.setFormatter(formatter)
            error_handler.setLevel(logging.ERROR)
        except Exception:
            error_handler = logging.NullHandler()
        
        error_logger = logging.getLogger('error_logger')
        error_logger.setLevel(logging.ERROR)
        
        if error_logger.handlers:
            error_logger.handlers.clear()
        
        error_logger.addHandler(error_handler)
        
        root_logger = logging.getLogger()
        root_level = logging.DEBUG
        root_logger.setLevel(root_level)
        
        if root_logger.handlers:
            root_logger.handlers.clear()
        
        try:
            app_handler = RotatingFileHandler(
                os.path.join(log_dir, 'app.log'),
                maxBytes=5 * 1024 * 1024,
                backupCount=5,
                encoding='utf-8',
                delay=True
            )
            app_handler.setFormatter(formatter)
            app_handler.setLevel(logging.DEBUG)
            root_logger.addHandler(app_handler)
        except Exception:
            root_logger.addHandler(logging.NullHandler())
        
        return logger, error_logger
    except Exception:
        null_logger = logging.getLogger('null_logger')
        null_logger.addHandler(logging.NullHandler())
        return null_logger, null_logger

def log_debug(message):
    """Registra uma mensagem de debug no log"""
    logging.debug(message)

def log_info(message):
    """Registra uma mensagem de informação no log"""
    logging.info(message)

def log_error(message):
    """Registra uma mensagem de erro no log"""
    logging.error(message)

def mask_cpf(cpf):
    """Mascara parcialmente um CPF para segurança nos logs"""
    if not cpf or len(cpf) < 11:
        return "CPF_INVALIDO"
    return cpf[:3] + "***" + cpf[-2:]

def log_security_event(message, level="INFO"):
    """Registra eventos de segurança em log separado"""
    try:
        auth_logger = logging.getLogger('auth_logger')
        error_logger = logging.getLogger('error_logger')
        
        if level.upper() == "ERROR":
            error_logger.error(f"[SEGURANÇA] {message}")
        else:
            auth_logger.warning(f"[SEGURANÇA] {message}")
    except Exception:
        pass 