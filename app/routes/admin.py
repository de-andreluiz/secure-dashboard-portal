from flask import render_template, session, jsonify, request, flash, redirect, url_for, make_response
import pyodbc
import secrets
from markupsafe import escape
import re
import json
import datetime

from app import app, limiter
from app.config.config import CONN_LOCAL, API_LIMIT
from app.utils.helpers import sanitize_input, check_session_expiry, is_safe_url, validate_input, validate_cpf
from app.utils.logging_setup import log_info, log_error, log_debug, log_security_event, mask_cpf
from app.models.dashboard import is_admin, atualizar_dashboards, DASHBOARDS

@app.route('/configuracao', methods=['GET', 'POST'])
def configuracao():
    try:
        if not session.get('autenticado'):
            log_error("Tentativa de acesso não autenticado à página de configuração")
            return redirect(url_for('home'))
        
        session['last_activity'] = datetime.datetime.now().timestamp()
        session.modified = True
        
        cpf = session.get('cpf', '')
        if not cpf:
            log_error("CPF não encontrado na sessão ao acessar configuração")
            return redirect(url_for('home'))
            
        if not is_admin(cpf):
            log_error(f"Usuário não administrador tentou acessar configuração: {mask_cpf(cpf)}")
            flash("Você não tem permissão para acessar a página de configurações.")
            return redirect(url_for('dashboard'))
        
        if request.method == 'POST':
            log_info(f"Requisição POST para configuração por: {mask_cpf(cpf)}")
            
            if 'action' in request.form:
                action = request.form.get('action')
                
                nome = request.form.get('nome', '').strip()
                url = request.form.get('url', '').strip()
                try:
                    ativo = bool(int(request.form.get('ativo', '1')))
                except ValueError:
                    ativo = True
                
                if not nome:
                    log_error("Nome de dashboard em branco")
                    flash('O nome do dashboard é obrigatório', 'danger')
                    return redirect(url_for('configuracao'))
                
                conn = None
                try:
                    conn = pyodbc.connect(CONN_LOCAL)
                    cursor = conn.cursor()
                    
                    if action == 'add':
                        import string
                        import random
                        caracteres = string.ascii_uppercase + string.digits
                        codigo = ''.join(random.choices(caracteres, k=3))
                        log_info(f"Adicionando novo dashboard: {nome} (código: {codigo})")
                        
                        cursor.execute("""
                            INSERT INTO SYSTEM_DASHBOARDS (CODIGO, NOME, URL, ATIVO) 
                            VALUES (?, ?, ?, ?)
                        """, (codigo, nome, url, 1 if ativo else 0))
                        
                        conn.commit()
                        flash('Dashboard adicionado com sucesso!', 'success')
                        
                    elif action == 'edit':
                        codigo_original = request.form.get('codigo_original')
                        if not codigo_original:
                            log_error("Código original não fornecido para atualização")
                            flash('Código do dashboard não fornecido', 'danger')
                            return redirect(url_for('configuracao'))
                        
                        log_info(f"Atualizando dashboard: {codigo_original} - {nome}")
                        
                        cursor.execute("""
                            UPDATE SYSTEM_DASHBOARDS 
                            SET NOME = ?, URL = ?, ATIVO = ? 
                            WHERE CODIGO = ?
                        """, (nome, url, 1 if ativo else 0, codigo_original))
                        
                        affected = cursor.rowcount
                        conn.commit()
                        
                        if affected > 0:
                            flash('Dashboard atualizado com sucesso!', 'success')
                        else:
                            flash('Dashboard não encontrado para atualização', 'warning')
                    
                    else:
                        flash(f"Ação desconhecida: {action}", 'danger')
                    
                    atualizar_dashboards()
                    
                except Exception as e:
                    log_error(f"Falha ao processar dashboard: {str(e)}")
                    flash(f"Erro ao processar dashboard: {str(e)}", 'danger')
                    if conn:
                        try:
                            conn.rollback()
                        except:
                            pass
                finally:
                    if conn:
                        try:
                            conn.close()
                        except:
                            pass
                
                return redirect(url_for('configuracao'))
            
            flash('Formulário incompleto - action não definido', 'warning')
            return redirect(url_for('configuracao'))
        
        log_info(f"Acesso à página de configuração por: {mask_cpf(cpf)}")
        
        dashboard_list = []
        
        conn = None
        try:
            conn = pyodbc.connect(CONN_LOCAL)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT d.CODIGO as codigo, d.NOME as nome, 
                       (SELECT COUNT(DISTINCT a.CPF) FROM USER_DASHBOARD_ACCESS_MANUAL a 
                        WHERE a.CODIGO_DASH = d.CODIGO) as usuarios_count,
                       d.ATIVO as status
                FROM SYSTEM_DASHBOARDS d
                ORDER BY d.NOME
            """)
            
            for row in cursor.fetchall():
                dashboard_list.append({
                    'codigo': row.codigo,
                    'nome': row.nome,
                    'usuarios': row.usuarios_count,
                    'status': row.status == 1
                })
                
        except Exception as e:
            log_error(f"Falha ao consultar dashboards: {str(e)}")
            dashboard_list = []
        finally:
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass
        
        response = make_response(render_template('configuracao.html', dashboards=dashboard_list))
        
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
        
        return response
    except Exception as e:
        log_error(f"Falha ao processar configuração: {str(e)}")
        return redirect(url_for('home'))

@app.route('/api/usuarios', methods=['GET'])
@limiter.limit(API_LIMIT)
def get_usuarios():
    if not session.get('autenticado') or not is_admin(session.get('cpf', '')):
        log_error("Tentativa de acesso não autorizado à API de usuários")
        return jsonify({"error": "Não autorizado"}), 401
    
    search = sanitize_input(request.args.get('search', ''))
    dashboard = sanitize_input(request.args.get('dashboard', ''))
    
    if len(search) > 100:
        return jsonify({"error": "Parâmetro de busca muito longo"}), 400
        
    if dashboard and not re.match(r'^[A-Za-z0-9_-]+$', dashboard):
        return jsonify({"error": "Formato de código de dashboard inválido"}), 400
    
    conn = None
    try:
        conn = pyodbc.connect(CONN_LOCAL)
        cursor = conn.cursor()
        
        if dashboard:
            query = """
                SELECT DISTINCT u.USUARIO as cpf, u.RA_NOME as nome
                FROM USERS_DASHBOARD u
                INNER JOIN USER_DASHBOARD_ACCESS_MANUAL d ON u.USUARIO = d.CPF
                WHERE d.CODIGO_DASH = ?
                AND (u.USUARIO LIKE ? OR u.RA_NOME LIKE ?)
                ORDER BY u.RA_NOME
            """
            cursor.execute(query, dashboard, f'%{search}%', f'%{search}%')
        else:
            query = """
                SELECT u.USUARIO as cpf, u.RA_NOME as nome,
                    (SELECT STRING_AGG(CODIGO_DASH, ',')
                     FROM USER_DASHBOARD_ACCESS_MANUAL
                     WHERE CPF = u.USUARIO) as dashboards
                FROM USERS_DASHBOARD u
                WHERE u.USUARIO LIKE ? OR u.RA_NOME LIKE ?
                ORDER BY u.RA_NOME
            """
            cursor.execute(query, f'%{search}%', f'%{search}%')
        
        usuarios = []
        rows = cursor.fetchall()
        
        for row in rows:
            usuario = {}
            usuario['cpf'] = sanitize_input(row.cpf)
            usuario['nome'] = sanitize_input(row.nome)
            
            if dashboard:
                usuarios.append(usuario)
            else:
                dashboards = row.dashboards.split(',') if row.dashboards else []
                usuario['dashboards'] = [sanitize_input(d) for d in dashboards]
                usuarios.append(usuario)
        
        return jsonify(usuarios)
    except Exception as e:
        log_error(f"Falha ao consultar usuários: {str(e)}")
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass

@app.route('/api/atribuir-dashboard', methods=['POST'])
def atribuir_dashboard():
    if not session.get('autenticado') or not is_admin(session.get('cpf', '')):
        return jsonify({"error": "Não autorizado"}), 401
    
    data = request.json
    cpf = data.get('cpf')
    codigo_dash = data.get('dashboard')
    
    if not cpf or not codigo_dash:
        return jsonify({"error": "CPF e código do dashboard são obrigatórios"}), 400
    
    try:
        conn = pyodbc.connect(CONN_LOCAL)
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM SYSTEM_DASHBOARDS WHERE CODIGO = ?", codigo_dash)
        if not cursor.fetchone():
            conn.close()
            return jsonify({"error": "Dashboard não encontrado no sistema"}), 404
        
        cursor.execute("SELECT 1 FROM USERS_DASHBOARD WHERE USUARIO = ?", cpf)
        if not cursor.fetchone():
            conn.close()
            return jsonify({"error": "Usuário não encontrado"}), 404
        
        cursor.execute("""
            SELECT CHARACTER_MAXIMUM_LENGTH 
            FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_NAME = 'USER_DASHBOARD_ACCESS_MANUAL' 
            AND COLUMN_NAME = 'CODIGO_DASH'
        """)
        col_length_row = cursor.fetchone()
        
        if col_length_row:
            max_length = col_length_row[0]
            if len(codigo_dash) > max_length:
                conn.close()
                return jsonify({
                    "error": f"O código do dashboard '{codigo_dash}' excede o tamanho máximo permitido ({max_length} caracteres). "
                             f"Por favor, use um código mais curto."
                }), 400
        
        cursor.execute("""
            MERGE INTO USER_DASHBOARD_ACCESS_MANUAL AS target
            USING (SELECT ? as CPF, ? as CODIGO_DASH) AS source
            ON (target.CPF = source.CPF AND target.CODIGO_DASH = source.CODIGO_DASH)
            WHEN MATCHED THEN
                UPDATE SET ATIVO = 1, DATA_ATRIBUICAO = GETDATE(), USUARIO_ATRIBUIDOR = ?
            WHEN NOT MATCHED THEN
                INSERT (CPF, CODIGO_DASH, USUARIO_ATRIBUIDOR)
                VALUES (source.CPF, source.CODIGO_DASH, ?);
        """, cpf, codigo_dash, session.get('cpf'), session.get('cpf'))
        
        conn.commit()
        conn.close()
        return jsonify({"success": True, "message": "Dashboard atribuído com sucesso"})
    except Exception as e:
        log_error(f"Falha ao atribuir dashboard: {str(e)}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/remover-dashboard', methods=['POST'])
def remover_dashboard():
    if not session.get('autenticado') or not is_admin(session.get('cpf', '')):
        return jsonify({"error": "Não autorizado"}), 401
    
    data = request.json
    cpf = data.get('cpf')
    codigo_dash = data.get('dashboard')
    
    if not cpf or not codigo_dash:
        return jsonify({"error": "CPF e código do dashboard são obrigatórios"}), 400
    
    try:
        conn = pyodbc.connect(CONN_LOCAL)
        cursor = conn.cursor()
        
        cursor.execute("""
            DELETE FROM USER_DASHBOARD_ACCESS_MANUAL
            WHERE CPF = ? AND CODIGO_DASH = ?
        """, cpf, codigo_dash)
        
        conn.commit()
        conn.close()
        return jsonify({"success": True, "message": "Acesso removido com sucesso"})
    except Exception as e:
        log_error(f"Falha ao remover acesso: {str(e)}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/dashboards', methods=['GET'])
def get_dashboards():
    if not session.get('autenticado') or not is_admin(session.get('cpf', '')):
        return jsonify({"error": "Não autorizado"}), 401
    
    try:
        conn = pyodbc.connect(CONN_LOCAL)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT d.CODIGO, d.NOME, d.URL, d.ATIVO, 
                   (SELECT COUNT(DISTINCT a.CPF) FROM USER_DASHBOARD_ACCESS_MANUAL a 
                    WHERE a.CODIGO_DASH = d.CODIGO) as usuarios_count
            FROM SYSTEM_DASHBOARDS d
            ORDER BY d.NOME
        """)
        
        dashboards = []
        for row in cursor.fetchall():
            dashboards.append({
                'codigo': row.CODIGO,
                'nome': row.NOME,
                'url': row.URL,
                'ativo': row.ATIVO == 1,
                'usuarios': row.usuarios_count
            })
        
        conn.close()
        return jsonify(dashboards)
    except Exception as e:
        log_error(f"Falha ao consultar dashboards: {str(e)}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/dashboards', methods=['POST'])
def add_dashboard():
    if not session.get('autenticado') or not is_admin(session.get('cpf', '')):
        return jsonify({"error": "Não autorizado"}), 401
    
    data = request.json
    nome = data.get('nome', '').strip()
    url = data.get('url', '').strip()
    ativo = data.get('ativo', True)
    
    if not nome:
        return jsonify({"error": "Nome é obrigatório"}), 400
    
    if url and not is_safe_url(url, allow_empty=True):
        return jsonify({"error": "URL inválida ou não segura"}), 400
    
    try:
        conn = pyodbc.connect(CONN_LOCAL)
        cursor = conn.cursor()
        
        max_tentativas = 15
        tentativa = 0
        
        while tentativa < max_tentativas:
            codigo = ''.join([secrets.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ') for _ in range(3)])
            
            cursor.execute("SELECT 1 FROM SYSTEM_DASHBOARDS WHERE CODIGO = ?", codigo)
            if not cursor.fetchone():
                break
                
            tentativa += 1
        
        if tentativa >= max_tentativas:
            codigo = ''.join([
                secrets.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ'),
                secrets.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ'),
                secrets.choice('123456789')
            ])
        
        cursor.execute("""
            INSERT INTO SYSTEM_DASHBOARDS (CODIGO, NOME, URL, ATIVO, USUARIO_ATUALIZADOR)
            VALUES (?, ?, ?, ?, ?)
        """, codigo, nome, url, 1 if ativo else 0, session.get('cpf'))
        
        conn.commit()
        conn.close()
        
        atualizar_dashboards()
        
        return jsonify({"success": True, "message": "Dashboard adicionado com sucesso", "codigo": codigo})
    except Exception as e:
        log_error(f"Falha ao adicionar dashboard: {str(e)}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/dashboards/<codigo>', methods=['PUT'])
def update_dashboard(codigo):
    if not session.get('autenticado') or not is_admin(session.get('cpf', '')):
        return jsonify({"error": "Não autorizado"}), 401
    
    data = request.json
    nome = data.get('nome')
    url = data.get('url', '')
    ativo = data.get('ativo', False)
    
    if url and not is_safe_url(url, allow_empty=True):
        return jsonify({"error": "URL inválida ou não segura"}), 400
    
    try:
        conn = pyodbc.connect(CONN_LOCAL)
        cursor = conn.cursor()
        
        cursor.execute("SELECT NOME, URL, ATIVO FROM SYSTEM_DASHBOARDS WHERE CODIGO = ?", codigo)
        row = cursor.fetchone()
        if not row:
            return jsonify({"error": "Dashboard não encontrado"}), 404
        
        if nome is None:
            nome = row.NOME
        if url is None:
            url = row.URL
        
        cursor.execute("""
            UPDATE SYSTEM_DASHBOARDS
            SET NOME = ?,
                URL = ?,
                ATIVO = ?,
                ULTIMA_ATUALIZACAO = GETDATE(),
                USUARIO_ATUALIZADOR = ?
            WHERE CODIGO = ?
        """, nome, url, 1 if ativo else 0, session.get('cpf'), codigo)
        
        conn.commit()
        conn.close()
        
        atualizar_dashboards()
        
        return jsonify({"success": True, "message": "Dashboard atualizado com sucesso"})
    except Exception as e:
        log_error(f"Falha ao atualizar dashboard: {str(e)}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/dashboards/<codigo>', methods=['GET'])
def get_dashboard(codigo):
    if not session.get('autenticado') or not is_admin(session.get('cpf', '')):
        return jsonify({"error": "Não autorizado"}), 401
    
    conn = None
    try:
        conn = pyodbc.connect(CONN_LOCAL)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT d.CODIGO, d.NOME, d.URL, d.ATIVO, 
                   (SELECT COUNT(DISTINCT a.CPF) FROM USER_DASHBOARD_ACCESS_MANUAL a 
                    WHERE a.CODIGO_DASH = d.CODIGO) as usuarios_count
            FROM SYSTEM_DASHBOARDS d
            WHERE d.CODIGO = ?
        """, codigo)
        
        row = cursor.fetchone()
        if not row:
            return jsonify({"error": "Dashboard não encontrado"}), 404
            
        dashboard = {
            'codigo': row.CODIGO,
            'nome': row.NOME,
            'url': row.URL,
            'ativo': row.ATIVO == 1,
            'usuarios': row.usuarios_count
        }
        
        return jsonify(dashboard)
    except Exception as e:
        log_error(f"Falha ao consultar dashboard: {str(e)}")
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass

@app.route('/debug/url-check')
def debug_url_check():
    if not session.get('autenticado') or not is_admin(session.get('cpf', '')):
        return jsonify({"error": "Não autorizado"}), 401
        
    url = request.args.get('url', '')
    allow_empty = request.args.get('allow_empty', 'false').lower() == 'true'
    
    result = is_safe_url(url, allow_empty=allow_empty)
    
    return jsonify({
        "url": url,
        "allow_empty": allow_empty,
        "is_safe": result,
        "url_length": len(url) if url else 0,
        "url_type": type(url).__name__
    })

@app.route('/api/ping', methods=['GET'])
@limiter.limit(API_LIMIT)
def ping_session():
    try:
        if not session.get('autenticado'):
            return jsonify({"status": "error", "message": "Não autenticado"}), 401
        
        if not check_session_expiry():
            return jsonify({"status": "error", "message": "Sessão expirada"}), 401
        
        session['last_activity'] = datetime.datetime.now().timestamp()
        session.modified = True
        
        return jsonify({"status": "ok", "message": "Sessão ativa"})
    except Exception as e:
        log_error(f"Falha ao verificar ping de sessão: {str(e)}")
        return jsonify({"status": "error", "message": "Erro interno"}), 500 