from flask import render_template, redirect, url_for, session, make_response, request, jsonify, Response
import os
import json
import pyodbc
import re
import requests
from markupsafe import escape
import datetime

from app import app, limiter, csrf
from flask_wtf.csrf import validate_csrf
from app.config.config import CONN_LOCAL, DASHBOARD_LIMIT, API_LIMIT
from app.utils.db import get_conn
from app.utils.http import ok, error
from app.utils.csrf import require_csrf
from app.utils.cpf import cpf_variants, only_digits
from app.utils.helpers import check_session_expiry, is_safe_url, validate_input, validate_cpf
from app.utils.logging_setup import log_info, log_error, log_debug, mask_cpf
from app.models.dashboard import get_user_dashboards, DASHBOARDS, atualizar_dashboards, is_admin

requests_session = requests.Session()
from requests.adapters import HTTPAdapter
from requests.packages.urllib3.util.retry import Retry
retries = Retry(
    total=5,
    backoff_factor=0.5,
    status_forcelist=[500, 502, 503, 504, 429],
    allowed_methods=["GET"]
)
requests_session.mount('https://', HTTPAdapter(max_retries=retries))

csrf.exempt('dashboard.dashboard')

@app.route('/dashboard')
@limiter.limit(DASHBOARD_LIMIT)
def dashboard():
    try:
        if not session.get('autenticado'):
            try:
                session.clear()
                session.modified = True
            except:
                pass
                
            response = redirect(url_for('home'))
            response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
            response.headers['Pragma'] = 'no-cache'
            response.headers['Expires'] = '0'
            return response
        
        cpf = session.get('cpf', '')
        if not cpf:
            try:
                session.clear()
            except:
                pass
            return redirect(url_for('home'))
        
        if not re.match(r'^\d{11}$', cpf):
            try:
                session.clear()
            except:
                pass
            return redirect(url_for('home'))
        
        atualizar_dashboards()
        
        nome_usuario = "Usuário"
        is_user_admin = False
        
        try:
            conn = pyodbc.connect(CONN_LOCAL, timeout=3)
            cursor = conn.cursor()
            cursor.execute("SELECT RA_NOME FROM USERS_DASHBOARD WHERE USUARIO = ?", cpf)
            usuario_row = cursor.fetchone()
            if usuario_row:
                nome_usuario = usuario_row.RA_NOME
            
            is_user_admin = is_admin(cpf)
            conn.close()
        except:
            pass
        
        try:
            dashboards = get_user_dashboards(cpf)
            
            try:
                session['dashboards'] = dashboards
                session.modified = True
            except:
                pass
            
            if not dashboards or len(dashboards) == 0:
                return render_template('dashboard.html', 
                                    dashboards=[], 
                                    nome_usuario=nome_usuario,
                                    is_admin=is_user_admin,
                                    no_access=True)
            
            return render_template('dashboard.html', 
                                dashboards=dashboards, 
                                nome_usuario=nome_usuario,
                                is_admin=is_user_admin)
        except Exception as dash_error:
            try:
                log_error(f"[ERRO] Falha ao buscar dashboards: {str(dash_error)}")
            except:
                pass
                
            return render_template('dashboard.html', 
                                dashboards=[], 
                                nome_usuario=nome_usuario,
                                is_admin=is_user_admin,
                                no_access=True)
    except Exception as outer_error:
        return render_template('error.html', message="Erro ao carregar os dashboards. Tente novamente mais tarde.")

