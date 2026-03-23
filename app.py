from flask import Flask, render_template, request, redirect, session, url_for, make_response
import pyodbc
import os
import secrets
from dotenv import load_dotenv
from app.utils.password_utils import verify_password, hash_password
from app.utils.logging_setup import log_info, log_error

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', secrets.token_hex(16))
app.config['SESSION_COOKIE_NAME'] = 'my_session'
app.config['SESSION_COOKIE_PATH'] = '/'
app.config['SESSION_COOKIE_DOMAIN'] = None
app.config['SESSION_COOKIE_SECURE'] = False

log_info("[INFO] Executando app.py")

DB_CONNECTION = (
    f"Driver={{{os.environ.get('DB_DRIVER')}}};"
    f"Server={os.environ.get('DB_SERVER')};"
    f"Database={os.environ.get('DB_NAME')};"
    f"Uid={os.environ.get('DB_USER')};"
    f"Pwd={os.environ.get('DB_PASSWORD')};"
    f"TrustServerCertificate={os.environ.get('DB_TRUST_CERT')};"
)

def get_db_connection():
    conn = pyodbc.connect(DB_CONNECTION)
    return conn

def get_user_dashboards(cpf):
    log_info(f"[DEBUG] Buscando dashboards para CPF: {cpf}")
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        log_info("[DEBUG] Conexão com banco estabelecida")
        cursor = conn.cursor()
        cursor.execute("""
            SELECT D.CODIGO, D.NOME, D.URL 
            FROM USER_DASHBOARD_ACCESS UDA
            INNER JOIN SYSTEM_DASHBOARDS D ON UDA.CODIGO_DASH = D.CODIGO
            WHERE UDA.CPF = ? AND D.ATIVO = 1
        """, cpf)
        
        resultados = cursor.fetchall()
        log_info(f"[DEBUG] Resultados brutos do banco: {resultados}")
        
        dashboards = [
            {
                'codigo': row.CODIGO,
                'nome': row.NOME,
                'url': row.URL
            }
            for row in resultados
        ]
        
        log_info(f"[DEBUG] Dashboards encontrados: {[d['codigo'] for d in dashboards]}")
        
        return dashboards
        
    except Exception as e:
        log_error(f"[ERRO CRÍTICO] Falha ao acessar banco: {str(e)}")
        return []
    finally:
        try:
            if cursor:
                cursor.close()
            if conn:
                conn.close()
        except:
            pass

@app.route('/')
def home():
    log_info("[DEBUG] Acessando página inicial")
    return render_template('login.html')

def validate_input(text, min_len=1, max_len=50):
    if not text or not isinstance(text, str):
        return False
    cleaned = text.strip()
    if len(cleaned) < min_len or len(cleaned) > max_len:
        return False
    return True

@app.route('/login', methods=['POST'])
def login():
    response = make_response(render_template('login.html'))
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    
    log_info("\n[DEBUG] --- NOVA TENTATIVA DE LOGIN ---")
    cpf = request.form.get('cpf', '').strip().replace('.', '').replace('-', '')
    senha_fornecida = request.form.get('password', '').strip()
    
    if not validate_input(cpf, 11, 11):
        return render_template('login.html', error="CPF inválido")
    
    if not validate_input(senha_fornecida):
        return render_template('login.html', error="Senha inválida")
    
    log_info(f"[DEBUG] CPF recebido: '{cpf}'")
    
    conn = None
    cursor = None
    try:
        log_info("[DEBUG] Tentando conectar ao banco")
        conn = get_db_connection()
        log_info("[DEBUG] Conexão estabelecida")
        cursor = conn.cursor()
        
        log_info(f"[DEBUG] Executando consulta para CPF: {cpf}")
        cursor.execute("""
            SELECT USUARIO, SENHA, RA_NOME
            FROM USERS_DASHBOARD 
            WHERE USUARIO = ?
        """, cpf)
        
        row = cursor.fetchone()
        
        if row and verify_password(row.SENHA, senha_fornecida):
            log_info("[DEBUG] Login bem-sucedido")
            dashboards = get_user_dashboards(cpf)
            session['dashboards'] = dashboards
            session['cpf'] = row.USUARIO
            session['nome'] = row.RA_NOME if hasattr(row, 'RA_NOME') else ''
            session['autenticado'] = True
            return redirect(url_for('dashboard'))
        else:
            log_error("[ERRO] Usuário ou senha incorretos")
            return render_template('login.html', error="Usuário ou senha incorretos")

    except pyodbc.InterfaceError as e:
        log_error(f"[ERRO CRÍTICO] Falha na conexão ODBC: {str(e)}")
        return render_template('login.html', error="Erro de conexão com o banco de dados")
    except Exception as e:
        log_error(f"[ERRO CRÍTICO] Exceção não tratada: {str(e)}")
        return render_template('login.html', error="Erro interno no sistema")
    finally:
        try:
            if cursor:
                cursor.close()
            if conn:
                conn.close()
        except:
            pass

@app.route('/dashboard')
def dashboard():
    log_info("[DEBUG] Acessando a rota do dashboard")
    if not session.get('autenticado'):
        return redirect(url_for('home'))
    log_info("[DEBUG] Acessando dashboard")
    log_info(f"[DEBUG] Dashboards na sessão: {session.get('dashboards', [])}")
    return render_template('dashboard.html', 
                         dashboards=session.get('dashboards', []))

@app.route('/logout')
def logout():
    log_info("[INFO] Realizando logout")
    session.clear()
    response = make_response(redirect(url_for('home')))
    response.set_cookie('my_session', '', expires=0)
    return response

@app.route('/acessar_dashboard/<codigo>')
def acessar_dashboard(codigo):
    if not session.get('autenticado'):
        return redirect(url_for('home'))
    
    if not validate_input(codigo, 1, 10):
        log_error(f"[ERRO] Código de dashboard inválido: {codigo}")
        return "Dashboard não encontrado", 404
    
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT CODIGO, NOME, URL 
            FROM SYSTEM_DASHBOARDS 
            WHERE CODIGO = ? AND ATIVO = 1
        """, codigo)
        
        row = cursor.fetchone()
        
        if row and row.URL:
            return render_template('dashboard_scr.html', 
                                dashboard_url=row.URL,
                                dashboard_nome=row.NOME)
        
        return "Dashboard não encontrado", 404
        
    except Exception as e:
        log_error(f"[ERRO] Falha ao buscar dashboard: {str(e)}")
        return "Erro ao buscar dashboard", 500
    finally:
        try:
            if cursor:
                cursor.close()
            if conn:
                conn.close()
        except:
            pass
