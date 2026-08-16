#!/usr/bin/env python3
"""
Migra de uma vez todas as senhas em texto puro (legado, ex.: PIN numérico) de
users_dashboard para hash bcrypt.

Rode este script UMA VEZ, antes de fazer deploy de uma versão do app cujo
verify_password() já não aceita mais comparação em texto puro (ver
app/utils/password_utils.py). Depois de rodado, nenhuma conta fica bloqueada
por falta de migração, porque a migração já foi feita em lote aqui, e não
depende mais do próximo login de cada usuário.

Uso:
    python scripts/migrate_legacy_passwords.py           # aplica as mudanças
    python scripts/migrate_legacy_passwords.py --dry-run # só mostra quantas senhas seriam migradas, sem alterar nada
"""
import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.utils.db import connect
from app.utils.password_utils import hash_password


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true', help='Não grava no banco, só reporta o que seria migrado')
    args = parser.parse_args()

    conn = connect(timeout=30)
    cursor = conn.cursor()

    cursor.execute("SELECT usuario, senha FROM users_dashboard WHERE senha NOT LIKE '$2%'")
    legacy_rows = cursor.fetchall()

    if not legacy_rows:
        print("Nenhuma senha em texto puro encontrada. Nada a migrar.")
        conn.close()
        return

    print(f"Encontradas {len(legacy_rows)} senha(s) em texto puro.")

    if args.dry_run:
        for row in legacy_rows:
            print(f"  [dry-run] usuario={row.usuario} seria migrado para bcrypt")
        conn.close()
        return

    migrados = 0
    for row in legacy_rows:
        novo_hash = hash_password(row.senha)
        cursor.execute(
            "UPDATE users_dashboard SET senha = %s WHERE usuario = %s",
            (novo_hash, row.usuario),
        )
        migrados += 1
        print(f"  usuario={row.usuario} migrado para bcrypt")

    conn.commit()
    conn.close()
    print(f"Concluído: {migrados} senha(s) migrada(s) para bcrypt.")


if __name__ == '__main__':
    main()