@app.route('/diagnostico-dashboard/<codigo>')
def diagnostico_dashboard(codigo):
    """Rota de diagnóstico para verificar problemas com os dashboards"""
    if not session.get('autenticado') or not check_session_expiry():
        return jsonify({"status": "error", "message": "Não autenticado"}), 401
    
    atualizar_dashboards()
    
    resultado = {
        "codigo": codigo,
        "timestamp": str(datetime.datetime.now()),
        "session_valid": bool(session.get('autenticado')),
        "cpf_in_session": bool(session.get('cpf')),
        "dashboards_in_session": bool(session.get('dashboards')),
        "dashboard_in_global": codigo in DASHBOARDS,
        "dashboard_details": None,
        "user_has_access": False,
        "db_check": {}
    }
    
    if codigo in DASHBOARDS:
        dash = DASHBOARDS[codigo]
        resultado["dashboard_details"] = {
            "nome": dash.get('nome'),
            "ativo": dash.get('ativo', False),
            "url": bool(dash.get('url'))
        }
    
    user_dashboards = session.get('dashboards', [])
    user_codes = [d.get('codigo') for d in user_dashboards]
    resultado["dashboard_in_session"] = codigo in user_codes
    
    cpf = session.get('cpf')
    if cpf:
        try:
            conn = pyodbc.connect(CONN_LOCAL, timeout=5)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT 1 FROM USER_DASHBOARD_ACCESS_MANUAL 
                WHERE CPF = ? AND CODIGO_DASH = ?
            """, cpf, codigo)
            
            access_result = cursor.fetchone()
            resultado["user_has_access"] = bool(access_result)
            resultado["db_check"]["access_check"] = "success"
            
            cursor.execute("""
                SELECT NOME, URL, ATIVO 
                FROM SYSTEM_DASHBOARDS
                WHERE CODIGO = ?
            """, codigo)
            
            dash_result = cursor.fetchone()
            if dash_result:
                resultado["db_check"]["dashboard_exists"] = True
                resultado["db_check"]["dashboard_name"] = dash_result.NOME
                resultado["db_check"]["dashboard_active"] = dash_result.ATIVO == 1
                resultado["db_check"]["dashboard_has_url"] = bool(dash_result.URL)
            else:
                resultado["db_check"]["dashboard_exists"] = False
            
            conn.close()
        except Exception as e:
            resultado["db_check"]["error"] = str(e)
    
    if resultado["user_has_access"] and codigo in DASHBOARDS and DASHBOARDS[codigo].get('url'):
        resultado["access_url"] = "/get-dashboard-link/" + codigo
        resultado["proxy_url"] = "/powerbi-proxy/" + codigo
    
    
    return jsonify(resultado)

@app.route('/acessar_dashboard/<codigo>')
def acessar_dashboard(codigo):
    if not session.get('autenticado') or not check_session_expiry():
        log_info("[INFO] Acesso negado: Usuário não autenticado ou sessão expirada")
        return redirect(url_for('home'))

    is_valid, sanitized_codigo = validate_input(codigo, 'string', min_length=1, max_length=50, 
                                       allowed_pattern=r'^[A-Za-z0-9_\-]+$')
    
    if not is_valid:
        log_error(f"[SEGURANÇA] Tentativa de acesso com código de dashboard inválido: {escape(codigo)}")
        return "Código de dashboard inválido", 400
    
    codigo = sanitized_codigo
    log_debug(f"[DEBUG] Tentativa de acesso ao dashboard: {codigo}")
    
    atualizar_dashboards()
    
    dashboard = DASHBOARDS.get(codigo)
    if not dashboard:
        log_debug(f"[DEBUG] Dashboard não encontrado no dicionário DASHBOARDS: {codigo}")
        log_debug(f"[DEBUG] Dashboards disponíveis: {list(DASHBOARDS.keys())}")
        
        try:
            conn = pyodbc.connect(CONN_LOCAL, timeout=5)
            cursor = conn.cursor()
            cursor.execute("SELECT CODIGO, NOME, URL, ATIVO FROM SYSTEM_DASHBOARDS WHERE CODIGO = ?", codigo)
            row = cursor.fetchone()
            
            if row and row.ATIVO == 1:
                log_debug(f"[DEBUG] Dashboard encontrado diretamente no banco: {codigo}")
                dashboard = {
                    'codigo': row.CODIGO,
                    'nome': row.NOME,
                    'url': row.URL,
                    'ativo': row.ATIVO == 1
                }
                conn.close()
            else:
                conn.close()
                log_debug(f"[DEBUG] Dashboard não encontrado no banco ou inativo: {codigo}")
                return render_template('error.html', 
                                    error_title="Dashboard não encontrado",
                                    error_message="O dashboard solicitado não existe ou não está disponível no momento.",
                                    back_url=url_for('dashboard'))
        except Exception as e:
            log_error(f"[ERRO] Falha ao verificar dashboard no banco: {str(e)}")
            return "Dashboard não encontrado", 404
        
    if not dashboard.get('ativo', False):
        log_debug(f"[DEBUG] Tentativa de acesso a dashboard inativo: {codigo}")
        return render_template('error.html', 
                           error_title="Dashboard indisponível",
                           error_message="Este dashboard está temporariamente indisponível.",
                           back_url=url_for('dashboard'))

    cpf = session.get('cpf', '')
    if not cpf:
        log_info(f"[INFO] CPF não encontrado na sessão durante acesso ao dashboard: {codigo}")
        return redirect(url_for('home'))
    
    if not validate_cpf(cpf):
        log_error(f"[SEGURANÇA] CPF inválido na sessão ao acessar dashboard: {mask_cpf(cpf)}")
        session.clear()
        return redirect(url_for('home'))
    
    conn = None
    try:
        conn = pyodbc.connect(CONN_LOCAL, timeout=5)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT 1 FROM USER_DASHBOARD_ACCESS_MANUAL 
            WHERE CPF = ? AND CODIGO_DASH = ?
        """, cpf, codigo)
        
        result = cursor.fetchone()
        if not result:
            log_debug(f"[ALERTA] Tentativa de acesso não autorizado ao dashboard: {codigo} por CPF: {mask_cpf(cpf)}")
            return render_template('error.html', 
                               error_title="Acesso negado",
                               error_message="Você não tem permissão para acessar este dashboard.",
                               back_url=url_for('dashboard'))
            
        log_info(f"[INFO] Acesso autorizado ao dashboard: {codigo} por CPF: {mask_cpf(cpf)}")
    except Exception as e:
        log_error(f"[ERRO] Falha ao verificar permissão para dashboard: {str(e)}")
        return render_template('error.html', 
                           error_title="Erro de sistema",
                           error_message="Ocorreu um erro ao verificar suas permissões. Tente novamente mais tarde.",
                           back_url=url_for('dashboard'))
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass

    dashboard_url = dashboard.get('url')
    log_debug(f"[DEBUG] Acesso ao dashboard: {codigo}")
    
    if not dashboard_url:
        log_debug(f"[DEBUG] URL não configurada para o dashboard: {codigo}")
        return render_template('error.html', 
                           error_title="Dashboard em construção",
                           error_message="Este dashboard ainda está em construção e não possui uma URL configurada.",
                           back_url=url_for('dashboard'))
    
    is_url_valid, _ = validate_input(dashboard_url, 'url')
    if not is_url_valid:
        log_error(f"[SEGURANÇA] URL inválida para dashboard {codigo}: {dashboard_url}")
        return render_template('error.html', 
                           error_title="URL inválida",
                           error_message="A URL configurada para este dashboard é inválida ou insegura.",
                           back_url=url_for('dashboard'))
    
    log_debug(f"[DEBUG] URL do dashboard {codigo} encontrada e validada")
    
    try:
        user_dashboards = get_user_dashboards(cpf)
        session['dashboards'] = user_dashboards
        session.modified = True
        log_info(f"[INFO] Sessão atualizada com dashboards do usuário: {[d.get('codigo') for d in user_dashboards]}")
    except Exception as e:
        log_error(f"[ERRO] Falha ao atualizar sessão com dashboards: {str(e)}")
    
    response = make_response(render_template(
        'dashboard_scr.html', 
        dashboard_nome=escape(dashboard['nome']),
        dashboard_codigo=codigo,
        dashboard_url=dashboard_url
    ))
    
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    
    return response

