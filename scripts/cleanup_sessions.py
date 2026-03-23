#!/usr/bin/env python3

import os
import time
import logging
from datetime import datetime, timedelta
import argparse

BASE_DIR = os.getenv('OXEN_BASE_DIR', '/opt/oxen/secure-dashboard-portal')
log_dir = os.getenv('OXEN_LOG_DIR', os.path.join(BASE_DIR, 'logs'))
os.makedirs(log_dir, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(log_dir, 'session_cleanup.log')),
        logging.StreamHandler()
    ]
)

def cleanup_sessions(session_dir, max_age_hours=24, dry_run=False):
    """
    Remove arquivos de sessão antigos
    
    Args:
        session_dir (str): Diretório das sessões
        max_age_hours (int): Idade máxima em horas para manter sessões
        dry_run (bool): Se True, apenas simula a remoção
    
    Returns:
        tuple: (arquivos_removidos, espaço_liberado_bytes)
    """
    if not os.path.exists(session_dir):
        logging.warning(f"Diretório de sessões não encontrado: {session_dir}")
        return 0, 0
    
    cutoff_time = time.time() - (max_age_hours * 3600)
    removed_count = 0
    bytes_freed = 0
    
    logging.info(f"Iniciando limpeza de sessões em: {session_dir}")
    logging.info(f"Removendo arquivos mais antigos que: {datetime.fromtimestamp(cutoff_time)}")
    
    try:
        for filename in os.listdir(session_dir):
            filepath = os.path.join(session_dir, filename)
            
            if not os.path.isfile(filepath):
                continue
                
            file_mtime = os.path.getmtime(filepath)
            
            if file_mtime < cutoff_time:
                file_size = os.path.getsize(filepath)
                
                if dry_run:
                    logging.info(f"[DRY-RUN] Removeria: {filename} ({file_size} bytes)")
                else:
                    try:
                        os.remove(filepath)
                        logging.info(f"Removido: {filename} ({file_size} bytes)")
                    except OSError as e:
                        logging.error(f"Erro ao remover {filename}: {e}")
                        continue
                
                removed_count += 1
                bytes_freed += file_size
                
    except Exception as e:
        logging.error(f"Erro durante limpeza: {e}")
        return removed_count, bytes_freed
    
    if dry_run:
        logging.info(f"[DRY-RUN] Seriam removidos {removed_count} arquivos ({bytes_freed} bytes)")
    else:
        logging.info(f"Limpeza concluída: {removed_count} arquivos removidos ({bytes_freed} bytes liberados)")
    
    return removed_count, bytes_freed

def get_session_stats(session_dir):
    """Retorna estatísticas do diretório de sessões"""
    if not os.path.exists(session_dir):
        return {"total_files": 0, "total_size": 0, "oldest_file": None, "newest_file": None}
    
    total_files = 0
    total_size = 0
    oldest_time = None
    newest_time = None
    
    for filename in os.listdir(session_dir):
        filepath = os.path.join(session_dir, filename)
        if os.path.isfile(filepath):
            total_files += 1
            file_size = os.path.getsize(filepath)
            total_size += file_size
            
            file_mtime = os.path.getmtime(filepath)
            if oldest_time is None or file_mtime < oldest_time:
                oldest_time = file_mtime
            if newest_time is None or file_mtime > newest_time:
                newest_time = file_mtime
    
    return {
        "total_files": total_files,
        "total_size": total_size,
        "oldest_file": datetime.fromtimestamp(oldest_time) if oldest_time else None,
        "newest_file": datetime.fromtimestamp(newest_time) if newest_time else None
    }

def main():
    parser = argparse.ArgumentParser(description='Limpeza de sessões Flask expiradas')
    parser.add_argument('--session-dir', 
                       default=os.path.join(BASE_DIR, 'instance', 'flask_session'),
                       help='Diretório das sessões Flask')
    parser.add_argument('--max-age-hours', type=int, default=24,
                       help='Idade máxima em horas para manter sessões (padrão: 24)')
    parser.add_argument('--dry-run', action='store_true',
                       help='Apenas simular a remoção, não remover arquivos')
    parser.add_argument('--stats', action='store_true',
                       help='Mostrar apenas estatísticas, não fazer limpeza')
    parser.add_argument('--force-clean-all', action='store_true',
                       help='Remover TODAS as sessões (força logout de todos os usuários)')
    
    args = parser.parse_args()
    
    if args.stats:
        stats = get_session_stats(args.session_dir)
        print(f"📊 Estatísticas das Sessões:")
        print(f"   Total de arquivos: {stats['total_files']}")
        print(f"   Espaço ocupado: {stats['total_size']} bytes ({stats['total_size']/1024:.1f} KB)")
        print(f"   Arquivo mais antigo: {stats['oldest_file']}")
        print(f"   Arquivo mais recente: {stats['newest_file']}")
        return
    
    if args.force_clean_all:
        if not args.dry_run:
            confirm = input("⚠️  ATENÇÃO: Isso irá deslogar TODOS os usuários! Continuar? [y/N]: ")
            if confirm.lower() != 'y':
                print("Operação cancelada.")
                return
        
        args.max_age_hours = 0
    
    removed, freed = cleanup_sessions(args.session_dir, args.max_age_hours, args.dry_run)
    
    if args.dry_run:
        print(f"🔍 [SIMULAÇÃO] Seriam removidos {removed} arquivos ({freed} bytes)")
    else:
        print(f"✅ Limpeza concluída: {removed} arquivos removidos ({freed} bytes liberados)")

if __name__ == "__main__":
    main()
