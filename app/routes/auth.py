from flask import render_template, request, redirect, session, url_for, make_response, flash, jsonify
from datetime import datetime, timedelta
import pyodbc
import secrets
import os
import hashlib

from app import app, limiter
from app.config.config import CONN_LOCAL, LOGIN_LIMIT, SERVER_START_ID
from app.utils.helpers import sanitize_input, check_login_attempts, record_failed_attempt, validate_input, validate_cpf
from app.utils.password_utils import verify_password, hash_password
from app.utils.logging_setup import log_info, log_error, mask_cpf
from app.models.dashboard import is_admin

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
                conn = pyodbc.connect(CONN_LOCAL, timeout=3)
                cursor = conn.cursor()
                
                cursor.execute("SELECT SENHA, RA_NOME FROM USERS_DASHBOARD WHERE USUARIO = ?", cpf_limpo)
                user = cursor.fetchone()
                
                if user and verify_password(user.SENHA, senha):
                    if user.SENHA and not user.SENHA.startswith('$2'):
                        try:
                            senha_hash = hash_password(senha)
                            cursor.execute("""
                                UPDATE USERS_DASHBOARD 
                                SET SENHA = ?
                                WHERE USUARIO = ?
                            """, senha_hash, cpf_limpo)
                            conn.commit()
                            log_info(f"[SEGURANÇA] Senha migrada para bcrypt: {mask_cpf(cpf_limpo)}")
                        except Exception as migrate_error:
                            log_error(f"[ERRO] Falha na migração de senha para {mask_cpf(cpf_limpo)}: {migrate_error}")
                    
                    session.clear()
                    
                    session['autenticado'] = True
                    session['cpf'] = cpf_limpo
                    session['login_time'] = datetime.now().timestamp()
                    session['last_activity'] = datetime.now().timestamp()
                    session['nome'] = user.RA_NOME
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

@app.route('/esqueci-senha', methods=['GET', 'POST'])
def esqueci_senha():
    if request.method == 'POST':
        cpf = request.form.get('cpf', '').strip().replace('.', '').replace('-', '')
        
        try:
            conn = pyodbc.connect(CONN_LOCAL)
            cursor = conn.cursor()
            
            cursor.execute("SELECT RA_NOME FROM USERS_DASHBOARD WHERE USUARIO = ?", cpf)
            user = cursor.fetchone()
            
            if user:
                token = secrets.token_hex(16)
                expiracao = datetime.now() + timedelta(hours=24)
                
                cursor.execute("""
                    UPDATE USERS_DASHBOARD
                    SET TOKEN_RESET_SENHA = ?,
                        DATA_EXPIRACAO_TOKEN = ?
                    WHERE USUARIO = ?
                """, token, expiracao, cpf)
                
                conn.commit()
                
                reset_link = url_for('reset_senha', token=token, _external=True)
                
                return render_template('token_enviado.html', nome=user.RA_NOME, reset_link=reset_link)
            else:
                return render_template('esqueci_senha.html', error="CPF não encontrado")
                
        except Exception as e:
            log_error(f"[ERRO] Falha ao processar solicitação de redefinição: {str(e)}")
            return render_template('esqueci_senha.html', error="Erro ao processar solicitação")
    
    return render_template('esqueci_senha.html')

@app.route('/reset-senha/<token>', methods=['GET', 'POST'])
def reset_senha(token):
    if request.method == 'POST':
        nova_senha = request.form.get('nova_senha')
        confirmar_senha = request.form.get('confirmar_senha')
        
        if nova_senha != confirmar_senha:
            return render_template('reset_senha.html', token=token, error="As senhas não coincidem")
        
        try:
            conn = pyodbc.connect(CONN_LOCAL)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT USUARIO FROM USERS_DASHBOARD
                WHERE TOKEN_RESET_SENHA = ? AND DATA_EXPIRACAO_TOKEN > ?
            """, token, datetime.now())
            
            user = cursor.fetchone()
            
            if user:
                cursor.execute("""
                    UPDATE USERS_DASHBOARD
                    SET SENHA = ?,
                        TOKEN_RESET_SENHA = NULL,
                        DATA_EXPIRACAO_TOKEN = NULL,
                        ULTIMA_ALTERACAO_SENHA = ?
                    WHERE USUARIO = ?
                """, hash_password(nova_senha), datetime.now(), user.USUARIO)
                
                conn.commit()
                return redirect(url_for('login', reset_success=True))
            else:
                return render_template('reset_senha.html', token=token, error="Token inválido ou expirado")
                
        except Exception as e:
            log_error(f"[ERRO] Falha ao redefinir senha: {str(e)}")
            return render_template('reset_senha.html', token=token, error="Erro ao redefinir senha")
    
    try:
        conn = pyodbc.connect(CONN_LOCAL)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT 1 FROM USERS_DASHBOARD
            WHERE TOKEN_RESET_SENHA = ? AND DATA_EXPIRACAO_TOKEN > ?
        """, token, datetime.now())
        
        if cursor.fetchone():
            return render_template('reset_senha.html', token=token)
        else:
            return render_template('token_invalido.html')
            
    except Exception as e:
        log_error(f"[ERRO] Falha ao verificar token: {str(e)}")
        return render_template('token_invalido.html') 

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