@app.route('/powerbi-proxy/<codigo>')
def powerbi_proxy(codigo):
    if not session.get('autenticado') or not check_session_expiry():
        log_info("[INFO] Proxy: Usuário não autenticado ou sessão expirada")
        return redirect(url_for('home'))
    
    codigo = escape(codigo)
    log_debug(f"[DEBUG] Tentativa de acesso ao proxy do dashboard: {codigo}")
    
    cpf = session.get('cpf', '')
    if not cpf:
        return redirect(url_for('home'))
    
    atualizar_dashboards()
    
    conn = None
    dashboard_url = None
    is_dashboard_active = False
    
    try:
        conn = pyodbc.connect(CONN_LOCAL, timeout=5)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT 1 FROM USER_DASHBOARD_ACCESS_MANUAL 
            WHERE CPF = ? AND CODIGO_DASH = ?
        """, cpf, codigo)
        
        if not cursor.fetchone():
            log_debug(f"[ALERTA] Tentativa de acesso não autorizado ao proxy do dashboard: {codigo} por CPF: {mask_cpf(cpf)}")
            return render_template('error.html', 
                               error_title="Acesso negado",
                               error_message="Você não tem permissão para acessar este dashboard.",
                               back_url=url_for('dashboard'))
        
        cursor.execute("""
            SELECT URL, ATIVO FROM SYSTEM_DASHBOARDS
            WHERE CODIGO = ?
        """, codigo)
        
        dash_row = cursor.fetchone()
        if dash_row:
            dashboard_url = dash_row.URL
            is_dashboard_active = dash_row.ATIVO == 1
            log_info(f"[INFO] Dashboard {codigo} encontrado no banco: URL={dashboard_url}, Ativo={is_dashboard_active}")
    except Exception as e:
        log_error(f"[ERRO] Falha ao verificar permissão ou dados para proxy do dashboard: {str(e)}")
        return render_template('error.html', 
                           error_title="Erro de sistema",
                           error_message="Ocorreu um erro ao verificar suas permissões. Tente novamente mais tarde.",
                           back_url=url_for('dashboard'))
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass
    
    if dashboard_url is None:
        dashboard = DASHBOARDS.get(codigo)
        if dashboard:
            dashboard_url = dashboard.get('url')
            is_dashboard_active = dashboard.get('ativo', False)
            log_info(f"[INFO] Dashboard {codigo} encontrado na memória global: URL={dashboard_url}, Ativo={is_dashboard_active}")
    
    if not dashboard_url:
        log_debug(f"[DEBUG] URL não encontrada para o dashboard {codigo}")
        return render_template('error.html', 
                           error_title="Dashboard em construção",
                           error_message="Este dashboard ainda está em construção e não possui uma URL configurada.",
                           back_url=url_for('dashboard'))
    
    if not is_dashboard_active:
        log_debug(f"[DEBUG] Tentativa de acesso a dashboard inativo via proxy: {codigo}")
        return render_template('error.html', 
                           error_title="Dashboard indisponível",
                           error_message="Este dashboard está temporariamente indisponível.",
                           back_url=url_for('dashboard'))
    
    if not is_safe_url(dashboard_url, allow_empty=False):
        log_debug(f"[ALERTA] URL não segura para o dashboard {codigo}")
        return render_template('error.html', 
                           error_title="URL inválida",
                           error_message="A URL configurada para este dashboard é inválida ou insegura.",
                           back_url=url_for('dashboard'))
    
    log_debug(f"[DEBUG] Proxy acessando dashboard {codigo}. URL encontrada e validada.")
    
    return redirect(dashboard_url)

@app.route('/get-dashboard-link/<codigo>')
@limiter.limit(API_LIMIT)
def get_dashboard_link(codigo):
    if not session.get('autenticado') or not check_session_expiry():
        log_error("[ERRO] Tentativa de acesso não autenticado à API de dashboard")
        return jsonify({"error": "Não autorizado"}), 401
    
    if not codigo or not isinstance(codigo, str):
        log_error(f"[ERRO] Código de dashboard inválido: {codigo}")
        return jsonify({"error": "Código de dashboard inválido"}), 400
    
    codigo = escape(codigo)
    log_info(f"[INFO] Tentativa de acesso ao link do dashboard: {codigo}")
    
    atualizar_dashboards()
    
    cpf = session.get('cpf')
    if not cpf:
        log_error("[ERRO] CPF não encontrado na sessão")
        return jsonify({"error": "Sessão inválida"}), 401
    
    user_dashboards = session.get('dashboards', [])
    log_info(f"[INFO] Dashboards do usuário na sessão: {[d.get('codigo') for d in user_dashboards]}")
    
    if not user_dashboards or codigo not in [d.get('codigo') for d in user_dashboards]:
        log_info("[INFO] Dashboards não encontrados na sessão ou dashboard específico não encontrado, buscando do banco...")
        user_dashboards = get_user_dashboards(cpf)
        
        try:
            session['dashboards'] = user_dashboards
            session.modified = True
            log_info(f"[INFO] Sessão atualizada com dashboards do banco: {[d.get('codigo') for d in user_dashboards]}")
        except Exception as e:
            log_error(f"[ERRO] Falha ao atualizar sessão: {str(e)}")
    
    conn = None
    try:
        conn = pyodbc.connect(CONN_LOCAL, timeout=5)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT 1 FROM USER_DASHBOARD_ACCESS_MANUAL 
            WHERE CPF = ? AND CODIGO_DASH = ?
        """, cpf, codigo)
        
        result = cursor.fetchone()
        if not result:
            log_error(f"[ERRO] Usuário {mask_cpf(cpf)} não tem permissão para o dashboard {codigo} (verificação direta)")
            return jsonify({"error": "Acesso negado a este dashboard"}), 403
            
        log_info(f"[INFO] Permissão verificada no banco para {codigo}")
    except Exception as e:
        log_error(f"[ERRO] Falha ao verificar permissão diretamente no banco: {str(e)}")
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass
    
    user_dashboard_codes = [d.get('codigo') for d in user_dashboards]
    
    if codigo not in user_dashboard_codes:
        log_error(f"[ERRO] Usuário tentou acessar dashboard não autorizado: {codigo}")
        if codigo in DASHBOARDS and DASHBOARDS[codigo].get('ativo', False) and DASHBOARDS[codigo].get('url'):
            dashboard_url = DASHBOARDS[codigo].get('url')
            log_info(f"[INFO] Usando URL da memória global para {codigo}: {dashboard_url}")
            return jsonify({"url": dashboard_url})
        else:
            return jsonify({"error": "Acesso negado a este dashboard"}), 403
    
    dashboard = None
    for d in user_dashboards:
        if d.get('codigo') == codigo:
            dashboard = d
            break
    
    if not dashboard:
        log_error(f"[ERRO] Dashboard não encontrado: {codigo}")
        if codigo in DASHBOARDS and DASHBOARDS[codigo].get('ativo', False) and DASHBOARDS[codigo].get('url'):
            dashboard_url = DASHBOARDS[codigo].get('url')
            log_info(f"[INFO] Usando URL da memória global para {codigo}: {dashboard_url}")
            return jsonify({"url": dashboard_url})
        else:
            return jsonify({"error": "Dashboard não encontrado"}), 404
    
    dash_em_memoria = DASHBOARDS.get(codigo)
    log_info(f"[INFO] Dashboard em memória: {dash_em_memoria}")
    
    if dash_em_memoria and not dash_em_memoria.get('ativo', False):
        log_error(f"[ERRO] Tentativa de acesso a dashboard inativo via API: {codigo}")
        return jsonify({"error": "Dashboard não disponível no momento"}), 403
        
    dashboard_url = dashboard.get('url', '')
    log_info(f"[INFO] URL do dashboard {codigo}: {dashboard_url}")
    
    if not dashboard_url or not is_safe_url(dashboard_url, allow_empty=False):
        log_error(f"[ERRO] URL de dashboard inválida ou insegura: {dashboard_url}")
        return jsonify({"error": "URL do dashboard inválida"}), 400
    
    log_info(f"[INFO] Acesso autorizado ao dashboard: {codigo}")
    
    return jsonify({"url": dashboard_url})

