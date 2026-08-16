"""
Utilitários para gerenciamento de senhas
Versão simplificada para compatibilidade
"""

def hash_password(password):
    """Gera um hash bcrypt para a senha fornecida."""
    import bcrypt
    if isinstance(password, str):
        password = password.encode('utf-8')
    return bcrypt.hashpw(password, bcrypt.gensalt(12)).decode('utf-8')

def verify_password(stored_hash, provided_password):
    """
    Verifica se a senha fornecida corresponde ao hash armazenado.
    Suporta apenas hashes bcrypt ($2a$/$2b$/$2y$). Senhas em texto puro não são
    mais aceitas - rode scripts/migrate_legacy_passwords.py antes de fazer
    deploy desta versão, para converter qualquer senha legada existente.
    """
    if not stored_hash or not isinstance(stored_hash, str) or not stored_hash.startswith('$2'):
        return False

    import bcrypt
    try:
        if isinstance(provided_password, str):
            provided_password = provided_password.encode('utf-8')
        return bcrypt.checkpw(provided_password, stored_hash.encode('utf-8'))
    except Exception as e:
        from app.utils.logging_setup import log_error
        log_error(f"[ERRO] Falha na verificação bcrypt: {e}")
        return False
