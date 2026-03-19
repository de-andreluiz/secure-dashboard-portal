import os
import pyodbc
from app.config.config import CONN_LOCAL
from app.utils.logging_setup import log_info, log_error, mask_cpf
from markupsafe import escape

DASHBOARDS = {}

def carregar_dashboards_do_banco():
    """Carrega os dashboards do banco de dados para a memória"""
    try:
        conn = pyodbc.connect(CONN_LOCAL, timeout=20)  # Aumentado de 10 para 20 segundos
        cursor = conn.cursor()
        
        
            
        cursor.execute("SELECT CODIGO, NOME, URL, ATIVO FROM SYSTEM_DASHBOARDS")
        
        dashboards = {}
        rows = cursor.fetchall()
        
        
            
        for row in rows:
            icon_path = f"static/img/{row.CODIGO.lower()}-icon.png"
            icon_exists = os.path.exists(icon_path)
            
            if row.ATIVO == 1 and not row.URL:
                pass
            
            dashboards[row.CODIGO] = {
                'codigo': row.CODIGO,
                'nome': row.NOME,
                'url': row.URL,
                'ativo': row.ATIVO == 1
            }
            
            
        
        conn.close()
        
        
            
        if not dashboards:
            return {}
            
        return dashboards
    except Exception as e:
        log_error(f"[ERRO] Falha ao carregar dashboards do banco: {str(e)}")
        return {}

def atualizar_dashboards():
    """Atualiza a variável global DASHBOARDS com dados do banco"""
    global DASHBOARDS
    
    # Verifica se os dashboards já foram carregados para evitar consultas desnecessárias
    if DASHBOARDS:
        # Recarregar apenas a cada 5 minutos (em produção)
        # Esta otimização reduz significativamente o número de consultas ao banco
        import time
        current_time = time.time()
        last_update = getattr(atualizar_dashboards, 'last_update', 0)
        
        if current_time - last_update < 300:  # 5 minutos em segundos
            return
            
        atualizar_dashboards.last_update = current_time
        
    dashboards_db = carregar_dashboards_do_banco()
    if dashboards_db:
        DASHBOARDS = dashboards_db

def get_user_dashboards(cpf):
    """Obtém os dashboards aos quais o usuário tem acesso"""
    
    
    # Usar cache por sessão para evitar múltiplas consultas
    # Verificar se o objeto já tem um cache de dashboards para este CPF
    if hasattr(get_user_dashboards, 'cache'):
        cache = get_user_dashboards.cache
        if cpf in cache:
            import time
            cache_time, dashboards = cache[cpf]
            
            # Cache válido por 5 minutos
            if time.time() - cache_time < 300:
                return dashboards
    else:
        get_user_dashboards.cache = {}
    
    conn = None
    try:
        conn = pyodbc.connect(CONN_LOCAL, timeout=10)  # Aumentado de 3 para 10 segundos
        cursor = conn.cursor()
        
        
            
        cursor.execute("""
            SELECT CODIGO_DASH 
            FROM USER_DASHBOARD_ACCESS_MANUAL 
            WHERE CPF = ?
        """, cpf)
        
        resultados = cursor.fetchall()
        
        codigos_encontrados = [row.CODIGO_DASH for row in resultados]
        
        for row in resultados:
            codigo = row.CODIGO_DASH
            if codigo not in DASHBOARDS:
                pass
            else:
                pass
        
        dashboards = []
        for row in resultados:
            codigo = row.CODIGO_DASH
            if codigo in DASHBOARDS:
                if DASHBOARDS[codigo].get('ativo', False):
                    dashboards.append(DASHBOARDS[codigo])
                else:
                    log_info(f"[INFO] Dashboard {codigo} está inativo e não será exibido")
        
        log_info(f"[INFO] Após filtrar dashboards disponíveis em memória, restaram {len(dashboards)}")
        
        for d in dashboards:
            if 'nome' in d:
                d['nome'] = escape(d['nome'])
            if 'codigo' in d:
                d['codigo'] = escape(d['codigo'])
        
        if not dashboards:
            log_info(f"[INFO] Nenhum dashboard disponível após filtragem")
            return []
        
        # Salvar no cache
        import time
        get_user_dashboards.cache[cpf] = (time.time(), dashboards)
        
        return dashboards
        
    except Exception as e:
        log_error(f"[ERRO] Falha ao obter dashboards do usuário: {str(e)}")
        return []
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass

def is_admin(cpf):
    """Verifica se um usuário é administrador"""
    try:
        conn = pyodbc.connect(CONN_LOCAL, timeout=2)
        cursor = conn.cursor()
        
        cursor.execute("SELECT 1 FROM USER_ADMIN WHERE CPF = ?", cpf)
        
        result = cursor.fetchone()
        conn.close()
        
        return result is not None
    except:
        return False 