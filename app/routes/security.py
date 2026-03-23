import secrets
import re
import hashlib
import os
import json
import time
from flask import request, Response, abort, session, jsonify
from app import app, limiter, csrf
from app.utils.helpers import generate_nonce, check_session_expiry
from app.utils.logging_setup import log_security_event, log_error, log_info, log_debug
from app.utils.firmware_validator import FirmwareValidator, validate_system_integrity, create_system_baseline, async_validate_system
from werkzeug.http import parse_accept_header
from importlib import import_module
import datetime

CRITICAL_FILES = {}

JS_HASH_MAP = {
    'scripts.min.js': None,
    'integrity_check.min.js': None,
    'integrity_guard.min.js': None,
    'monitor_security.min.js': None,
    'configuracao.min.js': None
}

firmware_validator = FirmwareValidator()

firmware_baseline_created = False
SECURITY_INIT_DONE = False
HASH_UPDATE_INTERVAL_SEC = 3600
JS_HASH_UPDATE_INTERVAL_SEC = 3600
_last_hash_update_ts = 0
_last_js_hash_update_ts = 0
_hash_update_in_progress = False

def initialize_firmware_baseline():
    global firmware_baseline_created
    try:
        if firmware_validator.baseline and firmware_validator.baseline.get('system_info'):
            firmware_baseline_created = True
            return
        
        baseline = create_system_baseline()
        if baseline and baseline.get('system_info'):
            log_info(f"Baseline de firmware criada com sucesso. Monitorando {len(baseline['system_info'].get('file_hashes', {}))} arquivos críticos.")
            firmware_baseline_created = True
        else:
            log_error("Falha ao criar baseline de firmware.")
    except Exception as e:
        log_error(f"Erro ao inicializar baseline de firmware: {str(e)}")

