#!/usr/bin/env python3

import os
import re
import shutil
import gzip
import argparse
import concurrent.futures
from datetime import datetime, timedelta
from pathlib import Path
import logging

BASE_DIR = os.getenv('OXEN_BASE_DIR', '/opt/oxen/secure-dashboard-portal')
log_dir = os.getenv('OXEN_LOG_DIR', os.path.join(BASE_DIR, 'logs'))
os.makedirs(log_dir, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(log_dir, 'maintenance.log')),
        logging.StreamHandler()
    ]
)

def cleanup_python_cache(root_dir, dry_run=False):
    """
    Remove diretórios __pycache__ e arquivos .pyc
    
    Args:
        root_dir (str): Diretório raiz para busca
        dry_run (bool): Se True, apenas simula a remoção
    
    Returns:
        int: Número de itens removidos
    """
    count = 0
    bytes_freed = 0
    
    logging.info("Iniciando limpeza de cache Python...")
    
    # Remover diretórios __pycache__
    for pycache in Path(root_dir).rglob('__pycache__'):
        try:
            if dry_run:
                size = sum(f.stat().st_size for f in pycache.rglob('*') if f.is_file())
                logging.info(f"[DRY-RUN] Removeria diretório: {pycache} ({size} bytes)")
                bytes_freed += size
            else:
                size = sum(f.stat().st_size for f in pycache.rglob('*') if f.is_file())
                shutil.rmtree(pycache)
                logging.info(f"Removido diretório de cache: {pycache} ({size} bytes)")
                bytes_freed += size
            count += 1
        except Exception as e:
            logging.error(f"Erro ao processar {pycache}: {e}")
    
    # Remover arquivos .pyc dispersos
    for pyc_file in Path(root_dir).rglob('*.pyc'):
        try:
            file_size = pyc_file.stat().st_size
            if dry_run:
                logging.info(f"[DRY-RUN] Removeria arquivo: {pyc_file} ({file_size} bytes)")
            else:
                pyc_file.unlink()
                logging.info(f"Removido arquivo .pyc: {pyc_file} ({file_size} bytes)")
            bytes_freed += file_size
            count += 1
        except Exception as e:
            logging.error(f"Erro ao remover {pyc_file}: {e}")
    
    return count, bytes_freed

def cleanup_node_modules(root_dir, dry_run=False):
    """
    Remove node_modules desnecessários em desenvolvimento
    """
    count = 0
    bytes_freed = 0
    
    # Apenas se estivermos em ambiente de desenvolvimento
    if os.environ.get('FLASK_ENV') == 'development':
        for node_modules in Path(root_dir).rglob('node_modules'):
            # Ignorar o node_modules principal
            if str(node_modules) == os.path.join(root_dir, 'node_modules'):
                continue
                
            try:
                if dry_run:
                    size = sum(f.stat().st_size for f in node_modules.rglob('*') if f.is_file())
                    logging.info(f"[DRY-RUN] Removeria: {node_modules} ({size} bytes)")
                    bytes_freed += size
                else:
                    size = sum(f.stat().st_size for f in node_modules.rglob('*') if f.is_file())
                    shutil.rmtree(node_modules)
                    logging.info(f"Removido node_modules: {node_modules} ({size} bytes)")
                    bytes_freed += size
                count += 1
            except Exception as e:
                logging.error(f"Erro ao processar {node_modules}: {e}")
    
    return count, bytes_freed

def cleanup_temp_files(root_dir, dry_run=False):
    """
    Remove arquivos temporários comuns
    """
    count = 0
    bytes_freed = 0
    temp_patterns = ['*.tmp', '*.temp', '*.bak', '*.swp', '*.swo', '*~']
    
    logging.info("Limpando arquivos temporários...")
    
    for pattern in temp_patterns:
        for temp_file in Path(root_dir).rglob(pattern):
            try:
                file_size = temp_file.stat().st_size
                if dry_run:
                    logging.info(f"[DRY-RUN] Removeria: {temp_file} ({file_size} bytes)")
                else:
                    temp_file.unlink()
                    logging.info(f"Removido arquivo temporário: {temp_file} ({file_size} bytes)")
                bytes_freed += file_size
                count += 1
            except Exception as e:
                logging.error(f"Erro ao remover {temp_file}: {e}")
    
    return count, bytes_freed

