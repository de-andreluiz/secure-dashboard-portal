from flask import render_template, request, redirect, session, url_for, make_response, flash, jsonify
from datetime import datetime
import os

from app import app, limiter
from app.utils.db import connect
from app.config.config import LOGIN_LIMIT, SERVER_START_ID
from app.utils.helpers import sanitize_input, check_login_attempts, record_failed_attempt, validate_input, validate_cpf
from app.utils.password_utils import verify_password
from app.utils.logging_setup import log_info, log_error, mask_cpf
from app.models.dashboard import is_admin

@app.route('/healthz')
@limiter.exempt
def healthz():
    """Healthcheck leve para orquestradores (Docker, k8s) - isento de rate
    limit, já que é chamado com frequência bem maior que qualquer uso humano."""
    return jsonify({"status": "ok"}), 200

@app.route('/')
def home():
    try:
        response = make_response(render_template('login.html'))
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
        return response
    except Exception:
        return "Sistema Dashboards - Entre em <a href='/login'>login</a>"

@app.route("/login", methods=["GET", "POST"])
@limiter.limit(LOGIN_LIMIT)
def login():
    try:
        ip_address = request.remote_addr
        
        if request.method == "POST":
            cpf_formatado = request.form.get('cpf', '').strip()
            
            if not cpf_formatado:
                return render_template('login.html', error="CPF é obrigatório")
                
            cpf_valido, cpf_limpo = validate_input(cpf_formatado.replace('.', '').replace('-', ''), 'cpf')
            
            if not cpf_valido:
                log_error(f"[SEGURANÇA] Tentativa de login com CPF inválido: {mask_cpf(cpf_formatado)}")
                return render_template('login.html', error="CPF inválido")
                
            senha = request.form.get('password', request.form.get('senha', ''))
            
            if not senha:
                return render_template('login.html', error="Senha é obrigatória")
                
            allowed, wait_time = check_login_attempts(ip_address, cpf_limpo)
            
            if not allowed:
                log_info(f"[SEGURANÇA] Login bloqueado por excesso de tentativas para IP: {ip_address}, CPF: {mask_cpf(cpf_limpo)}")
                return render_template('login.html', 
                                    error=f"Muitas tentativas de login. Tente novamente em {wait_time} segundos.")
            
            try:
                conn = connect(timeout=3)
                cursor = conn.cursor()

                cursor.execute("SELECT senha, ra_nome FROM users_dashboard WHERE usuario = %s", (cpf_limpo,))
                user = cursor.fetchone()

                if user and verify_password(user.senha, senha):
                    session.clear()

                    session['autenticado'] = True
                    session['cpf'] = cpf_limpo
                    session['login_time'] = datetime.now().timestamp()
                    session['last_activity'] = datetime.now().timestamp()
                    session['nome'] = user.ra_nome
                    session['server_id'] = SERVER_START_ID
                    session.modified = True
                    
                    log_info(f"[INFO] Login bem-sucedido para CPF: {mask_cpf(cpf_limpo)}")
                    
                    response = redirect(url_for('dashboard'))
                    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
                    return response
                else:
                    record_failed_attempt(ip_address, cpf_limpo)
                    log_info(f"[SEGURANÇA] Tentativa de login inválida para CPF: {mask_cpf(cpf_limpo)}")
                    return render_template('login.html', error="CPF ou senha inválidos.")
                    
            except Exception as e:
                log_error(f"[ERRO] Falha ao verificar login: {str(e)}")
                return render_template('login.html', error="Erro ao verificar credenciais. Tente novamente.")
            finally:
                try:
                    if conn:
                        conn.close()
                except:
                    pass
        
        response = make_response(render_template('login.html'))
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
        return response
    
    except Exception as outer_error:
        log_error(f"[ERRO] Erro no processo de login: {str(outer_error)}")
        return render_template('login.html', error="Erro ao processar a requisição. Tente novamente.")

@app.route('/logout')
def logout():
    log_info("[INFO] Realizando logout do usuário")
    
    cpf = session.get('cpf', 'unknown')
    
    try:
        session.clear()
        session.modified = True
    except Exception as e:
        log_error(f"[ERRO] Falha ao limpar a sessão: {str(e)}")
    
    response = redirect(url_for('home'))
    
    response.delete_cookie(app.config['SESSION_COOKIE_NAME'])
    
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    
    log_info(f"[INFO] Sessão do usuário {cpf} encerrada e cookies removidos")
    return response

@app.route('/api/get-csrf-token', methods=['GET'])
def get_csrf_token():
    """Endpoint para obter o token CSRF atual"""
    if not session.get('autenticado'):
        return jsonify({"error": "Não autenticado"}), 401
        
    from flask_wtf.csrf import generate_csrf
    token = generate_csrf()
    
    log_info("[INFO] Token CSRF fornecido via API")
    return jsonify({"token": token}) 

def verify_login_page_integrity(html_content):
    """
    Verifica a integridade da página de login para garantir que elementos essenciais 
    estejam presentes e não foram manipulados.
    """
    required_elements = [
        '<form id="loginForm"',
        'name="csrf_token"',
        'type="hidden"',
        'id="cpf"',
        'id="password"',
        'nonce=',
        'integrity_check.min.js'
    ]
    
    suspicious_elements = [
        '<iframe',
        'document.cookie',
        'eval(',
        'localStorage',
        'fetch(',
        'ajax(',
        'XMLHttpRequest',
        '<script src="http'
    ]
    
    for element in required_elements:
        if element not in html_content:
            log_error(f"Elemento obrigatório ausente na página de login: {element}")
            return False
            
    for element in suspicious_elements:
        if element in html_content and 'integrity_check' not in element:
            log_error(f"Elemento suspeito encontrado na página de login: {element}")
            return False
            
    return True

def log_security_event(message, level="INFO"):
    """
    Registra eventos de segurança com o nível de severidade especificado
    """
    if level == "WARNING":
        log_error(f"[SEGURANÇA-ALERTA] {message}")
    elif level == "CRITICAL":
        log_error(f"[SEGURANÇA-CRÍTICO] {message}")
    else:
        log_info(f"[SEGURANÇA-INFO] {message}") 