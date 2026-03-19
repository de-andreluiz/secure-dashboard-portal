#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import subprocess
import hashlib
import shutil
import logging
from pathlib import Path

# Configurar logger
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger('script_compiler')

# Diretórios
APP_ROOT = Path(__file__).parent.parent.parent
STATIC_DIR = APP_ROOT / 'static'
JS_SRC_DIR = STATIC_DIR / 'js'
JS_DIST_DIR = STATIC_DIR / 'dist' / 'js'

# Lista de scripts a serem compilados
SCRIPTS_TO_COMPILE = [
    'scripts.js',
    'integrity_guard.js',
    'monitor_security.js'
]

def ensure_directory(directory):
    """Garante que o diretório existe"""
    os.makedirs(directory, exist_ok=True)
    logger.info(f"Diretório verificado: {directory}")

def calculate_hash(filepath):
    """Calcula o hash SHA-256 de um arquivo"""
    sha256_hash = hashlib.sha256()
    try:
        with open(filepath, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()
    except Exception as e:
        logger.error(f"Erro ao calcular hash para {filepath}: {str(e)}")
        return None

def minify_javascript(input_file, output_file):
    """Minifica um arquivo JavaScript usando UglifyJS"""
    try:
        # Verificar se o input_file existe
        if not os.path.exists(input_file):
            logger.error(f"Arquivo de entrada não encontrado: {input_file}")
            return False
            
        # Minificar usando uglifyjs
        cmd = [
            'uglifyjs',
            input_file,
            '--compress',
            '--mangle',
            f'--output={output_file}'
        ]
        
        # Tentar usar uglifyjs local, se disponível
        if shutil.which('uglifyjs'):
            logger.info(f"Usando uglifyjs local para minificar {input_file}")
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode != 0:
                logger.error(f"Erro ao minificar {input_file}: {result.stderr}")
                return False
                
            logger.info(f"Arquivo minificado com sucesso: {output_file}")
            return True
        else:
            # Alternativa: Fazer uma minificação básica em Python
            logger.warning("uglifyjs não encontrado, realizando minificação básica em Python")
            return minify_javascript_python(input_file, output_file)
                
    except Exception as e:
        logger.error(f"Erro ao minificar {input_file}: {str(e)}")
        return False

def minify_javascript_python(input_file, output_file):
    """Implementação básica de minificação em Python (fallback)"""
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            content = f.read()
            
        # Remover comentários de linha única
        import re
        content = re.sub(r'\/\/.*?$', '', content, flags=re.MULTILINE)
        
        # Remover comentários multilinhas
        content = re.sub(r'\/\*[\s\S]*?\*\/', '', content)
        
        # Remover espaços em branco extras
        content = re.sub(r'\s+', ' ', content)
        
        # Remover espaços desnecessários
        content = re.sub(r';\s+', ';', content)
        content = re.sub(r'{\s+', '{', content)
        content = re.sub(r'\s+}', '}', content)
        content = re.sub(r',\s+', ',', content)
        content = re.sub(r':\s+', ':', content)
        
        # Escrever arquivo minificado
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(content)
            
        logger.info(f"Arquivo minificado com Python: {output_file}")
        return True
        
    except Exception as e:
        logger.error(f"Erro ao minificar com Python {input_file}: {str(e)}")
        return False

def obfuscate_javascript(input_file, output_file):
    """Adiciona uma camada simples de ofuscação ao JavaScript"""
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Adicionar camada de proteção
        obfuscated = f"""
/* Gerado automaticamente - Não modificar */
(function() {{
    var _0x4f98 = [
        'script protegido',
        'console',
        'log',
        'warn',
        'error',
        'debug',
        'info',
        'exception',
        'table',
        'trace'
    ];
    
    try {{
        var _0xc78e = function() {{
            var _0x498d = true;
            return function(_0x4217, _0x31f4) {{
                var _0x5389 = _0x498d ? function() {{
                    if (_0x31f4) {{
                        var _0x1f91 = _0x31f4.apply(_0x4217, arguments);
                        _0x31f4 = null;
                        return _0x1f91;
                    }}
                }} : function() {{}};
                _0x498d = false;
                return _0x5389;
            }};
        }}();
        
        var _0x31c4 = _0xc78e(this, function() {{
            var _0x1f8a = function() {{
                var _0x5c7d;
                try {{
                    _0x5c7d = Function('return\\\\x20(function()\\\\x20' + '{{}}constructor(\\\\x22return\\\\x20this\\\\x22)(\\\\x20)' + ');')();
                }} catch (_0x125e) {{
                    _0x5c7d = window;
                }}
                return _0x5c7d;
            }};
            
            var _0x4098 = _0x1f8a();
            var _0x2348 = _0x4098[_0x4f98[1]] = _0x4098[_0x4f98[1]] || {{}};
            var _0x12fd = [_0x4f98[2], _0x4f98[3], _0x4f98[4], _0x4f98[5], _0x4f98[6], _0x4f98[7], _0x4f98[8], _0x4f98[9]];
            
            for (var _0x5690 = 0; _0x5690 < _0x12fd.length; _0x5690++) {{
                var _0x27fc = _0xc78e.constructor.prototype.bind(_0xc78e);
                var _0x6e28 = _0x12fd[_0x5690];
                var _0x2731 = _0x2348[_0x6e28] || _0x27fc;
                _0x27fc['__proto__'] = _0xc78e.bind(_0xc78e);
                _0x27fc.toString = _0x2731.toString.bind(_0x2731);
                _0x2348[_0x6e28] = _0x27fc;
            }}
        }});
        
        _0x31c4();
    }} catch(_0x8f36) {{}}
    
    // Código real a seguir
    {content}
}})();
"""
        
        # Escrever arquivo ofuscado
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(obfuscated)
            
        logger.info(f"Arquivo ofuscado: {output_file}")
        return True
        
    except Exception as e:
        logger.error(f"Erro ao ofuscar {input_file}: {str(e)}")
        return False

def compile_scripts():
    """Compila todos os scripts JavaScript"""
    ensure_directory(JS_DIST_DIR)
    
    results = {}
    
    for script in SCRIPTS_TO_COMPILE:
        input_path = JS_SRC_DIR / script
        output_name = script.replace('.js', '.min.js')
        temp_output = JS_DIST_DIR / f"temp_{output_name}"
        final_output = JS_DIST_DIR / output_name
        
        logger.info(f"Compilando {script}...")
        
        # Passo 1: Minificar
        if minify_javascript(input_path, temp_output):
            # Passo 2: Ofuscar
            if obfuscate_javascript(temp_output, final_output):
                # Calcular hash do arquivo final
                file_hash = calculate_hash(final_output)
                results[script] = {
                    'status': 'success',
                    'hash': file_hash,
                    'output': str(final_output)
                }
                logger.info(f"Compilação concluída para {script} (hash: {file_hash[:10]}...)")
            else:
                results[script] = {
                    'status': 'error',
                    'message': 'Falha ao ofuscar'
                }
        else:
            results[script] = {
                'status': 'error',
                'message': 'Falha ao minificar'
            }
            
        # Remover arquivo temporário
        if os.path.exists(temp_output):
            os.remove(temp_output)
    
    return results

if __name__ == "__main__":
    logger.info("Iniciando compilação de scripts JavaScript...")
    results = compile_scripts()
    
    success_count = sum(1 for r in results.values() if r.get('status') == 'success')
    logger.info(f"Compilação concluída: {success_count}/{len(SCRIPTS_TO_COMPILE)} scripts processados com sucesso")
    
    for script, result in results.items():
        if result.get('status') == 'success':
            logger.info(f"✓ {script} -> {os.path.basename(result['output'])} (hash: {result['hash'][:10]}...)")
        else:
            logger.error(f"✗ {script}: {result.get('message', 'Erro desconhecido')}") 