def calculate_file_hash(filepath):
    """Calcula o hash SHA-256 de um arquivo"""
    sha256_hash = hashlib.sha256()
    try:
        with open(filepath, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()
    except Exception as e:
        log_error(f"Erro ao calcular hash para {filepath}: {str(e)}")
        return None

def update_critical_files_hashes():
    """Atualiza os hashes dos arquivos críticos"""
    root_dir = app.root_path
    files_to_monitor = [
        os.path.join(root_dir, 'static', 'dist', 'js', 'scripts.min.js'),
        os.path.join(root_dir, 'static', 'dist', 'js', 'integrity_check.min.js'),
        os.path.join(root_dir, 'static', 'js', 'jquery-3.6.0.min.js'),
        os.path.join(root_dir, 'templates', 'login.html'),
    ]
    
    for filepath in files_to_monitor:
        file_hash = calculate_file_hash(filepath)
        if file_hash:
            CRITICAL_FILES[filepath] = {
                'hash': file_hash,
                'last_checked': datetime.datetime.now().timestamp()
            }

def update_js_hash_map():
    """Atualiza os hashes dos arquivos JavaScript críticos"""
    global JS_HASH_MAP
    
    js_dir = os.path.join(app.root_path, 'static', 'dist', 'js')
    
    for script_name in JS_HASH_MAP.keys():
        script_path = os.path.join(js_dir, script_name)
        if os.path.exists(script_path):
            JS_HASH_MAP[script_name] = calculate_file_hash(script_path)
        else:
            log_error(f"Arquivo JavaScript não encontrado: {script_path}")

def initialize_security_components_once():
    global SECURITY_INIT_DONE, _last_hash_update_ts, _last_js_hash_update_ts
    if SECURITY_INIT_DONE:
        return
    try:
        update_critical_files_hashes()
        _last_hash_update_ts = datetime.datetime.now().timestamp()
    except Exception:
        pass
    try:
        update_js_hash_map()
        _last_js_hash_update_ts = datetime.datetime.now().timestamp()
    except Exception:
        pass
    try:
        initialize_firmware_baseline()
    except Exception:
        pass
    SECURITY_INIT_DONE = True

@app.before_request
def security_checks():
    """Realiza verificações de segurança antes de processar a requisição"""
    if request.path.startswith('/static/'):
        return
        
    if not SECURITY_INIT_DONE:
        try:
            initialize_security_components_once()
        except Exception:
            pass

    nonce = secrets.token_hex(16)
    request.csp_nonce = nonce
    
    current_time = datetime.datetime.now().timestamp()
    global _last_hash_update_ts, _hash_update_in_progress
    if (current_time - _last_hash_update_ts) > HASH_UPDATE_INTERVAL_SEC and not _hash_update_in_progress:
        _hash_update_in_progress = True
        try:
            update_critical_files_hashes()
            _last_hash_update_ts = current_time
        except Exception:
            pass
        finally:
            _hash_update_in_progress = False
    
    if request.method != 'GET' and not request.path.startswith('/powerbi-proxy/'):
        origin = request.headers.get('Origin', '')
        referer = request.headers.get('Referer', '')
        
        allowed_origins_raw = os.getenv(
            "ALLOWED_ORIGINS",
            "http://localhost:5500,https://dashboard.oxen.local"
        )
        allowed_origins = [
            origin.strip() for origin in allowed_origins_raw.split(",") if origin.strip()
        ]
        
        if not origin and not referer:
            pass
        else:
            origin_valid = False
            for allowed in allowed_origins:
                if origin == allowed or (referer and referer.startswith(allowed)):
                    origin_valid = True
                    break
                    
            if not origin_valid:
                log_security_event(f"Solicitação com origem inválida: {origin} - {referer}", "WARNING")
                abort(403, "Origem inválida")
            
    if request.method == 'POST' and request.headers.get('Content-Type', '').startswith('application/x-www-form-urlencoded'):
        content_length = request.headers.get('Content-Length', 0)
        try:
            if int(content_length) > 10 * 1024 * 1024:
                log_security_event(f"Solicitação muito grande: {content_length} bytes", "WARNING")
                abort(413, "Solicitação muito grande")
        except ValueError:
            pass
            
    user_agent = request.headers.get('User-Agent', '')
    if user_agent and (len(user_agent) < 10 or 'python' in user_agent.lower() or 'curl' in user_agent.lower()):
        log_security_event(f"User-Agent suspeito: {user_agent}", "INFO")
        
    accept = request.headers.get('Accept', '')
    if accept and '*/*' in accept:
        common_browser_patterns = [
            "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8",
            "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "*/*"
        ]
        
        is_common_pattern = any(accept == pattern for pattern in common_browser_patterns)
        has_common_prefix = accept.startswith("text/html,application/xhtml+xml,application/xml;q=0.9,")
        
        if not is_common_pattern and not has_common_prefix:
            log_security_event(f"Cabeçalho Accept suspeito: {accept}", "WARNING")
        
    forwarded_for = request.headers.get('X-Forwarded-For', '')
    if forwarded_for and ',' in forwarded_for:
        log_security_event(f"Múltiplos proxies detectados: {forwarded_for}", "INFO")

@app.after_request
def add_security_headers(response):
    headers_to_remove = [
        'Server',
        'X-Powered-By',
        'X-AspNet-Version',
        'X-AspNetMvc-Version'
    ]
    
    for header in headers_to_remove:
        if header in response.headers:
            del response.headers[header]
    
    nonce = getattr(request, 'csp_nonce', secrets.token_hex(16))
    
    csp = (
        "default-src 'self'; "
        f"script-src 'self' 'nonce-{nonce}' http://*.powerbi.com https://*.powerbi.com https://*.microsoft.com; "
        "style-src 'self' 'unsafe-inline' http://fonts.googleapis.com https://fonts.googleapis.com; "
        "img-src 'self' data: http://*.powerbi.com https://*.powerbi.com https://*.microsoft.com; "
        "font-src 'self' http://fonts.gstatic.com https://fonts.gstatic.com; "
        "connect-src 'self' http://*.powerbi.com https://*.powerbi.com https://*.microsoft.com; "
        "frame-src 'self' http://*.powerbi.com https://*.powerbi.com https://*.microsoft.com; "
        "frame-ancestors 'self'; "
        "form-action 'self'; "
        "base-uri 'self'; "
        "object-src 'none'; "
        "block-all-mixed-content; "
        "/* upgrade-insecure-requests desativado para permitir HTTP */"
    )
    
    response.headers['Content-Security-Policy'] = csp
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['X-XSS-Protection'] = '1; mode=block'
   
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    
    response.headers['Permissions-Policy'] = (
        "accelerometer=(), "
        "autoplay=(), "
        "camera=(), "
        "document-domain=(), "
        "encrypted-media=(), "
        "fullscreen=self, "
        "geolocation=(), "
        "gyroscope=(), "
        "magnetometer=(), "
        "microphone=(), "
        "midi=(), "
        "payment=(), "
        "picture-in-picture=(), "
        "publickey-credentials-get=(), "
        "sync-xhr=self, "
        "usb=(), "
        "xr-spatial-tracking=()"
    )
    
    if not request.path.startswith('/static/'):
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    
    response.headers['X-Frame-Options'] = 'DENY'
    
    if hasattr(request, 'request_id'):
        response.headers['X-Request-ID'] = request.request_id
    
    return response

@app.before_request
def check_csrf_protection():
    """Verifica a proteção CSRF para requisições que alteram dados"""
    if request.method in ['POST', 'PUT', 'DELETE', 'PATCH']:
        if not request.path.startswith('/api/') and not request.path.startswith('/powerbi-proxy/') and not request.path == '/dashboard':
            if not request.headers.get('X-CSRFToken') and not request.form.get('csrf_token'):
                log_security_event(f"Tentativa de requisição sem token CSRF: {request.path}", "WARNING")
                abort(403, "Token CSRF ausente")

@limiter.request_filter
def exempt_proxy_route():
    path = request.path
    return path.startswith('/powerbi-proxy/')

@app.route('/api/ping', methods=['GET'])
@limiter.limit("60 per minute")
def api_ping():
    """Endpoint para atualizar o timestamp da sessão, prevenindo expiração"""
    try:
        if not session.get('autenticado'):
            log_error("[ERRO] Tentativa de ping sem autenticação")
            return jsonify({"status": "error", "message": "Não autenticado"}), 401
            
        xhr_header = request.headers.get('X-Requested-With', '')
        if not xhr_header or xhr_header != 'XMLHttpRequest':
            log_debug(f"[DEBUG] Ping sem header XHR apropriado: {xhr_header}")
            
        if not check_session_expiry():
            log_error(f"[ERRO] Ping com sessão expirada")
            return jsonify({"status": "error", "message": "Sessão expirada"}), 401
        
        current_time = datetime.datetime.now().timestamp()
        old_time = session.get('last_activity', 0)
        time_diff = current_time - old_time if old_time else 0
        
        session['last_activity'] = current_time
        session.modified = True
        
        log_debug(f"[DEBUG] Ping bem-sucedido, sessão atualizada: {current_time}")
        
        return jsonify({
            "status": "success", 
            "message": "Sessão atualizada",
            "timestamp": current_time,
            "previous_timestamp": old_time,
            "time_diff_seconds": time_diff,
            "session_remaining": 1800 - time_diff if time_diff < 1800 else 0
        }), 200
    except Exception as e:
        log_error(f"[ERRO] Falha no endpoint de ping: {str(e)}")
        return jsonify({"status": "error", "message": "Erro interno"}), 500

@app.route('/api/verify-integrity', methods=['POST'])
@limiter.limit("20 per minute")
def verify_integrity():
    """Endpoint para verificar a integridade do frontend"""
    try:
        referer_url = request.headers.get('Referer', '')
        is_login_page = '/login' in referer_url or referer_url.endswith('/')
        
        if not is_login_page and not session.get('autenticado'):
            log_security_event("Tentativa de verificação de integridade sem autenticação", "WARNING")
            return jsonify({"valid": False, "error": "Não autenticado"}), 401
            
        xhr_header = request.headers.get('X-Requested-With', '')
        if not xhr_header or xhr_header != 'XMLHttpRequest':
            log_security_event("Verificação de integridade sem header XHR", "WARNING")
            return jsonify({"valid": False, "error": "Requisição inválida"}), 400
            
        data = request.get_json()
        if not data:
            return jsonify({"valid": False, "error": "Dados inválidos"}), 400
            
        client_timestamp = data.get('timestamp')
        client_checksum = data.get('checksum')
        client_ua = data.get('userAgent', '')
        
        server_time = time.time() * 1000
        if abs(server_time - client_timestamp) > 300000:
            log_security_event(f"Timestamp de verificação de integridade suspeito: {client_timestamp}", "WARNING")
            return jsonify({"valid": False, "error": "Timestamp inválido"}), 400
            
        current_hashes = {}
        for filepath, data in CRITICAL_FILES.items():
            current_hash = calculate_file_hash(filepath)
            if current_hash and current_hash != data['hash']:
                log_security_event(f"Arquivo crítico modificado: {filepath}", "CRITICAL")
                return jsonify({"valid": False, "error": "Integridade comprometida"}), 400
            current_hashes[os.path.basename(filepath)] = current_hash
                
        client_info = {
            "timestamp": client_timestamp,
            "user_agent": client_ua,
            "ip": request.remote_addr,
            "session_id": session.get('session_id', 'nenhum'),
            "checksum": client_checksum
        }
        log_info(f"Verificação de integridade: {json.dumps(client_info)}")
        
        return jsonify({
            "valid": True, 
            "timestamp": int(server_time)
        })
    except Exception as e:
        log_error(f"Erro na verificação de integridade: {str(e)}")
        return jsonify({"valid": False, "error": "Erro interno"}), 500

@app.route('/api/js-loader/<script_name>', methods=['POST'])
@limiter.limit("60 per minute")
def load_javascript(script_name):
    """Endpoint para carregar JavaScript dinamicamente com verificação de hash"""
    if not session.get('autenticado') and script_name != 'integrity_check.min.js':
        log_security_event("Tentativa de carregar script sem autenticação", "WARNING")
        return jsonify({"status": "error", "message": "Não autenticado"}), 401
    
    if script_name not in JS_HASH_MAP:
        log_security_event(f"Tentativa de carregar script não autorizado: {script_name}", "WARNING")
        return jsonify({"status": "error", "message": "Script não autorizado"}), 403
    
    client_hash = request.json.get('hash')
    server_hash = JS_HASH_MAP.get(script_name)
    
    if not server_hash:
        log_error(f"Hash do servidor não disponível para {script_name}")
        return jsonify({"status": "error", "message": "Erro interno do servidor"}), 500
    
    if client_hash and client_hash != server_hash:
        log_security_event(f"Hash incompatível para script {script_name}: {client_hash} vs {server_hash}", "CRITICAL")
        return jsonify({"status": "error", "message": "Integridade do script comprometida"}), 403
    
    script_path = os.path.join(app.root_path, 'static', 'dist', 'js', script_name)
    
    try:
        with open(script_path, 'r', encoding='utf-8') as f:
            script_content = f.read()
    except Exception as e:
        log_error(f"Erro ao ler arquivo de script {script_name}: {str(e)}")
        return jsonify({"status": "error", "message": "Erro ao carregar script"}), 500
    
    response_data = {
        "status": "success",
        "hash": server_hash,
        "code": script_content,
        "timestamp": datetime.datetime.now().timestamp()
    }
    
    log_info(f"Script {script_name} carregado dinamicamente")
    return jsonify(response_data)

@app.route('/api/js-hash/<script_name>', methods=['GET'])
@limiter.limit("60 per minute")
def get_js_hash(script_name):
    """Endpoint para obter o hash atual de um arquivo JavaScript"""
    if script_name not in JS_HASH_MAP:
        return jsonify({"status": "error", "message": "Script não autorizado"}), 403
    
    server_hash = JS_HASH_MAP.get(script_name)
    if not server_hash:
        update_js_hash_map()
        server_hash = JS_HASH_MAP.get(script_name)
        
        if not server_hash:
            return jsonify({"status": "error", "message": "Hash não disponível"}), 404
    
    return jsonify({
        "status": "success",
        "hash": server_hash,
        "script": script_name,
        "timestamp": datetime.datetime.now().timestamp()
    })

@app.route('/api/firmware-check', methods=['POST'])
@limiter.limit("10 per minute")
def check_firmware_integrity():
    """Endpoint para verificar a integridade do firmware/ambiente de execução"""
    if not session.get('autenticado') or session.get('nivel_acesso', 0) < 2:
        log_security_event("Tentativa não autorizada de verificação de firmware", "WARNING")
        return jsonify({"status": "error", "message": "Não autorizado"}), 403
    
    token = request.headers.get('X-CSRF-Token') or request.json.get('csrf_token')
    if not token or not csrf.validate_csrf(token):
        log_security_event("Tentativa de verificação de firmware sem token CSRF válido", "WARNING")
        return jsonify({"status": "error", "message": "Token CSRF inválido"}), 403
    
    xhr_header = request.headers.get('X-Requested-With', '')
    if not xhr_header or xhr_header != 'XMLHttpRequest':
        log_security_event("Verificação de firmware sem header XHR", "WARNING")
        return jsonify({"status": "error", "message": "Requisição inválida"}), 400
    
    global firmware_baseline_created
    if not firmware_baseline_created:
        initialize_firmware_baseline()
        if not firmware_baseline_created:
            return jsonify({
                "status": "error", 
                "message": "Baseline de firmware não inicializada"
            }), 500
    
    # Função para processar resultados da validação
    def handle_validation_result(result):
        if result.get('valid', False):
            log_info("Verificação de firmware concluída: Sistema íntegro")
        else:
            discrepancies = result.get('discrepancies', [])
            log_security_event(
                f"Validação de firmware falhou: {len(discrepancies)} discrepâncias encontradas", 
                "CRITICAL"
            )
            
            for d in discrepancies:
                d_type = d.get('type', 'unknown')
                detail = d.get('path', d.get('key', d.get('process', 'N/A')))
                log_security_event(f"Discrepância de firmware: {d_type} - {detail}", "WARNING")
    
    try:
        # Iniciar validação assíncrona para verificações completas
        if session.get('nivel_acesso', 0) >= 3:
            # Para administradores, iniciar verificação assíncrona completa
            async_validate_system(callback=handle_validation_result)
            
            # Retornar resposta imediata
            return jsonify({
                "status": "success", 
                "message": "Verificação completa iniciada em segundo plano",
                "async": True
            })
        else:
            # Para usuários normais, realizar verificação rápida síncrona
            result = firmware_validator.validate_system()
            
            # Processar resultados
            handle_validation_result(result)
            
            # Retornar resultado
            return jsonify({
                "status": "success",
                "valid": result.get('valid', False),
                "timestamp": result.get('timestamp', datetime.datetime.now().isoformat()),
                "discrepancies_count": len(result.get('discrepancies', [])),
                "details": result.get('discrepancies', []) if session.get('nivel_acesso', 0) >= 3 else None
            })
    
    except Exception as e:
        log_error(f"Erro ao verificar integridade do firmware: {str(e)}")
        return jsonify({
            "status": "error",
            "message": "Erro durante a verificação do firmware"
        }), 500

@app.route('/api/firmware-baseline', methods=['POST'])
@limiter.limit("3 per hour")
def recreate_firmware_baseline():
    """Endpoint para recriar a baseline do firmware (apenas admin nível 3)"""
    if not session.get('autenticado') or session.get('nivel_acesso', 0) < 3:
        log_security_event("Tentativa não autorizada de recriar baseline de firmware", "WARNING")
        return jsonify({"status": "error", "message": "Não autorizado"}), 403
    
    token = request.headers.get('X-CSRF-Token') or request.json.get('csrf_token')
    if not token or not csrf.validate_csrf(token):
        log_security_event("Tentativa de recriar baseline de firmware sem token CSRF válido", "WARNING")
        return jsonify({"status": "error", "message": "Token CSRF inválido"}), 403
    
    try:
        baseline = create_system_baseline()
        
        if baseline and baseline.get('system_info'):
            global firmware_baseline_created
            firmware_baseline_created = True
            
            log_security_event(
                f"Baseline de firmware recriada por {session.get('usuario')} ({session.get('id_usuario')})",
                "CRITICAL"
            )
            
            return jsonify({
                "status": "success",
                "message": "Baseline de firmware recriada com sucesso",
                "timestamp": baseline.get('created_at', datetime.datetime.now().isoformat()),
                "monitored_files": len(baseline.get('system_info', {}).get('file_hashes', {}))
            })
        else:
            log_error("Falha ao recriar baseline de firmware")
            return jsonify({
                "status": "error",
                "message": "Falha ao recriar baseline de firmware"
            }), 500
    
    except Exception as e:
        log_error(f"Erro ao recriar baseline de firmware: {str(e)}")
        return jsonify({
            "status": "error",
            "message": "Erro ao recriar baseline de firmware"
        }), 500

def initialize_security_components():
    """Inicializa componentes de segurança antes da primeira requisição"""
    update_critical_files_hashes()
    
    update_js_hash_map()
    
    import threading
    threading.Thread(target=initialize_firmware_baseline).start()

@app.route('/api/security-violation', methods=['POST'])
@limiter.limit("30 per minute")
def report_security_violation():
    """Endpoint para receber relatórios de violações de segurança do frontend"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({"status": "error", "message": "Dados inválidos"}), 400
            
        error_id = data.get('errorId', 'unknown')
        timestamp = data.get('timestamp', time.time() * 1000)
        severity = data.get('severity', 'medium')
        user_agent = data.get('userAgent', request.headers.get('User-Agent', 'unknown'))
        
        client_info = {
            "error_id": error_id,
            "timestamp": timestamp,
            "severity": severity,
            "user_agent": user_agent,
            "ip": request.remote_addr,
            "path": request.headers.get('Referer', ''),
            "session_id": session.get('session_id', 'none'),
            "authenticated": bool(session.get('autenticado', False)),
            "user_id": session.get('id_usuario', 'none')
        }
        
        log_level = "CRITICAL" if severity == "high" else "WARNING"
        log_security_event(
            f"Violação de segurança frontend: {error_id} ({severity})", 
            log_level,
            extra_data=client_info
        )
        
        return ('', 204)
    except Exception as e:
        log_error(f"Erro ao processar relatório de violação: {str(e)}")
        return ('', 204)