@app.route('/api/dashboard/<codigo>/usuarios', methods=['GET'])
@limiter.limit(API_LIMIT)
def obter_usuarios_dashboard(codigo):
    """API para buscar usuários que têm acesso a um dashboard específico"""
    
    
    # TEMPORÁRIO: Desabilitar verificação de autenticação para fins de depuração
    
    
    # Verificar se o usuário está autenticado, mas não bloquear se não estiver
    autenticado = session.get('autenticado', False)
    if not autenticado:
        pass
    
    # Verificar se o usuário é administrador, mas não bloquear se não for
    cpf = session.get('cpf', '')
    admin = is_admin(cpf)
    if not admin:
        pass
    
    is_valid, sanitized_codigo = validate_input(codigo, 'string', min_length=1, max_length=50, 
                                    allowed_pattern=r'^[A-Za-z0-9_\-]+$')
    
    if not is_valid:
        return jsonify({"error": "Código de dashboard inválido"}), 400
    
    codigo = sanitized_codigo
    log_info(f"[INFO] Buscando usuários do dashboard {codigo}")
    
    try:
        conn = pyodbc.connect(CONN_LOCAL, timeout=5)
        cursor = conn.cursor()
        
        query = """
            SELECT a.CPF, COALESCE(u.RA_NOME, 'Cadastro não ativo') AS RA_NOME
            FROM USER_DASHBOARD_ACCESS_MANUAL a
            LEFT JOIN USERS_DASHBOARD u ON u.USUARIO = a.CPF
            WHERE a.CODIGO_DASH = ?
            ORDER BY COALESCE(u.RA_NOME, a.CPF)
        """
        
        log_debug(f"[DEBUG] Executando consulta: {query} para código {codigo}")
        cursor.execute(query, codigo)
        
        usuarios = []
        for row in cursor.fetchall():
            cpf_usuario = row[0] if row[0] else ''
            nome_usuario = row[1] if row[1] else 'Cadastro não ativo'
            
            usuarios.append({
                "CPF": cpf_usuario,
                "NOME": nome_usuario
            })
        
        conn.close()
        
        log_info(f"[INFO] Retornando {len(usuarios)} usuários para o dashboard {codigo}")
        
        return jsonify(usuarios)
    
    except Exception as e:
        log_error(f"[ERRO] Falha ao buscar usuários do dashboard {codigo}: {str(e)}")
        import traceback
        stack_trace = traceback.format_exc()
        log_error(f"[ERRO] Stack trace: {stack_trace}")
        return jsonify({"error": "Erro ao buscar usuários", "details": str(e)}), 500

@app.route('/api/dashboard/<codigo>/remover-usuario', methods=['POST'])
@csrf.exempt
@require_csrf
@limiter.limit(API_LIMIT)
def remover_usuario_dashboard(codigo):
    """API para remover um usuário de um dashboard específico"""
    log_info(f"[REMOVER_USUARIO] Iniciando remoção de usuário do dashboard {codigo}")
    log_info(f"[REMOVER_USUARIO] Headers da requisição: {dict(request.headers)}")
    log_info(f"[REMOVER_USUARIO] Método: {request.method}, Content-Type: {request.content_type}")
    
    # Verificar token CSRF - verificar em múltiplos cabeçalhos e no corpo
    csrf_token = None
    # Verificar em vários cabeçalhos possíveis
    for header in ['X-CSRFToken', 'X-CSRF-Token', 'Csrf-Token']:
        if request.headers.get(header):
            csrf_token = request.headers.get(header)
            
            break
    
    # Se não encontrou nos cabeçalhos, procurar no corpo da requisição
    if not csrf_token and request.json:
        csrf_token = request.json.get('csrf_token')

    # CSRF é validado pelo decorator @require_csrf
    
    if not session.get('autenticado') or not check_session_expiry():
        
        return error("Não autenticado", 401)
    
    cpf_admin = session.get('cpf', '')
    if not is_admin(cpf_admin):
        
        return error("Acesso negado. É necessário ser administrador.", 403)
    
    is_valid, sanitized_codigo = validate_input(codigo, 'string', min_length=1, max_length=50, 
                                    allowed_pattern=r'^[A-Za-z0-9_\-]+$')
    
    if not is_valid:
        return error("Código de dashboard inválido", 400)
    
    codigo = sanitized_codigo
    
    dados = request.get_json(silent=True)
    if not dados:
        try:
            dados = request.form.to_dict()
        except Exception:
            dados = {}
    if (not dados) and request.data:
        try:
            dados = json.loads(request.data.decode('utf-8'))
        except Exception:
            pass
    log_info(f"[REMOVER_USUARIO] Dados recebidos: {dados}")
    cpf_usuario = dados.get('cpf')
    if not cpf_usuario:
        log_error("[REMOVER_USUARIO] CPF não fornecido")
        return error("CPF do usuário não fornecido", 400)
    
    log_info(f"[REMOVER_USUARIO] CPF recebido: {mask_cpf(cpf_usuario)}")
    cpf_usuario = only_digits(str(cpf_usuario))
    if len(cpf_usuario) != 11:
        log_error(f"[REMOVER_USUARIO] CPF inválido (tamanho): {mask_cpf(cpf_usuario)} | only_digits_len={len(cpf_usuario)}")
        return error("CPF inválido", 400)
    
    cpf_padded, cpf_stripped = cpf_variants(cpf_usuario)
    log_info(f"[REMOVER_USUARIO] CPF padded: {mask_cpf(cpf_padded)}, stripped: {cpf_stripped}")
    
    try:
        with get_conn(timeout=5) as conn:
            cursor = conn.cursor()
            log_info(f"[REMOVER_USUARIO] Verificando acesso no DB: CPF padded={cpf_padded}, stripped={cpf_stripped}, codigo={codigo}")
            cursor.execute(
                """
                SELECT 1 FROM USER_DASHBOARD_ACCESS_MANUAL 
                WHERE (CPF = ? OR CPF = ?) AND CODIGO_DASH = ?
                """,
                cpf_padded, cpf_stripped, codigo,
            )
            if not cursor.fetchone():
                log_error(f"[REMOVER_USUARIO] Usuário não encontrado no dashboard {codigo}")
                return error("Usuário não tem acesso a este dashboard", 404)
            log_info(f"[REMOVER_USUARIO] Usuário encontrado, prosseguindo com a remoção")
            cursor.execute(
                """
                DELETE FROM USER_DASHBOARD_ACCESS_MANUAL 
                WHERE (CPF = ? OR CPF = ?) AND CODIGO_DASH = ?
                """,
                cpf_padded, cpf_stripped, codigo,
            )
            conn.commit()
            log_info(f"[INFO] Usuário {mask_cpf(cpf_padded)} completamente removido do dashboard {codigo} pelo admin {mask_cpf(cpf_admin)}")
        atualizar_dashboards()
        return ok(message="Usuário removido com sucesso")
    except Exception as e:
        log_error(f"[ERRO] Falha ao remover usuário {mask_cpf(cpf_padded)} do dashboard {codigo}: {str(e)}")
        return error("Erro ao remover usuário", 500, str(e))

