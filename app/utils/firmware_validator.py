#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import hashlib
import json
import logging
import platform
import socket
import uuid
import subprocess
import threading
from datetime import datetime

logger = logging.getLogger('firmware_validator')
logger.setLevel(logging.INFO)

class FirmwareValidator:
    """
    Classe para validar a integridade do ambiente de execução (firmware).
    Esta classe verifica diversos aspectos do sistema para identificar possíveis adulterações.
    """
    
    def __init__(self, config_path=None):
        """
        Inicializa o validador de firmware.
        
        Args:
            config_path (str, optional): Caminho para o arquivo de configuração.
        """
        self.baseline = {}
        self.last_check = None
        self.config_path = config_path or os.path.join(os.path.dirname(__file__), 'firmware_baseline.json')
        self.system_info = {}
        self.critical_paths = [
            '/etc/passwd',
            '/etc/hosts',
            '/etc/hostname',
            '/etc/resolv.conf',
            '/etc/ssl',
            '/proc/cpuinfo',
            '/proc/version'
        ]
        
        self.load_baseline()
    
    def load_baseline(self):
        """Carrega a linha de base de comparação para a validação."""
        try:
            if os.path.exists(self.config_path):
                with open(self.config_path, 'r') as f:
                    self.baseline = json.load(f)
                # log removido a pedido do usuário
            else:
                logger.warning(f"Arquivo de baseline não encontrado em {self.config_path}")
                self.baseline = {}
        except Exception as e:
            logger.error(f"Erro ao carregar baseline: {str(e)}")
            self.baseline = {}
    
    def save_baseline(self):
        """Salva a linha de base atual."""
        try:
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            
            with open(self.config_path, 'w') as f:
                json.dump(self.baseline, f, indent=2)
            logger.info(f"Baseline salva em {self.config_path}")
        except Exception as e:
            logger.error(f"Erro ao salvar baseline: {str(e)}")
    
    def collect_system_info(self):
        """Coleta informações do sistema para validação."""
        info = {}
        
        info['platform'] = platform.platform()
        info['machine'] = platform.machine()
        info['processor'] = platform.processor()
        info['python_version'] = platform.python_version()
        
        try:
            info['hostname'] = socket.gethostname()
            info['fqdn'] = socket.getfqdn()
        except Exception as e:
            logger.warning(f"Erro ao coletar informações de rede: {str(e)}")
        
        try:
            if os.path.exists('/sys/class/net'):
                macs = []
                for interface in os.listdir('/sys/class/net'):
                    mac_path = f"/sys/class/net/{interface}/address"
                    if os.path.exists(mac_path):
                        with open(mac_path, 'r') as f:
                            mac = f.read().strip()
                            if mac:
                                macs.append(mac)
                if macs:
                    info['mac_addresses'] = macs
        except Exception as e:
            logger.warning(f"Erro ao coletar endereços MAC: {str(e)}")
        
        try:
            info['machine_id'] = None
            if os.path.exists('/etc/machine-id'):
                with open('/etc/machine-id', 'r') as f:
                    info['machine_id'] = f.read().strip()
            elif os.path.exists('/var/lib/dbus/machine-id'):
                with open('/var/lib/dbus/machine-id', 'r') as f:
                    info['machine_id'] = f.read().strip()
        except Exception as e:
            logger.warning(f"Erro ao coletar ID da máquina: {str(e)}")
        
        info['file_hashes'] = {}
        for path in self.critical_paths:
            if os.path.exists(path):
                info['file_hashes'][path] = self.calculate_file_hash(path)
        
        try:
            info['running_processes'] = []
            if platform.system() == 'Linux':
                output = subprocess.check_output(['ps', '-eo', 'comm'], universal_newlines=True)
                processes = [p.strip() for p in output.splitlines()[1:] if p.strip()]
                info['running_processes'] = sorted(set(processes))
        except Exception as e:
            logger.warning(f"Erro ao coletar processos em execução: {str(e)}")
        
        info['timestamp'] = datetime.now().isoformat()
        
        self.system_info = info
        return info
    
    def calculate_file_hash(self, filepath):
        """Calcula o hash SHA-256 de um arquivo."""
        if not os.path.exists(filepath):
            return None
            
        if os.path.isdir(filepath):
            return self.calculate_dir_hash(filepath)
            
        try:
            sha256_hash = hashlib.sha256()
            with open(filepath, "rb") as f:
                for byte_block in iter(lambda: f.read(4096), b""):
                    sha256_hash.update(byte_block)
            return sha256_hash.hexdigest()
        except Exception as e:
            logger.error(f"Erro ao calcular hash para {filepath}: {str(e)}")
            return None
    
    def calculate_dir_hash(self, dirpath):
        """Calcula um hash representativo para um diretório."""
        hashes = {}
        try:
            for root, dirs, files in os.walk(dirpath, topdown=True, followlinks=False):
                for name in files:
                    filepath = os.path.join(root, name)
                    if os.path.isfile(filepath):
                        file_hash = self.calculate_file_hash(filepath)
                        if file_hash:
                            rel_path = os.path.relpath(filepath, dirpath)
                            hashes[rel_path] = file_hash
            
            combined = json.dumps(hashes, sort_keys=True)
            return hashlib.sha256(combined.encode()).hexdigest()
        except Exception as e:
            logger.error(f"Erro ao calcular hash para diretório {dirpath}: {str(e)}")
            return None
    
    def create_baseline(self):
        """Cria uma nova linha de base a partir do estado atual do sistema."""
        self.collect_system_info()
        self.baseline = {
            'system_info': self.system_info,
            'created_at': datetime.now().isoformat(),
            'version': '1.0'
        }
        self.save_baseline()
        return self.baseline
    
    def validate_system(self):
        """
        Valida o sistema contra a linha de base.
        
        Returns:
            dict: Resultado da validação com detalhes de discrepâncias.
        """
        if not self.baseline or not self.baseline.get('system_info'):
            logger.warning("Baseline não encontrada. Execute create_baseline() primeiro.")
            return {
                'valid': False,
                'error': 'Baseline não encontrada',
                'timestamp': datetime.now().isoformat()
            }
        
        baseline_info = self.baseline['system_info']
        current_info = self.collect_system_info()
        
        discrepancies = []
        
        for key in ['platform', 'machine', 'processor']:
            if key in baseline_info and key in current_info:
                if baseline_info[key] != current_info[key]:
                    discrepancies.append({
                        'type': 'system_info',
                        'key': key,
                        'baseline': baseline_info[key],
                        'current': current_info[key]
                    })
        
        if 'machine_id' in baseline_info and 'machine_id' in current_info:
            if baseline_info['machine_id'] != current_info['machine_id']:
                discrepancies.append({
                    'type': 'machine_id',
                    'baseline': baseline_info['machine_id'],
                    'current': current_info['machine_id']
                })
        
        baseline_hashes = baseline_info.get('file_hashes', {})
        current_hashes = current_info.get('file_hashes', {})
        
        for path, baseline_hash in baseline_hashes.items():
            if path in current_hashes:
                if baseline_hash != current_hashes[path]:
                    discrepancies.append({
                        'type': 'file_hash',
                        'path': path,
                        'baseline': baseline_hash,
                        'current': current_hashes[path]
                    })
            else:
                discrepancies.append({
                    'type': 'file_missing',
                    'path': path
                })
        
        baseline_procs = set(baseline_info.get('running_processes', []))
        current_procs = set(current_info.get('running_processes', []))
        
        suspicious_processes = [
            'tcpdump', 'wireshark', 'ettercap', 'bettercap', 'burpsuite',
            'nmap', 'metasploit', 'aircrack', 'ettercap', 'hydra',
            'john', 'debugfs', 'strace', 'ltrace', 'gdb', 'frida', 'radare2'
        ]
        
        for proc in current_procs:
            if proc in suspicious_processes and proc not in baseline_procs:
                discrepancies.append({
                    'type': 'suspicious_process',
                    'process': proc
                })
        
        self.last_check = {
            'timestamp': datetime.now().isoformat(),
            'discrepancies': discrepancies
        }
        
        result = {
            'valid': len(discrepancies) == 0,
            'timestamp': datetime.now().isoformat(),
            'discrepancies': discrepancies
        }
        
        if not result['valid']:
            logger.warning(f"Validação de firmware falhou com {len(discrepancies)} discrepâncias")
        
        return result
    
    def get_last_check_results(self):
        """Retorna os resultados da última verificação."""
        if not self.last_check:
            return None
        return self.last_check