def analyze_static_files(root_dir):
    logging.info("Analisando arquivos estáticos não utilizados...")
    
    static_dir = os.path.join(root_dir, 'app', 'static')
    if not os.path.exists(static_dir):
        logging.warning(f"Diretório de arquivos estáticos não encontrado: {static_dir}")
        return []
    
    static_files = set()
    for root, _, files in os.walk(static_dir):
        for file in files:
            rel_path = os.path.relpath(os.path.join(root, file), static_dir)
            static_files.add(rel_path)
    
    references = set()
    extensions = ('.py', '.html', '.js', '.css')
    
    static_patterns = [
        r'static/[^\s\'")}]+',
        r'url_for\([\'"]static[\'"],\s*filename=[\'"]([^\'"]+)[\'"]',
        r'src=[\'"](?:/static/|static/)([^\'"]+)[\'"]',
        r'href=[\'"](?:/static/|static/)([^\'"]+)[\'"]',
        r'background(?:-image)?:\s*url\([\'"]?(?:/static/|static/|\.\.\/|\.\/)?([^\'"]+)[\'"]?\)',
        r'content=[\'"](?:/static/|static/)([^\'"]+)[\'"]'
    ]
    
    for path in Path(root_dir).rglob('*'):
        if path.suffix.lower() in extensions:
            try:
                content = path.read_text(encoding='utf-8')
                for pattern in static_patterns:
                    matches = re.findall(pattern, content)
                    if isinstance(matches[0], tuple) if matches else False:
                        matches = [m[0] for m in matches if m[0]]
                    
                    for match in matches:
                        if match.startswith('static/'):
                            references.add(match[7:])
                        else:
                            references.add(match)
            except Exception as e:
                logging.error(f"Erro ao analisar {path}: {e}")
    
    unused_files = static_files - references
    
    preserve_extensions = {'.webp', '.ico', '.png', '.svg'}
    preserve_files = {'robots.txt', 'favicon.ico', 'manifest.json'}
    
    filtered_unused = []
    for file in unused_files:
        file_ext = Path(file).suffix.lower()
        file_name = Path(file).name.lower()
        
        if file_ext not in preserve_extensions and file_name not in preserve_files:
            filtered_unused.append(file)
    
    return filtered_unused

def get_maintenance_stats(root_dir):
    """Retorna estatísticas para manutenção"""
    stats = {
        'python_cache_dirs': len(list(Path(root_dir).rglob('__pycache__'))),
        'pyc_files': len(list(Path(root_dir).rglob('*.pyc'))),
        'temp_files': 0,
        'unused_static': 0
    }
    
    # Contar arquivos temporários
    temp_patterns = ['*.tmp', '*.temp', '*.bak', '*.swp', '*.swo', '*~']
    for pattern in temp_patterns:
        stats['temp_files'] += len(list(Path(root_dir).rglob(pattern)))
    
    # Contar arquivos estáticos não utilizados
    unused_static = analyze_static_files(root_dir)
    stats['unused_static'] = len(unused_static)
    
    return stats

def compress_old_logs(log_dir, days=7, dry_run=False):
    logging.info(f"Comprimindo logs mais antigos que {days} dias")
    count = 0
    bytes_saved = 0
    
    for log_file in Path(log_dir).glob('*.log'):
        if (datetime.now() - datetime.fromtimestamp(log_file.stat().st_mtime)).days > days:
            file_size = log_file.stat().st_size
            try:
                if dry_run:
                    logging.info(f"[DRY-RUN] Comprimiria: {log_file}")
                    bytes_saved += file_size * 0.7  # Estimativa de compressão de 70%
                else:
                    with open(log_file, 'rb') as f_in:
                        with gzip.open(f"{log_file}.gz", 'wb') as f_out:
                            data = f_in.read()
                            f_out.write(data)
                    
                    compressed_size = Path(f"{log_file}.gz").stat().st_size
                    bytes_saved += (file_size - compressed_size)
                    log_file.unlink()
                    logging.info(f"Comprimido: {log_file} -> {log_file}.gz")
                count += 1
            except Exception as e:
                logging.error(f"Erro ao comprimir {log_file}: {e}")
    
    return count, bytes_saved

