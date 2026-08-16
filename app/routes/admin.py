from flask import render_template, session, jsonify, request, flash, redirect, url_for, make_response
import secrets
from markupsafe import escape
import re
import json
import datetime

from app import app, limiter
from app.utils.db import connect
from app.config.config import API_LIMIT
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
                    conn = connect()
                    cursor = conn.cursor()

                    if action == 'add':
                        import string
                        import random
                        caracteres = string.ascii_uppercase + string.digits
                        codigo = ''.join(random.choices(caracteres, k=3))
                        log_info(f"Adicionando novo dashboard: {nome} (código: {codigo})")

                        cursor.execute("""
                            INSERT INTO system_dashboards (codigo, nome, url, ativo)
                            VALUES (%s, %s, %s, %s)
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
                            UPDATE system_dashboards
                            SET nome = %s, url = %s, ativo = %s
                            WHERE codigo = %s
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
            conn = connect()
            cursor = conn.cursor()

            cursor.execute("""
                SELECT d.codigo as codigo, d.nome as nome,
                       (SELECT COUNT(DISTINCT a.cpf) FROM user_dashboard_access_manual a
                        WHERE a.codigo_dash = d.codigo) as usuarios_count,
                       d.ativo as status
                FROM system_dashboards d
                ORDER BY d.nome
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
        conn = connect()
        cursor = conn.cursor()

        if dashboard:
            query = """
                SELECT DISTINCT u.usuario as cpf, u.ra_nome as nome
                FROM users_dashboard u
                INNER JOIN user_dashboard_access_manual d ON u.usuario = d.cpf
                WHERE d.codigo_dash = %s
                AND (u.usuario LIKE %s OR u.ra_nome LIKE %s)
                ORDER BY u.ra_nome
            """
            cursor.execute(query, (dashboard, f'%{search}%', f'%{search}%'))
        else:
            query = """
                SELECT u.usuario as cpf, u.ra_nome as nome,
                    (SELECT STRING_AGG(codigo_dash, ',')
                     FROM user_dashboard_access_manual
                     WHERE cpf = u.usuario) as dashboards
                FROM users_dashboard u
                WHERE u.usuario LIKE %s OR u.ra_nome LIKE %s
                ORDER BY u.ra_nome
            """
            cursor.execute(query, (f'%{search}%', f'%{search}%'))
        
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
        conn = connect()
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM system_dashboards WHERE codigo = %s", (codigo_dash,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({"error": "Dashboard não encontrado no sistema"}), 404

        cursor.execute("SELECT 1 FROM users_dashboard WHERE usuario = %s", (cpf,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({"error": "Usuário não encontrado"}), 404

        cursor.execute("""
            SELECT character_maximum_length
            FROM information_schema.columns
            WHERE table_name = 'user_dashboard_access_manual'
            AND column_name = 'codigo_dash'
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
            INSERT INTO user_dashboard_access_manual (cpf, codigo_dash, usuario_atribuidor)
            VALUES (%s, %s, %s)
            ON CONFLICT (cpf, codigo_dash) DO UPDATE
            SET ativo = 1, data_atribuicao = NOW(), usuario_atribuidor = EXCLUDED.usuario_atribuidor
        """, (cpf, codigo_dash, session.get('cpf')))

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
        conn = connect()
        cursor = conn.cursor()

        cursor.execute("""
            DELETE FROM user_dashboard_access_manual
            WHERE cpf = %s AND codigo_dash = %s
        """, (cpf, codigo_dash))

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
        conn = connect()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT d.codigo, d.nome, d.url, d.ativo,
                   (SELECT COUNT(DISTINCT a.cpf) FROM user_dashboard_access_manual a
                    WHERE a.codigo_dash = d.codigo) as usuarios_count
            FROM system_dashboards d
            ORDER BY d.nome
        """)

        dashboards = []
        for row in cursor.fetchall():
            dashboards.append({
                'codigo': row.codigo,
                'nome': row.nome,
                'url': row.url,
                'ativo': row.ativo == 1,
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
        conn = connect()
        cursor = conn.cursor()

        max_tentativas = 15
        tentativa = 0

        while tentativa < max_tentativas:
            codigo = ''.join([secrets.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ') for _ in range(3)])

            cursor.execute("SELECT 1 FROM system_dashboards WHERE codigo = %s", (codigo,))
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
            INSERT INTO system_dashboards (codigo, nome, url, ativo, usuario_atualizador)
            VALUES (%s, %s, %s, %s, %s)
        """, (codigo, nome, url, 1 if ativo else 0, session.get('cpf')))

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
        conn = connect()
        cursor = conn.cursor()

        cursor.execute("SELECT nome, url, ativo FROM system_dashboards WHERE codigo = %s", (codigo,))
        row = cursor.fetchone()
        if not row:
            return jsonify({"error": "Dashboard não encontrado"}), 404

        if nome is None:
            nome = row.nome
        if url is None:
            url = row.url

        cursor.execute("""
            UPDATE system_dashboards
            SET nome = %s,
                url = %s,
                ativo = %s,
                ultima_atualizacao = NOW(),
                usuario_atualizador = %s
            WHERE codigo = %s
        """, (nome, url, 1 if ativo else 0, session.get('cpf'), codigo))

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
        conn = connect()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT d.codigo, d.nome, d.url, d.ativo,
                   (SELECT COUNT(DISTINCT a.cpf) FROM user_dashboard_access_manual a
                    WHERE a.codigo_dash = d.codigo) as usuarios_count
            FROM system_dashboards d
            WHERE d.codigo = %s
        """, (codigo,))

        row = cursor.fetchone()
        if not row:
            return jsonify({"error": "Dashboard não encontrado"}), 404

        dashboard = {
            'codigo': row.codigo,
            'nome': row.nome,
            'url': row.url,
            'ativo': row.ativo == 1,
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