def validate_system_integrity(config_path=None):
    """
    Valida a integridade do sistema contra a baseline.
    
    Args:
        config_path (str, opcional): Caminho para o arquivo de configuração
        
    Returns:
        dict: Resultado da validação
    """
    validator = FirmwareValidator(config_path)
    return validator.validate_system()

def create_system_baseline(config_path=None):
    """
    Cria uma nova baseline do sistema atual.
    
    Args:
        config_path (str, opcional): Caminho para salvar a baseline
        
    Returns:
        dict: A baseline criada
    """
    validator = FirmwareValidator(config_path)
    return validator.create_baseline()

def async_validate_system(config_path=None, callback=None):
    """
    Executa validação do sistema em uma thread separada.
    
    Args:
        config_path (str, optional): Caminho para o arquivo de configuração.
        callback (callable, optional): Função a ser chamada com o resultado.
    """
    def _validate():
        try:
            result = validate_system_integrity(config_path)
            if callback:
                callback(result)
        except Exception as e:
            logger.error(f"Erro na validação assíncrona: {str(e)}")
            if callback:
                callback({'valid': False, 'error': str(e)})
    thread = threading.Thread(target=_validate)
    thread.daemon = True
    thread.start()
    return thread

if __name__ == "__main__":
    print("Criando baseline...")
    baseline = create_system_baseline()
    print(f"Baseline criada com {len(baseline['system_info']['file_hashes'])} arquivos monitorados")
    
    print("\nValidando sistema...")
    result = validate_system_integrity()
    if result['valid']:
        print("Sistema validado com sucesso!")
    else:
        print(f"Validação falhou! {len(result['discrepancies'])} discrepâncias encontradas:")
        for d in result['discrepancies']:
            print(f"- {d['type']}: {d.get('path', d.get('key', d.get('process', 'N/A')))}") 