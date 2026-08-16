import re
import bcrypt
import time
import json
import secrets
from urllib.parse import urlparse
from flask import request, session
from datetime import datetime
from app.config.config import ALLOWED_DOMAINS, MAX_ATTEMPTS, BASE_LOCKOUT_TIME, MAX_LOCKOUT_TIME
from app.utils.logging_setup import log_error, log_security_event, log_debug
from app.utils.redis_client import redis_client

def is_safe_url(url, allow_empty=False):
    """Verifica se uma URL é segura e permitida"""
    if url is None or url == "":
        return allow_empty
    
    url = url.strip()
    
    if not url:
        return allow_empty
    
    try:
        result = urlparse(url)
        
        # Verificar se a URL tem um esquema e autoridade
        if not all([result.scheme, result.netloc]):
            return False
            
        # Verificar se o esquema é http ou https apenas
        if result.scheme not in ['http', 'https']:
            return False
            
        # Verificar se a URL não contém caracteres potencialmente maliciosos
        if re.search(r'[\<\>\"\'\%\{\}\[\]\|\\^\`]', url):
            return False
            
        # Verificar se o domínio está na lista de domínios permitidos
        allowed = False
        for domain in ALLOWED_DOMAINS:
            if domain in result.netloc:
                allowed = True
                break
                
        if 'analysis.windows.net' in result.netloc:
            allowed = True
            
        return allowed
    except Exception as e:
        log_error(f"[ERRO] Falha ao validar URL: {str(e)}")
        return False

def sanitize_input(input_string):
    """Sanitiza uma string de entrada para evitar ataques de injeção"""
    if input_string is None:
        return ""
    
    # Converter para string se não for
    if not isinstance(input_string, str):
        try:
            input_string = str(input_string)
        except Exception:
            return ""
    
    # Limitar tamanho para prevenir ataques de DOS
    input_string = input_string[:1000]
    
    # Remover caracteres potencialmente perigosos
    sanitized = re.sub(r'[<>"\'&;(){}[\]\\]', '', input_string)
    
    # Remover todos os tipos de espaços em branco antes e depois
    sanitized = sanitized.strip()

    # Nota: proteção contra SQL injection vem das queries parametrizadas
    # (psycopg2, placeholders %s), não de filtrar palavras aqui - uma blacklist
    # de palavras-chave é contornável e só corrompe entradas legítimas que
    # contenham essas palavras (nomes, buscas). Esta função cuida apenas de
    # normalização/tamanho e de caracteres de controle.

    # Remover caracteres de controle e formatação
    sanitized = sanitized.replace('\n', '').replace('\r', '').replace('\t', '')
    sanitized = re.sub(r'[\x00-\x1F\x7F]', '', sanitized)

    return sanitized.strip()

def hash_password(password):
    """Gera um hash bcrypt para a senha fornecida."""
    import bcrypt
    if isinstance(password, str):
        password = password.encode('utf-8')
    return bcrypt.hashpw(password, bcrypt.gensalt(12)).decode('utf-8')

def verify_password(stored_hash, provided_password):
    """Verifica se a senha fornecida corresponde ao hash armazenado. Só aceita bcrypt."""
    if not stored_hash or not isinstance(stored_hash, str) or not stored_hash.startswith('$2'):
        return False

    import bcrypt
    try:
        if isinstance(provided_password, str):
            provided_password = provided_password.encode('utf-8')
        return bcrypt.checkpw(provided_password, stored_hash.encode('utf-8'))
    except Exception as e:
        from app.utils.logging_setup import log_error
        log_error(f"[ERRO] Falha na verificação bcrypt: {e}")
        return False

SESSION_IDLE_TIMEOUT = 1800  # 30 minutos - mesmo valor usado em app/routes/security.py (api_ping)

