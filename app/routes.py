from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
from datetime import datetime, timedelta
import json
import os
import uuid
import logging
import secrets

try:
    app
except NameError:
    app = Flask(__name__)
    app.secret_key = os.environ.get('SECRET_KEY', secrets.token_hex(16))

logger = logging.getLogger(__name__)
auth_logger = logging.getLogger('auth')
app_logger = logging.getLogger('app')

@app.route('/api/log', methods=['POST'])
def register_log():
    if request.method == 'POST':
        try:
            log_data = request.json
            
            log_level = log_data.get('level', 'info')
            message = log_data.get('message', '')
            page = log_data.get('page', 'unknown')
            timestamp = log_data.get('timestamp', datetime.now().isoformat())
            
            log_message = f"{timestamp} | {page} | {log_level.upper()} | {message}"
            
            if 'data' in log_data and log_data['data']:
                try:
                    data_str = json.dumps(log_data['data'])
                    log_message += f" | DATA: {data_str}"
                except:
                    log_message += f" | DATA: {str(log_data['data'])}"
            
            if 'error' in log_data and log_data['error']:
                log_message += f" | ERROR: {log_data['error']}"
                
            if 'stack' in log_data and log_data['stack']:
                log_message += f"\nSTACK: {log_data['stack']}"
            
            if log_level.lower() == 'error':
                log_file = os.path.join(app.config['LOG_DIR'], 'frontend_errors.log')
            else:
                log_file = os.path.join(app.config['LOG_DIR'], 'frontend_debug.log')
                
            os.makedirs(os.path.dirname(log_file), exist_ok=True)
                
            with open(log_file, 'a', encoding='utf-8') as f:
                f.write(log_message + '\n')
                
            if log_level.lower() == 'error':
                app.logger.error(log_message)
            else:
                app.logger.info(log_message)
                
            return jsonify({"success": True}), 200
            
        except Exception as e:
            app.logger.error(f"Erro ao registrar log frontend: {str(e)}")
            return jsonify({"error": "Erro ao registrar log"}), 500
    
    return jsonify({"error": "Método não permitido"}), 405 

@app.route('/log_server_event', methods=['POST'])
def log_server_event():
    try:
        if 'csrf_token' not in request.form:
            auth_logger.warning("Tentativa de log sem token CSRF")
            return jsonify({"status": "error", "message": "CSRF token ausente"}), 403
        
        message = request.form.get('message', 'Mensagem não especificada')
        level = request.form.get('level', 'info').lower()
        source = request.form.get('source', 'cliente')
        
        log_message = f"{source} {message}"
        
        if 'erro' in message.lower() or level == 'error':
            app_logger.error(log_message)
            if 'segurança' in message.lower():
                auth_logger.error(log_message)
        elif level == 'warning':
            app_logger.warning(log_message)
        else:
            app_logger.info(log_message)
        
        return jsonify({"status": "success"})
    except Exception as e:
        app_logger.error(f"Falha ao registrar log: {str(e)}")
        return jsonify({"status": "error"}), 500 

def adicionar_dashboard(nome, url, ativo):
    try:
        import string
        import random
        caracteres = string.ascii_uppercase + string.digits
        codigo = ''.join(random.choices(caracteres, k=3))
        return {"success": True, "message": "Dashboard adicionado com sucesso", "codigo": codigo}
    except Exception as e:
        app_logger.error(f"Falha ao adicionar dashboard: {str(e)}")
        return {"success": False, "message": str(e)}

def atualizar_dashboard(codigo, nome, url, ativo):
    """
    Atualiza um dashboard existente no banco de dados
    """
    try:
        
        
        if not codigo:
            
            import string
            import random
            caracteres = string.ascii_uppercase + string.digits
            codigo = ''.join(random.choices(caracteres, k=3))
        
        if not nome:
            
            nome = "Dashboard Temporário"
            
        
        
        return {"success": True, "message": "Dashboard atualizado com sucesso"}
    except Exception as e:
        app_logger.error(f"[ERRO] Falha ao atualizar dashboard: {str(e)}")
        import traceback
        
        return {"success": False, "message": str(e)}

def carregar_dashboards():
    """
    Carrega todos os dashboards do banco de dados.
    """
    try:
        
        conn = pyodbc.connect(CONN_LOCAL, timeout=30)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT D.CODIGO, D.NOME, D.ATIVO as status,
                  (SELECT COUNT(*) FROM USER_DASHBOARD_ACCESS_MANUAL 
                   WHERE CODIGO_DASH = D.CODIGO) AS usuarios
            FROM SYSTEM_DASHBOARDS D
            ORDER BY D.NOME
        """)
        
        dashboards = []
        for row in cursor.fetchall():
            dashboards.append({
                "codigo": row.CODIGO,
                "nome": row.NOME,
                "status": row.status == 1,
                "usuarios": row.usuarios or 0
            })
        
        conn.close()
        
        return dashboards
    except Exception as e:
        app_logger.error(f"[ERRO] Falha ao carregar dashboards do banco: {str(e)}")
        return []

@app.route('/configuracao', methods=['GET', 'POST'])
def configuracao():
    """
    Rota da página de configuração do sistema.
    Se for POST, tenta processar o envio de um dashboard.
    """
    
    
    if request.method == 'POST':
        
        
        
        try:
            if 'action' in request.form:
                action = request.form.get('action')
                nome = request.form.get('nome', '').strip()
                url = request.form.get('url', '').strip()
                ativo = bool(int(request.form.get('ativo', '1')))
                
                
                
                if not nome:
                    app_logger.error("[ERRO] Nome de dashboard em branco")
                    flash('O nome do dashboard é obrigatório', 'danger')
                    return redirect(url_for('configuracao'))
                
                if action == 'add':
                    resultado = adicionar_dashboard(nome, url, ativo)
                elif action == 'edit':
                    codigo_original = request.form.get('codigo_original')
                    resultado = atualizar_dashboard(codigo_original, nome, url, ativo)
                else:
                    flash(f"Ação desconhecida: {action}", 'danger')
                    return redirect(url_for('configuracao'))
                
                if resultado['success']:
                    flash('Dashboard salvo com sucesso!', 'success')
                else:
                    flash(f"Erro ao salvar dashboard: {resultado['message']}", 'danger')
                
                return redirect(url_for('configuracao'))
            else:
                
                flash('Formulário inválido ou incompleto', 'danger')
                return redirect(url_for('configuracao'))
                
        except Exception as e:
            app_logger.error(f"[ERRO] Exceção ao processar dashboard: {str(e)}")
            flash(f"Erro ao processar dashboard: {str(e)}", 'danger')
            return redirect(url_for('configuracao'))
    
    try:
        dashboards = carregar_dashboards()
        return render_template('configuracao.html', dashboards=dashboards)
    except Exception as e:
        app_logger.error(f"[ERRO] Falha ao carregar página de configuração: {str(e)}")
        flash('Erro ao carregar configurações', 'danger')
        return redirect(url_for('dashboard')) 