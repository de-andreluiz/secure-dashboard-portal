"""
Utilitários para gerenciamento de senhas
Versão simplificada para compatibilidade
"""

def hash_password(password):
    """Gera um hash bcrypt para a senha fornecida."""
    try:
        import bcrypt
        if isinstance(password, bytes):
            password = password.decode('utf-8')
        return bcrypt.hashpw(password, bcrypt.gensalt(12))
    except Exception as e:
        from app.utils.logging_setup import log_error
        log_error(f"[ERRO] Falha ao gerar hash: {e}")
        # Fallback para senha em texto plano (não recomendado)
        return password

def verify_password(stored_hash, provided_password):
    """
    Verifica se a senha fornecida corresponde ao hash armazenado.
    Implementação robusta que suporta tanto $2a$ quanto $2b$ (Spark)
    """
    # Caso 1: Hash bcrypt ($2a$ ou $2b$...)
    if stored_hash and isinstance(stored_hash, str) and stored_hash.startswith('$2'):
        try:
            import bcrypt
            
            # Correção para hashes $2b$ gerados pelo Spark
            # O python-bcrypt só suporta $2a$, então precisamos converter
            if stored_hash.startswith('$2b$'):
                # Extrair o salt e o hash
                salt_part = stored_hash[:29].replace('$2b$', '$2a$')
                
                # Log para debug
                from app.utils.logging_setup import log_info
                log_info(f"[DEBUG] Convertendo hash $2b$ para $2a$: {stored_hash[:10]}... -> {salt_part[:10]}...")
            else:
                salt_part = stored_hash[:29]
            
            # Gerar hash da senha fornecida com o mesmo salt
            if isinstance(provided_password, bytes):
                provided_password = provided_password.decode('utf-8')
                
            # Gerar novo hash com o salt convertido
            new_hash = bcrypt.hashpw(provided_password, salt_part)
            
            # Para hashes $2b$, comparar ignorando o prefixo
            if stored_hash.startswith('$2b$'):
                stored_suffix = stored_hash[29:]
                new_suffix = new_hash[29:]
                return stored_suffix == new_suffix
            
            # Para hashes $2a$, comparar normalmente
            return new_hash == stored_hash
        except Exception as e:
            from app.utils.logging_setup import log_error
            log_error(f"[ERRO] Falha na verificação bcrypt: {e}")
            
            # Fallback para comparação direta (caso de emergência)
            if isinstance(stored_hash, bytes):
                stored_hash = stored_hash.decode('utf-8')
            if isinstance(provided_password, bytes):
                provided_password = provided_password.decode('utf-8')
            return stored_hash == provided_password
    
    # Caso 2: Texto plano (comparação direta)
    else:
        if isinstance(stored_hash, bytes):
            stored_hash = stored_hash.decode('utf-8')
        if isinstance(provided_password, bytes):
            provided_password = provided_password.decode('utf-8')
        return stored_hash == provided_password
