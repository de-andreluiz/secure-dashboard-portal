# 📁 Gerenciamento de Sessões Flask

## 🎯 Resumo
A pasta `instance/flask_session` armazena as sessões ativas dos usuários da aplicação. Este documento explica como gerenciar e limpar essas sessões automaticamente.

## 📋 O que são esses arquivos?

### Estrutura das Sessões
```
instance/flask_session/
├── 5eb40f89b21bf97a92b98197ddc2fd00  # Sessão do usuário A
├── 970ce25798c99c75fff7eaa80ff5802e  # Sessão do usuário B  
└── df797616dfa4b76ab1501d101be16cbc  # Sessão do usuário C
```

### Conteúdo de cada arquivo
- **Nome**: Hash único da sessão (gerado pelo Flask)
- **Conteúdo**: Dados serializados da sessão
  - CPF do usuário
  - Nome do usuário  
  - Dashboards acessíveis
  - Timestamps de login/atividade
  - ID do servidor

### Configuração atual
```python
# config/config.py
SESSION_TYPE = 'filesystem'
SESSION_FILE_DIR = 'instance/flask_session'
PERMANENT_SESSION_LIFETIME = 30 minutos
```

## 🚨 Problemas Identificados

### Antes da automação:
- ❌ **Acumulação descontrolada**: 172+ arquivos antigos
- ❌ **Espaço desperdiçado**: 700KB+ de sessões expiradas
- ❌ **Sem limpeza automática**: Sessões nunca eram removidas
- ❌ **Performance degradada**: I/O desnecessário

### Agora com automação:
- ✅ **Limpeza automática**: Cron jobs configurados
- ✅ **Monitoramento**: Logs detalhados
- ✅ **Controle granular**: Diferentes períodos de retenção
- ✅ **Segurança**: Modo simulação disponível

## 🛠️ Scripts de Limpeza

### 1. Script Principal: `cleanup_sessions.py`

#### Comandos básicos:
```bash
# Verificar estatísticas atuais
python3 scripts/cleanup_sessions.py --stats

# Simular limpeza (não remove arquivos)
python3 scripts/cleanup_sessions.py --dry-run --max-age-hours 24

# Limpeza real de sessões antigas (>24h)
python3 scripts/cleanup_sessions.py --max-age-hours 24

# Limpar sessões de 4 horas ou mais
python3 scripts/cleanup_sessions.py --max-age-hours 4

# CUIDADO: Remove TODAS as sessões (força logout geral)
python3 scripts/cleanup_sessions.py --force-clean-all
```

#### Parâmetros disponíveis:
- `--session-dir`: Diretório das sessões (padrão: `instance/flask_session`)
- `--max-age-hours`: Idade máxima em horas (padrão: 24)
- `--dry-run`: Apenas simular, não remover
- `--stats`: Mostrar apenas estatísticas
- `--force-clean-all`: Remover todas as sessões

## ⏰ Automação Configurada

### Tarefas Cron Instaladas:
```cron
# Limpeza diária às 02:00 (sessões > 24h)
0 2 * * * /usr/bin/python3 /home/dashboards/Dashboards/scripts/cleanup_sessions.py --max-age-hours 24

# Limpeza a cada 4 horas (sessões > 4h)
0 */4 * * * /usr/bin/python3 /home/dashboards/Dashboards/scripts/cleanup_sessions.py --max-age-hours 4
```

### Logs gerados:
- **Local**: `/home/dashboards/Dashboards/logs/session_cleanup.log`
- **Formato**: Data/hora, nível, mensagem
- **Rotação**: Automática pelo Python logging

## 🔍 Monitoramento

### Verificar logs:
```bash
# Ver últimas 20 linhas do log
tail -20 logs/session_cleanup.log

# Acompanhar em tempo real
tail -f logs/session_cleanup.log

# Buscar por erros
grep ERROR logs/session_cleanup.log
```

### Verificar cron jobs:
```bash
# Listar tarefas cron ativas
crontab -l

# Ver logs do cron
grep CRON /var/log/syslog | tail -10
```

## 🚨 Situações de Emergência

### Muitas sessões ativas causando lentidão:
```bash
# Ver estatísticas atuais
python3 scripts/cleanup_sessions.py --stats

# Limpeza agressiva (sessões > 1 hora)
python3 scripts/cleanup_sessions.py --max-age-hours 1

# Se necessário, forçar logout de todos
python3 scripts/cleanup_sessions.py --force-clean-all
```

### Aplicação não consegue criar sessões:
```bash
# Verificar permissões do diretório
ls -la instance/flask_session/

# Recriar diretório se necessário
mkdir -p instance/flask_session
chmod 755 instance/flask_session
```

### Desabilitar automação temporariamente:
```bash
# Comentar linhas no crontab
crontab -e

# Ou remover completamente
crontab -r
```

## 📊 Estatísticas Típicas

### Aplicação saudável:
- **Sessões ativas**: 5-20 arquivos
- **Espaço usado**: < 50KB
- **Arquivo mais antigo**: < 4 horas

### Sinais de problema:
- **Sessões ativas**: > 100 arquivos
- **Espaço usado**: > 500KB  
- **Arquivo mais antigo**: > 24 horas

## 🔧 Manutenção

### Verificação semanal recomendada:
```bash
# 1. Verificar estatísticas
python3 scripts/cleanup_sessions.py --stats

# 2. Verificar logs
tail -50 logs/session_cleanup.log

# 3. Verificar cron
crontab -l

# 4. Testar limpeza manual se necessário
python3 scripts/cleanup_sessions.py --dry-run --max-age-hours 24
```

### Ajustar frequência se necessário:
- **Poucos usuários**: Limpeza diária pode ser suficiente
- **Muitos usuários**: Limpeza a cada 2 horas pode ser necessária
- **Ambiente de desenvolvimento**: Limpeza mais frequente para testes

## ⚡ Benefícios da Automação

1. **Performance**: Menos I/O no filesystem
2. **Espaço**: Liberação automática de armazenamento  
3. **Segurança**: Remoção de sessões órfãs
4. **Manutenção**: Zero intervenção manual necessária
5. **Monitoramento**: Logs para auditoria e troubleshooting

## 🎉 Conclusão

O sistema de limpeza automática de sessões está agora configurado e operacional. A aplicação irá manter automaticamente um número saudável de sessões, removendo as expiradas e liberando recursos do sistema.

**Status**: ✅ **OPERACIONAL**
**Próxima limpeza**: Verificar `crontab -l` para horários
**Monitoramento**: `tail -f logs/session_cleanup.log`