@app.route('/api/dashboard/<codigo>/adicionar-usuario', methods=['POST'])
@csrf.exempt
@require_csrf
@limiter.limit(API_LIMIT)
def adicionar_usuario_dashboard(codigo):
    """API para adicionar um usuário a um dashboard específico"""
    log_info(f"[ADICIONAR_USUARIO] Iniciando adição de usuário no dashboard {codigo}")
    try:
        log_info(f"[ADICIONAR_USUARIO] Headers: {dict(request.headers)}")
    except Exception:
        pass
    log_info(f"[ADICIONAR_USUARIO] Metodo={request.method} CT={request.content_type} LenBody={len(request.data) if request.data else 0}")
    try:
        log_info(f"[ADICIONAR_USUARIO] Cookies: {request.cookies}")
    except Exception:
        pass
    
    # Verificar token CSRF - verificar em múltiplos cabeçalhos e no corpo
    csrf_token = None
    # Verificar em vários cabeçalhos possíveis
    for header in ['X-CSRFToken', 'X-CSRF-Token', 'Csrf-Token']:
        if request.headers.get(header):
            csrf_token = request.headers.get(header)
            log_info(f"[DIAGNÓSTICO] Token CSRF encontrado no cabeçalho {header}")
            break
    
    # Se não encontrou nos cabeçalhos, procurar no corpo da requisição
    if not csrf_token and request.json:
        csrf_token = request.json.get('csrf_token')
        if csrf_token:
            log_info("[DIAGNÓSTICO] Token CSRF encontrado no corpo da requisição")
    
    log_info(f"[DIAGNÓSTICO] Token CSRF recebido: {csrf_token is not None}")
    
    # CSRF é validado pelo decorator @require_csrf
    
    # Código original comentado para referência futura
    """
    # Validar manualmente o token CSRF
    if csrf_token:
        try:
            validate_csrf(csrf_token)
            log_info("[DIAGNÓSTICO] Token CSRF validado com sucesso")
        except Exception as e:
            log_error(f"[DIAGNÓSTICO] Erro na validação do token CSRF: {str(e)}")
            # Retornar erro específico de CSRF
            return jsonify({"error": "Token CSRF inválido. Recarregue a página e tente novamente."}), 403
    """
    
    # Autenticação e autorização
    if not session.get('autenticado') or not check_session_expiry():
        log_error("[DIAGNÓSTICO] Usuário não autenticado ou sessão expirada")
        return error("Não autenticado", 401)
    
    cpf_admin = session.get('cpf', '')
    if not is_admin(cpf_admin):
        log_error(f"[DIAGNÓSTICO] Usuário {mask_cpf(cpf_admin)} não é administrador")
        return error("Acesso negado. É necessário ser administrador.", 403)
    
    log_info(f"[ADICIONAR_USUARIO] Admin autenticado: {mask_cpf(cpf_admin)}")
    
    is_valid, sanitized_codigo = validate_input(codigo, 'string', min_length=1, max_length=50, 
                                    allowed_pattern=r'^[A-Za-z0-9_\-]+$')
    
    if not is_valid:
        log_error(f"[ADICIONAR_USUARIO][400] Código de dashboard inválido: original='{codigo}'")
        return error("Código de dashboard inválido", 400)
    
    codigo = sanitized_codigo
    log_info(f"[ADICIONAR_USUARIO] Código sanitizado: {codigo}")
    
    dados = request.get_json(silent=True)
    if not dados:
        try:
            dados = request.form.to_dict()
        except Exception:
            dados = {}
    if (not dados) and request.data:
        try:
            dados = json.loads(request.data.decode('utf-8'))
        except Exception:
            pass
    log_info(f"[ADICIONAR_USUARIO] Dados recebidos: {dados}")
    cpf_usuario = dados.get('cpf')
    if not cpf_usuario:
        log_error(f"[ADICIONAR_USUARIO][400] CPF do usuário não fornecido. Payload={dados}")
        return error("CPF do usuário não fornecido", 400)
    
    cpf_usuario = only_digits(str(cpf_usuario))
    if len(cpf_usuario) != 11:
        log_error(f"[ADICIONAR_USUARIO][400] CPF inválido (tamanho): {mask_cpf(cpf_usuario)} | only_digits_len={len(cpf_usuario)}")
        return error("CPF inválido", 400)
    
    cpf_padded, cpf_stripped = cpf_variants(cpf_usuario)
    log_info(f"[ADICIONAR_USUARIO] CPF normalizado: {mask_cpf(cpf_padded)}")
    
    try:
        with get_conn(timeout=5) as conn:
            cursor = conn.cursor()

            # Verificar estrutura da tabela USER_DASHBOARD_ACCESS_MANUAL
            log_info("[ADICIONAR_USUARIO] Verificando estrutura da tabela USER_DASHBOARD_ACCESS_MANUAL")
            cursor.execute("""
                SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH 
                FROM INFORMATION_SCHEMA.COLUMNS 
                WHERE TABLE_NAME = 'USER_DASHBOARD_ACCESS_MANUAL' AND COLUMN_NAME = 'CODIGO_DASH'
            """)
            coluna = cursor.fetchone()
            if coluna:
                log_info(f"[ADICIONAR_USUARIO] Coluna CODIGO_DASH: {coluna[1]}" + (f"({coluna[2]})" if coluna[2] else ""))
                if coluna[2] and len(codigo) > coluna[2]:
                    log_error(f"[ADICIONAR_USUARIO] ALERTA: Código do dashboard ({len(codigo)} caracteres) excede o tamanho máximo da coluna ({coluna[2]} caracteres)")

            # Verificar se o usuário existe
            log_info(f"[ADICIONAR_USUARIO] Verificando se o usuário {mask_cpf(cpf_usuario)} existe")
            cursor.execute("SELECT 1 FROM USERS_DASHBOARD WHERE USUARIO IN (?, ?)", cpf_padded, cpf_stripped)
            if not cursor.fetchone():
                log_error(f"[ADICIONAR_USUARIO] Usuário {mask_cpf(cpf_usuario)} não encontrado")
                return error("Usuário não encontrado", 404)

            # Verificar se o dashboard existe
            log_info(f"[ADICIONAR_USUARIO] Verificando se o dashboard {codigo} existe")
            cursor.execute("SELECT 1 FROM SYSTEM_DASHBOARDS WHERE CODIGO = ?", codigo)
            if not cursor.fetchone():
                log_error(f"[ADICIONAR_USUARIO] Dashboard {codigo} não encontrado")
                return error("Dashboard não encontrado ou inativo", 404)

            # Verificar se já existe o relacionamento
            log_info(f"[ADICIONAR_USUARIO] Verificando se já existe relacionamento entre {mask_cpf(cpf_usuario)} e {codigo}")
            cursor.execute(
                """
                SELECT 1 FROM USER_DASHBOARD_ACCESS_MANUAL 
                WHERE (CPF = ? OR CPF = ?) AND CODIGO_DASH = ?
                """,
                cpf_padded, cpf_stripped, codigo,
            )

            if cursor.fetchone():
                log_info(f"[ADICIONAR_USUARIO] Relacionamento já existe entre {mask_cpf(cpf_usuario)} e {codigo}")
                return error("Usuário já tem acesso a este dashboard", 409)

            # Inserir o relacionamento
            log_info(f"[ADICIONAR_USUARIO] Inserindo relacionamento: CPF={mask_cpf(cpf_usuario)}, CODIGO_DASH={codigo}, USUARIO_ATRIBUIDOR={mask_cpf(cpf_admin)}")
            try:
                cursor.execute(
                    """
                    INSERT INTO USER_DASHBOARD_ACCESS_MANUAL 
                    (CPF, CODIGO_DASH, DATA_ATRIBUICAO, USUARIO_ATRIBUIDOR, ATIVO)
                    VALUES (?, ?, GETDATE(), ?, 1)
                    """,
                    cpf_padded, codigo, cpf_admin,
                )

                conn.commit()
                log_info(f"[SUCESSO] Usuário {mask_cpf(cpf_usuario)} adicionado ao dashboard {codigo} pelo admin {mask_cpf(cpf_admin)}")

                # Verificar se o registro foi realmente inserido
                cursor.execute(
                    """
                    SELECT 1 FROM USER_DASHBOARD_ACCESS_MANUAL 
                    WHERE (CPF = ? OR CPF = ?) AND CODIGO_DASH = ?
                    """,
                    cpf_padded, cpf_stripped, codigo,
                )

                if cursor.fetchone():
                    log_info(f"[ADICIONAR_USUARIO] Confirmado: registro inserido com sucesso")
                else:
                    log_error(f"[ADICIONAR_USUARIO] ALERTA: Registro não encontrado após inserção")

            except Exception as insert_error:
                log_error(f"[ADICIONAR_USUARIO] Erro específico na inserção: {str(insert_error)}")
                raise insert_error

        atualizar_dashboards()
        return ok(message="Usuário adicionado com sucesso")
    except Exception as e:
        log_error(f"[ERRO] Falha ao adicionar usuário {mask_cpf(cpf_padded)} ao dashboard {codigo}: {str(e)}")
        return error("Erro ao adicionar usuário", 500, str(e))

