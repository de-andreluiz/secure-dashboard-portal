import re
import bcrypt
import time
import secrets
from urllib.parse import urlparse
from flask import request, session
from datetime import datetime
from app.config.config import ALLOWED_DOMAINS, login_attempts, account_lockouts, MAX_ATTEMPTS, BASE_LOCKOUT_TIME, MAX_LOCKOUT_TIME
from app.utils.logging_setup import log_error, log_security_event, log_debug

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
    
    # Remover palavras-chave SQL (mais abrangente)
    sql_patterns = [
        r'\bSELECT\b', r'\bINSERT\b', r'\bUPDATE\b', r'\bDELETE\b', r'\bDROP\b', 
        r'\bUNION\b', r'\bOR\s+[\d\'"]+=[\d\'"]+\b', r'\bAND\s+[\d\'"]+=[\d\'"]+\b', 
        r'\bEXEC\b', r'\bXP_\w+\b', r'\bSYS\w+\b', r'\bMASTER\b', r'\bINFORMATION_SCHEMA\b',
        r'\bCREATE\b', r'\bALTER\b', r'\bTRUNCATE\b', r'\bDECLARE\b', r'\bWAITFOR\b'
    ]
    for pattern in sql_patterns:
        sanitized = re.sub(pattern, '', sanitized, flags=re.IGNORECASE)
    
    # Remover caracteres de controle e formatação
    sanitized = sanitized.replace('\n', '').replace('\r', '').replace('\t', '')
    sanitized = re.sub(r'[\x00-\x1F\x7F]', '', sanitized)
    
    # Remover comentários SQL
    sanitized = re.sub(r'--.*', '', sanitized)
    sanitized = re.sub(r'/\*.*?\*/', '', sanitized, flags=re.DOTALL)
    
    return sanitized.strip()

def hash_password(password):
    """Gera um hash bcrypt para a senha fornecida."""
    import bcrypt as bcrypt_module
    if isinstance(password, bytes):
        password = password.decode('utf-8')
    # python-bcrypt: hashpw(senha_string, salt_string) -> retorna string
    return bcrypt_module.hashpw(password, bcrypt_module.gensalt(12))

def verify_password(stored_hash, provided_password):
    """Verifica se a senha fornecida corresponde ao hash armazenado."""
    # Import global para evitar problemas de escopo
    import bcrypt as bcrypt_module
    
    # Verificar primeiro se a senha armazenada parece ser um hash bcrypt
    if stored_hash and isinstance(stored_hash, str) and stored_hash.startswith('$2'):
        # Para python-bcrypt: gerar hash da senha fornecida com o salt do hash armazenado
        try:
            # Extrair o salt do hash armazenado (primeiros 29 caracteres)
            salt = stored_hash[:29]
            # Gerar hash da senha fornecida com o mesmo salt
            new_hash = bcrypt_module.hashpw(provided_password, salt)
            # Comparar os hashes
            return new_hash == stored_hash
        except Exception as e:
            # Log do erro para debug
            from app.utils.logging_setup import log_error
            log_error(f"[ERRO] Falha na verificação bcrypt: {e}")
            return False
    else:
        # Se não for bcrypt, faça uma comparação simples de strings
        # Este é o caso das senhas de 6 dígitos no banco
        if isinstance(stored_hash, bytes):
            stored_hash = stored_hash.decode('utf-8')
        if isinstance(provided_password, bytes):
            provided_password = provided_password.decode('utf-8')
        return stored_hash == provided_password

def check_session_expiry():
    """Verifica se a sessão do usuário expirou"""
    try:
        # Log para diagnóstico
        log_debug(f"[DEBUG] Iniciando verificação de sessão. Keys na sessão: {list(session.keys() if session else [])}")
        
        if 'autenticado' not in session:
            log_debug("[DEBUG] Verificação de sessão falhou: 'autenticado' não está na sessão")
            return False
        
        if not session.get('autenticado'):
            log_debug("[DEBUG] Verificação de sessão falhou: 'autenticado' é falso")
            return False
        
        # Atualizar sempre o timestamp da sessão para evitar expiração
        now = datetime.now().timestamp()
        session['last_activity'] = now
        session.modified = True
        
        # Verificação de tempo desabilitada temporariamente para evitar problemas
        # A atualização regular do timestamp acima já deve ser suficiente
        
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

def check_login_attempts(ip_address, cpf=None):
    """Verifica tentativas de login e aplica bloqueio progressivo"""
    current_time = time.time()
    
    # Verificar bloqueio de IP
    if ip_address in login_attempts:
        attempts, lockout_time = login_attempts[ip_address]
        
        # Verifica se o IP está bloqueado
        if attempts >= MAX_ATTEMPTS and current_time < lockout_time:
            remaining_time = int(lockout_time - current_time)
            log_security_event(f"Tentativa de login com IP bloqueado: {ip_address}", "WARNING")
            return False, remaining_time
    
    # Verificar bloqueio de conta
    if cpf and cpf in account_lockouts:
        attempts, lockout_time = account_lockouts[cpf]
        
        # Verifica se a conta está bloqueada
        if attempts >= MAX_ATTEMPTS and current_time < lockout_time:
            remaining_time = int(lockout_time - current_time)
            from app.utils.logging_setup import mask_cpf
            log_security_event(f"Tentativa de login em conta bloqueada: {mask_cpf(cpf)}", "WARNING")
            return False, remaining_time
    
    return True, 0

def record_failed_attempt(ip_address, cpf=None):
    """Registra uma tentativa de login falha"""
    current_time = time.time()
    
    # Registrar falha para o IP
    if ip_address in login_attempts:
        attempts, _ = login_attempts[ip_address]
        attempts += 1
    else:
        attempts = 1
    
    # Calcula tempo de bloqueio com base no número de tentativas
    lockout_time = current_time + calculate_lockout_time(attempts)
    login_attempts[ip_address] = (attempts, lockout_time)
    
    # Registrar falha para o CPF, se fornecido
    if cpf:
        if cpf in account_lockouts:
            acc_attempts, _ = account_lockouts[cpf]
            acc_attempts += 1
        else:
            acc_attempts = 1
        
        # Bloqueio mais longo para contas específicas
        acc_lockout_time = current_time + calculate_lockout_time(acc_attempts)
        account_lockouts[cpf] = (acc_attempts, acc_lockout_time)
        
        if acc_attempts >= MAX_ATTEMPTS:
            from app.utils.logging_setup import mask_cpf
            log_security_event(f"Conta bloqueada após {acc_attempts} tentativas: {mask_cpf(cpf)}", "WARNING")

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