def check_session_expiry():
    """Verifica se a sessão do usuário expirou por inatividade."""
    try:
        # Log para diagnóstico
        log_debug(f"[DEBUG] Iniciando verificação de sessão. Keys na sessão: {list(session.keys() if session else [])}")

        if 'autenticado' not in session:
            log_debug("[DEBUG] Verificação de sessão falhou: 'autenticado' não está na sessão")
            return False

        if not session.get('autenticado'):
            log_debug("[DEBUG] Verificação de sessão falhou: 'autenticado' é falso")
            return False

        now = datetime.now().timestamp()
        last_activity = session.get('last_activity', now)

        if now - last_activity > SESSION_IDLE_TIMEOUT:
            log_debug(f"[DEBUG] Sessão expirada por inatividade ({int(now - last_activity)}s)")
            session.clear()
            return False

        session['last_activity'] = now
        session.modified = True

        return True
    except Exception as e:
        log_error(f"[ERRO] Exceção na verificação de sessão: {str(e)}")
        # Em caso de erro, retornar True para evitar logout desnecessário
        return True

def calculate_lockout_time(attempts):
    """Calcula tempo de bloqueio progressivo baseado no número de tentativas"""
    # Implementar bloqueio exponencial: 5min, 10min, 20min, 40min...
    # Limitar ao máximo de 24 horas
    return min(BASE_LOCKOUT_TIME * (2 ** (attempts - MAX_ATTEMPTS)), MAX_LOCKOUT_TIME)

def _get_attempts(key):
    """Lê (tentativas, timestamp_de_desbloqueio) do Redis para uma chave de bloqueio."""
    raw = redis_client.get(key)
    if not raw:
        return None
    attempts, lockout_time = json.loads(raw)
    return attempts, lockout_time

def check_login_attempts(ip_address, cpf=None):
    """Verifica tentativas de login e aplica bloqueio progressivo.

    Usa Redis (compartilhado entre todos os workers/processos do Gunicorn) em vez de
    memória local, para que o limite de tentativas valha de fato para o servidor como
    um todo, não por worker.
    """
    current_time = time.time()

    try:
        # Verificar bloqueio de IP
        ip_data = _get_attempts(f"login_attempts:ip:{ip_address}")
        if ip_data:
            attempts, lockout_time = ip_data
            if attempts >= MAX_ATTEMPTS and current_time < lockout_time:
                remaining_time = int(lockout_time - current_time)
                log_security_event(f"Tentativa de login com IP bloqueado: {ip_address}", "WARNING")
                return False, remaining_time

        # Verificar bloqueio de conta
        if cpf:
            cpf_data = _get_attempts(f"login_attempts:cpf:{cpf}")
            if cpf_data:
                attempts, lockout_time = cpf_data
                if attempts >= MAX_ATTEMPTS and current_time < lockout_time:
                    remaining_time = int(lockout_time - current_time)
                    from app.utils.logging_setup import mask_cpf
                    log_security_event(f"Tentativa de login em conta bloqueada: {mask_cpf(cpf)}", "WARNING")
                    return False, remaining_time

        return True, 0
    except Exception as e:
        log_error(f"[ERRO] Falha ao consultar Redis para bloqueio de login: {e}")
        return True, 0

def record_failed_attempt(ip_address, cpf=None):
    """Registra uma tentativa de login falha, persistindo no Redis."""
    current_time = time.time()

    try:
        ip_key = f"login_attempts:ip:{ip_address}"
        ip_data = _get_attempts(ip_key)
        attempts = (ip_data[0] + 1) if ip_data else 1

        lockout_time = current_time + calculate_lockout_time(attempts)
        redis_client.set(ip_key, json.dumps([attempts, lockout_time]), ex=MAX_LOCKOUT_TIME)

        if cpf:
            cpf_key = f"login_attempts:cpf:{cpf}"
            cpf_data = _get_attempts(cpf_key)
            acc_attempts = (cpf_data[0] + 1) if cpf_data else 1

            acc_lockout_time = current_time + calculate_lockout_time(acc_attempts)
            redis_client.set(cpf_key, json.dumps([acc_attempts, acc_lockout_time]), ex=MAX_LOCKOUT_TIME)

            if acc_attempts >= MAX_ATTEMPTS:
                from app.utils.logging_setup import mask_cpf
                log_security_event(f"Conta bloqueada após {acc_attempts} tentativas: {mask_cpf(cpf)}", "WARNING")
    except Exception as e:
        log_error(f"[ERRO] Falha ao registrar tentativa de login no Redis: {e}")