@app.route('/api/dashboards/listar', methods=['GET'])
@limiter.limit(API_LIMIT)
def listar_dashboards():
    """API para listar todos os dashboards disponíveis no sistema"""
    if not session.get('autenticado') or not check_session_expiry():
        return jsonify({"error": "Não autenticado"}), 401
    
    cpf = session.get('cpf', '')
    if not is_admin(cpf):
        log_error(f"[ERRO] Usuário {mask_cpf(cpf)} tentou acessar API de admin sem permissão")
        return jsonify({"error": "Acesso negado. É necessário ser administrador."}), 403
    
    log_info(f"[INFO] Listando dashboards disponíveis para o administrador {mask_cpf(cpf)}")
    
    try:
        conn = pyodbc.connect(CONN_LOCAL, timeout=10)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT D.CODIGO, D.NOME, D.URL, D.ATIVO, 
                   (SELECT COUNT(*) FROM USER_DASHBOARD_ACCESS_MANUAL 
                    WHERE CODIGO_DASH = D.CODIGO) AS NUM_USUARIOS
            FROM SYSTEM_DASHBOARDS D
            ORDER BY D.NOME
        """)
        
        dashboards = []
        for row in cursor.fetchall():
            dashboards.append({
                "codigo": row.CODIGO,
                "nome": row.NOME,
                "url": row.URL,
                "ativo": row.ATIVO == 1,
                "usuarios": row.NUM_USUARIOS or 0
            })
        
        conn.close()
        
        log_info(f"[INFO] Retornando {len(dashboards)} dashboards")
        return jsonify(dashboards)
        
    except Exception as e:
        log_error(f"[ERRO] Falha ao listar dashboards: {str(e)}")
        import traceback
        stack_trace = traceback.format_exc()
        log_error(f"[ERRO] Stack trace: {stack_trace}")
        return jsonify({"error": "Erro ao listar dashboards", "details": str(e)}), 500

@app.route('/api/diagnostico', methods=['GET'])
def api_diagnostico():
    """API para diagnóstico do ambiente e versões"""
    if not session.get('autenticado') or not check_session_expiry():
        return jsonify({"error": "Não autenticado"}), 401
    
    cpf = session.get('cpf', '')
    if not is_admin(cpf):
        return jsonify({"error": "Acesso negado. É necessário ser administrador."}), 403
    
    import sys
    import platform
    import flask
    import os
    
    info = {
        "python_version": sys.version,
        "platform": platform.platform(),
        "flask_version": flask.__version__,
        "pyodbc_version": pyodbc.version if hasattr(pyodbc, 'version') else "Desconhecido",
        "env_variables": {k: v for k, v in os.environ.items() if k.startswith('FLASK_') or k.startswith('PYTHON')}
    }
    
    try:
        conn = pyodbc.connect(CONN_LOCAL, timeout=5)
        cursor = conn.cursor()
        cursor.execute("SELECT @@version as version")
        row = cursor.fetchone()
        info["sql_server_version"] = row.version if row else "Desconhecido"
        conn.close()
        info["database_connection"] = "OK"
    except Exception as e:
        info["database_connection"] = "ERRO"
        info["database_error"] = str(e)
    
    return jsonify(info)


@app.route('/api/dashboard/<codigo>', methods=['GET'])
@limiter.limit(API_LIMIT)
def obter_dashboard(codigo):
    """API para obter dados de um dashboard específico"""
    if not session.get('autenticado') or not check_session_expiry():
        return jsonify({"error": "Não autenticado"}), 401
    
    cpf = session.get('cpf', '')
    if not is_admin(cpf):
        log_error(f"[ERRO] Usuário {mask_cpf(cpf)} tentou acessar API de dashboard sem permissão")
        return jsonify({"error": "Acesso negado. É necessário ser administrador."}), 403
    
    is_valid, sanitized_codigo = validate_input(codigo, 'string', min_length=1, max_length=50, 
                                allowed_pattern=r'^[A-Za-z0-9_\-]+$')
    
    if not is_valid:
        return jsonify({"error": "Código de dashboard inválido"}), 400
    
    codigo = sanitized_codigo
    
    log_info(f"[INFO] Obtendo dados do dashboard {codigo}")
    
    try:
        conn = pyodbc.connect(CONN_LOCAL, timeout=10)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT D.CODIGO, D.NOME, D.URL, D.ATIVO, 
                   (SELECT COUNT(*) FROM USER_DASHBOARD_ACCESS_MANUAL 
                    WHERE CODIGO_DASH = D.CODIGO) AS NUM_USUARIOS
            FROM SYSTEM_DASHBOARDS D
            WHERE D.CODIGO = ?
        """, codigo)
        
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return jsonify({"error": "Dashboard não encontrado"}), 404
        
        dashboard = {
            "codigo": row.CODIGO,
            "nome": row.NOME,
            "url": row.URL,
            "ativo": row.ATIVO == 1,
            "usuarios": row.NUM_USUARIOS or 0
        }
        
        log_info(f"[INFO] Retornando dados do dashboard {codigo}")
        return jsonify(dashboard)
        
    except Exception as e:
        log_error(f"[ERRO] Falha ao obter dados do dashboard {codigo}: {str(e)}")
        return jsonify({"error": "Erro ao obter dados do dashboard"}), 500