def parallel_cleanup(root_dir, dry_run=False):
    logging.info("Iniciando limpeza em paralelo...")
    total_removed = 0
    total_freed = 0
    
    with concurrent.futures.ThreadPoolExecutor() as executor:
        python_cache_future = executor.submit(cleanup_python_cache, root_dir, dry_run)
        temp_files_future = executor.submit(cleanup_temp_files, root_dir, dry_run)
        node_modules_future = executor.submit(cleanup_node_modules, root_dir, dry_run)
        logs_future = executor.submit(compress_old_logs, log_dir, 7, dry_run)
        
        for future in concurrent.futures.as_completed([
                python_cache_future, temp_files_future, 
                node_modules_future, logs_future]):
            try:
                count, freed = future.result()
                total_removed += count
                total_freed += freed
            except Exception as e:
                logging.error(f"Erro durante limpeza paralela: {e}")
    
    return total_removed, total_freed

def main():
    parser = argparse.ArgumentParser(description='Manutenção e limpeza da aplicação')
    parser.add_argument('--root-dir', 
                       default=BASE_DIR,
                       help='Diretório raiz da aplicação')
    parser.add_argument('--dry-run', action='store_true',
                       help='Apenas simular, não remover arquivos')
    parser.add_argument('--stats', action='store_true',
                       help='Mostrar apenas estatísticas')
    parser.add_argument('--python-cache', action='store_true',
                       help='Limpar apenas cache Python')
    parser.add_argument('--temp-files', action='store_true',
                       help='Limpar apenas arquivos temporários')
    parser.add_argument('--analyze-static', action='store_true',
                       help='Apenas analisar arquivos estáticos não utilizados')
    parser.add_argument('--compress-logs', action='store_true',
                       help='Comprimir logs antigos')
    parser.add_argument('--parallel', action='store_true',
                       help='Executar limpezas em paralelo')
    
    args = parser.parse_args()
    
    if args.stats:
        stats = get_maintenance_stats(args.root_dir)
        print("📊 Estatísticas de Manutenção:")
        print(f"   Diretórios __pycache__: {stats['python_cache_dirs']}")
        print(f"   Arquivos .pyc: {stats['pyc_files']}")
        print(f"   Arquivos temporários: {stats['temp_files']}")
        print(f"   Arquivos estáticos não utilizados: {stats['unused_static']}")
        return
    
    if args.analyze_static:
        unused_files = analyze_static_files(args.root_dir)
        if unused_files:
            print("📁 Arquivos estáticos potencialmente não utilizados:")
            for file in sorted(unused_files):
                print(f"   - {file}")
            print(f"\n💡 Total: {len(unused_files)} arquivos")
            print("⚠️  ATENÇÃO: Verifique manualmente antes de remover!")
        else:
            print("✅ Nenhum arquivo estático não utilizado encontrado.")
        return
    
    total_removed = 0
    total_freed = 0
    
    if args.parallel:
        total_removed, total_freed = parallel_cleanup(args.root_dir, args.dry_run)
    else:
        if args.python_cache or (not args.temp_files and not args.compress_logs):
            count, freed = cleanup_python_cache(args.root_dir, args.dry_run)
            total_removed += count
            total_freed += freed
        
        if args.temp_files or (not args.python_cache and not args.compress_logs):
            count, freed = cleanup_temp_files(args.root_dir, args.dry_run)
            total_removed += count
            total_freed += freed
        
        if not args.python_cache and not args.temp_files and not args.compress_logs:
            count, freed = cleanup_node_modules(args.root_dir, args.dry_run)
            total_removed += count
            total_freed += freed
        
        if args.compress_logs or (not args.python_cache and not args.temp_files):
            count, freed = compress_old_logs(log_dir, 7, args.dry_run)
            total_removed += count
            total_freed += freed
    
    if args.dry_run:
        print(f"🔍 [SIMULAÇÃO] Seriam removidos/processados {total_removed} itens ({total_freed} bytes / {total_freed/1024:.1f} KB)")
    else:
        print(f"✅ Limpeza concluída: {total_removed} itens processados ({total_freed} bytes / {total_freed/1024:.1f} KB)")

if __name__ == "__main__":
    main()