def generate_nonce():
    """Gera um nonce aleatório para usar com CSP"""
    return secrets.token_hex(16)

def check_suspicious_activity(user_id, action, ip_address):
    """Monitora atividades suspeitas"""
    suspicious = False
    reason = ""
    
    # Verificar múltiplos IPs
    # Verificar ações rápidas demais
    # Verificar padrões anormais
    
    if suspicious:
        log_security_event(f"Atividade suspeita detectada: {user_id}, {action}, {ip_address} - Razão: {reason}", "ERROR")
        return True
    
    return False

def validate_cpf(cpf):
    """Valida se uma string é um CPF válido no formato correto"""
    if not cpf or not isinstance(cpf, str):
        return False
    
    # Remover caracteres não numéricos
    cpf_numerico = re.sub(r'[^\d]', '', cpf)
    
    # Verificar se tem 11 dígitos
    if len(cpf_numerico) != 11:
        return False
    
    # Verificar se todos os dígitos são iguais
    if len(set(cpf_numerico)) == 1:
        return False
        
    # Implementação do algoritmo de validação de CPF
    # Validar o primeiro dígito verificador
    soma = 0
    for i in range(9):
        soma += int(cpf_numerico[i]) * (10 - i)
    resto = soma % 11
    digito1 = 0 if resto < 2 else 11 - resto
    
    if digito1 != int(cpf_numerico[9]):
        return False
        
    # Validar o segundo dígito verificador
    soma = 0
    for i in range(10):
        soma += int(cpf_numerico[i]) * (11 - i)
    resto = soma % 11
    digito2 = 0 if resto < 2 else 11 - resto
    
    return digito2 == int(cpf_numerico[10])

def validate_input(input_value, input_type, min_length=None, max_length=None, allowed_pattern=None):
    """
    Valida uma entrada com base no tipo esperado e critérios adicionais
    
    Args:
        input_value: Valor a ser validado
        input_type: Tipo esperado ('string', 'int', 'float', 'cpf', 'email', 'url')
        min_length: Comprimento mínimo para strings
        max_length: Comprimento máximo para strings
        allowed_pattern: Expressão regular para validação adicional
        
    Returns:
        tuple: (is_valid, sanitized_value)
    """
    if input_value is None:
        return False, None
        
    # Sanitização básica para todos os tipos
    if isinstance(input_value, str):
        sanitized = sanitize_input(input_value)
    else:
        sanitized = input_value
        
    # Validação por tipo
    if input_type == 'string':
        if not isinstance(sanitized, str):
            return False, None
            
        if min_length and len(sanitized) < min_length:
            return False, None
            
        if max_length and len(sanitized) > max_length:
            sanitized = sanitized[:max_length]
            
        if allowed_pattern and not re.match(allowed_pattern, sanitized):
            return False, None
            
        return True, sanitized
        
    elif input_type == 'int':
        try:
            result = int(sanitized)
            return True, result
        except (ValueError, TypeError):
            return False, None
            
    elif input_type == 'float':
        try:
            result = float(sanitized)
            return True, result
        except (ValueError, TypeError):
            return False, None
            
    elif input_type == 'cpf':
        if not isinstance(sanitized, str):
            return False, None
            
        cpf_limpo = re.sub(r'[^\d]', '', sanitized)
        if validate_cpf(cpf_limpo):
            return True, cpf_limpo
        return False, None
        
    elif input_type == 'email':
        if not isinstance(sanitized, str):
            return False, None
            
        email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if re.match(email_pattern, sanitized):
            return True, sanitized
        return False, None
        
    elif input_type == 'url':
        if is_safe_url(sanitized, allow_empty=False):
            return True, sanitized
        return False, None
        
    return False, None 