@app.route('/api/dashboard/alternar-status', methods=['POST'])
@require_csrf
@limiter.limit(API_LIMIT)
def alternar_status_dashboard():
    """API para alternar o status de um dashboard (ativar/desativar)"""
    if not session.get('autenticado') or not check_session_expiry():
        return jsonify({"error": "Não autenticado"}), 401
    
    cpf = session.get('cpf', '')
    if not is_admin(cpf):
        log_error(f"[ERRO] Usuário {mask_cpf(cpf)} tentou alternar status de dashboard sem permissão")
        return jsonify({"error": "Acesso negado. É necessário ser administrador."}), 403
    
    dados = request.json
    if not dados:
        return jsonify({"error": "Dados não fornecidos"}), 400
    
    codigo = dados.get('codigo')
    novo_status = dados.get('ativo')
    
    if codigo is None or novo_status is None:
        return jsonify({"error": "Código do dashboard ou status não fornecidos"}), 400
    
    is_valid, sanitized_codigo = validate_input(codigo, 'string', min_length=1, max_length=50, 
                                allowed_pattern=r'^[A-Za-z0-9_\-]+$')
    
    if not is_valid:
        return jsonify({"error": "Código de dashboard inválido"}), 400
    
    codigo = sanitized_codigo
    
    log_info(f"[INFO] Alternando status do dashboard {codigo} para {'ativo' if novo_status else 'inativo'}")
    
    try:
        conn = pyodbc.connect(CONN_LOCAL, timeout=10)
        cursor = conn.cursor()
        
        cursor.execute("SELECT 1 FROM SYSTEM_DASHBOARDS WHERE CODIGO = ?", codigo)
        if not cursor.fetchone():
            conn.close()
            return jsonify({"error": "Dashboard não encontrado"}), 404
        
        cursor.execute("""
            UPDATE SYSTEM_DASHBOARDS 
            SET ATIVO = ?, 
                ULTIMA_ATUALIZACAO = GETDATE(),
                USUARIO_ATUALIZADOR = ?
            WHERE CODIGO = ?
        """, 1 if novo_status else 0, cpf, codigo)
        
        conn.commit()
        log_info(f"[INFO] Dashboard {codigo} {'ativado' if novo_status else 'desativado'} pelo admin {mask_cpf(cpf)}")
        
        atualizar_dashboards()
        
        return jsonify({"success": True, "message": f"Dashboard {codigo} {'ativado' if novo_status else 'desativado'} com sucesso"})
        
    except Exception as e:
        log_error(f"[ERRO] Falha ao alternar status do dashboard {codigo}: {str(e)}")
        return jsonify({"error": "Erro ao alternar status do dashboard"}), 500

@app.route('/api/dashboard/criar', methods=['POST'])
@require_csrf
@limiter.limit(API_LIMIT)
def criar_dashboard():
    """API para criar um novo dashboard"""
    if not session.get('autenticado') or not check_session_expiry():
        return jsonify({"error": "Não autenticado"}), 401
    
    cpf = session.get('cpf', '')
    if not is_admin(cpf):
        log_error(f"[ERRO] Usuário {mask_cpf(cpf)} tentou criar dashboard sem permissão")
        return jsonify({"error": "Acesso negado. É necessário ser administrador."}), 403
    
    dados = request.json
    if not dados:
        return jsonify({"error": "Dados não fornecidos"}), 400
    
    nome = dados.get('nome')
    url = dados.get('url', '')
    ativo = dados.get('ativo', True)
    
    if not nome:
        return jsonify({"error": "Nome do dashboard não fornecido"}), 400
    
    is_valid_nome, sanitized_nome = validate_input(nome, 'string', min_length=1, max_length=100)
    if not is_valid_nome:
        return jsonify({"error": "Nome de dashboard inválido"}), 400
    
    is_valid_url = True
    sanitized_url = url
    if url:
        is_valid_url, sanitized_url = validate_input(url, 'url')
        if not is_valid_url:
            return jsonify({"error": "URL inválida"}), 400
    
    nome = sanitized_nome
    url = sanitized_url
    
    log_info(f"[INFO] Criando novo dashboard: {nome}")
    
    try:
        conn = pyodbc.connect(CONN_LOCAL, timeout=10)
        cursor = conn.cursor()
        
        codigo_base = re.sub(r'[^A-Za-z0-9]', '', nome).upper()
        if not codigo_base:
            codigo_base = "DASHBOARD"
        
        codigo = codigo_base
        num = 1
        
        while True:
            cursor.execute("SELECT 1 FROM SYSTEM_DASHBOARDS WHERE CODIGO = ?", codigo)
            if not cursor.fetchone():
                break
            
            codigo = f"{codigo_base}{num}"
            num += 1
            
            if num > 100:
                conn.close()
                return jsonify({"error": "Não foi possível gerar um código único para o dashboard"}), 500
        
        cursor.execute("""
            INSERT INTO SYSTEM_DASHBOARDS 
            (CODIGO, NOME, URL, ATIVO, DATA_CRIACAO, USUARIO_ATUALIZADOR)
            VALUES (?, ?, ?, ?, GETDATE(), ?)
        """, codigo, nome, url, 1 if ativo else 0, cpf)
        
        conn.commit()
        log_info(f"[INFO] Dashboard {codigo} criado pelo admin {mask_cpf(cpf)}")
        
        atualizar_dashboards()
        
        return jsonify({
            "success": True, 
            "message": "Dashboard criado com sucesso",
            "codigo": codigo
        })
        
    except Exception as e:
        log_error(f"[ERRO] Falha ao criar dashboard: {str(e)}")
        return jsonify({"error": "Erro ao criar dashboard"}), 500

@app.route('/api/dashboard/atualizar', methods=['POST'])
@require_csrf
@limiter.limit(API_LIMIT)
def atualizar_dashboard():
    """API para atualizar um dashboard existente"""
    if not session.get('autenticado') or not check_session_expiry():
        log_error("[ERRO] Tentativa de atualizar dashboard sem autenticação")
        return jsonify({"error": "Não autenticado"}), 401
    
    cpf = session.get('cpf', '')
    if not is_admin(cpf):
        log_error(f"[ERRO] Usuário {mask_cpf(cpf)} tentou atualizar dashboard sem permissão")
        return jsonify({"error": "Acesso negado. É necessário ser administrador."}), 403
    
    try:
        dados = request.json
        log_info(f"[INFO] Dados recebidos na atualização: {dados}")
    except Exception as e:
        log_error(f"[ERRO] Falha ao processar JSON da requisição: {str(e)}")
        return jsonify({"error": "Dados inválidos ou malformados"}), 400
    
    if not dados:
        log_error("[ERRO] Nenhum dado fornecido para atualização")
        return jsonify({"error": "Dados não fornecidos"}), 400
    
    codigo = dados.get('codigo')
    nome = dados.get('nome')
    url = dados.get('url', '')
    ativo = dados.get('ativo')
    
    log_info(f"[INFO] Tentativa de atualização - Código: '{codigo}', Nome: '{nome}', URL: '{url}', Ativo: {ativo}")
    
    if not codigo or not nome:
        log_error(f"[ERRO] Dados obrigatórios não fornecidos - Código: {codigo}, Nome: {nome}")
        return jsonify({"error": "Código e nome do dashboard são obrigatórios"}), 400
    
    is_valid_codigo, sanitized_codigo = validate_input(codigo, 'string', min_length=1, max_length=50, 
                                      allowed_pattern=r'^[A-Za-z0-9_\-]+$')
    if not is_valid_codigo:
        log_error(f"[ERRO] Código de dashboard inválido: {codigo}")
        return jsonify({"error": "Código de dashboard inválido"}), 400
    
    is_valid_nome, sanitized_nome = validate_input(nome, 'string', min_length=1, max_length=100)
    if not is_valid_nome:
        log_error(f"[ERRO] Nome de dashboard inválido: {nome}")
        return jsonify({"error": "Nome de dashboard inválido"}), 400
    
    is_valid_url = True
    sanitized_url = url
    if url:
        is_valid_url, sanitized_url = validate_input(url, 'url')
        if not is_valid_url:
            log_error(f"[ERRO] URL inválida: {url}")
            return jsonify({"error": "URL inválida"}), 400
    
    codigo = sanitized_codigo
    nome = sanitized_nome
    url = sanitized_url
    
    log_info(f"[INFO] Atualizando dashboard {codigo}")
    
    try:
        conn = pyodbc.connect(CONN_LOCAL, timeout=10)
        cursor = conn.cursor()
        
        cursor.execute("SELECT 1 FROM SYSTEM_DASHBOARDS WHERE CODIGO = ?", codigo)
        if not cursor.fetchone():
            log_error(f"[ERRO] Dashboard não encontrado: {codigo}")
            conn.close()
            return jsonify({"error": "Dashboard não encontrado"}), 404
        
        query = """
            UPDATE SYSTEM_DASHBOARDS 
            SET NOME = ?, 
                URL = ?, 
                ATIVO = ?,
                ULTIMA_ATUALIZACAO = GETDATE(),
                USUARIO_ATUALIZADOR = ?
            WHERE CODIGO = ?
        """
        
        if isinstance(ativo, bool):
            ativo_valor = 1 if ativo else 0
        elif isinstance(ativo, (int, float)):
            ativo_valor = 1 if ativo else 0
        elif isinstance(ativo, str):
            ativo_valor = 1 if ativo.lower() in ('true', '1', 'yes', 'sim', 't', 'y', 's') else 0
        else:
            ativo_valor = 1
        
        log_info(f"[INFO] Executando query de atualização - Nome: {nome}, URL: {url}, Ativo: {ativo_valor}, Código: {codigo}")
        cursor.execute(query, nome, url, ativo_valor, cpf, codigo)
        
        conn.commit()
        log_info(f"[INFO] Dashboard {codigo} atualizado pelo admin {mask_cpf(cpf)}")
        
        atualizar_dashboards()
        
        return jsonify({
            "success": True, 
            "message": "Dashboard atualizado com sucesso"
        })
        
    except Exception as e:
        log_error(f"[ERRO] Falha ao atualizar dashboard {codigo}: {str(e)}")
        import traceback
        stack_trace = traceback.format_exc()
        log_error(f"[ERRO] Stack trace: {stack_trace}")
        return jsonify({"error": "Erro ao atualizar dashboard", "details": str(e)}), 500 