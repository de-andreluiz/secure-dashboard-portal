# 🛠️ Scripts de Manutenção - Dashboards da Empresa Cliente (PoC)

Esta pasta contém scripts de exemplo para manutenção e operação da aplicação no contexto de uma Prova de Conceito (PoC) desenvolvida para portfólio.

## 🚀 Como a aplicação inicia

- **Ponto de entrada**: `app:app` servido pelo Gunicorn usando `gunicorn_config.py`
- **Host/Porta**: `0.0.0.0:5500`
- **Sessões/Logs**: usa `instance/flask_session` e `logs/`

### Início rápido (Gunicorn)
```bash
cd /home/dashboards/Dashboards
python3 -m venv venv
source venv/bin/activate
pip install -r /home/dashboards/Dashboards/requirements.txt
mkdir -p /home/dashboards/Dashboards/instance/flask_session /home/dashboards/Dashboards/logs
gunicorn -c /home/dashboards/Dashboards/gunicorn_config.py app:app
```

### Produção sugerida (Gunicorn)
```bash
cd /home/dashboards/Dashboards
source venv/bin/activate
pip install gunicorn
gunicorn -c /home/dashboards/Dashboards/gunicorn_config.py app:app
```

### Build de estáticos (opcional)
```bash
cd /home/dashboards/Dashboards
npm install
npm run build
```

### Acesso e verificação
- **App**: `http://localhost:5500`
- **Logs de sessões**: `tail -f /home/dashboards/Dashboards/logs/session_cleanup.log`

### Serviço (systemd)

Criar serviço para iniciar a aplicação na VM automaticamente:

```bash
sudo tee /etc/systemd/system/Dashboards.service >/dev/null <<'EOF'
[Unit]
Description=Dashboards Flask (Gunicorn)
After=network.target

[Service]
User=dashboards
Group=dashboards
WorkingDirectory=/home/dashboards/Dashboards
EnvironmentFile=/etc/dashboards.env
ExecStart=/home/dashboards/Dashboards/venv/bin/gunicorn -c /home/dashboards/Dashboards/gunicorn_config.py app:app
Restart=always
RestartSec=5
KillSignal=SIGQUIT
TimeoutStopSec=30

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable Dashboards.service
sudo systemctl start Dashboards.service
sudo systemctl status Dashboards.service --no-pager
```

Arquivo de ambiente (credenciais/DB):
```bash
sudo tee /etc/dashboards.env >/dev/null <<'EOF'
DB_HOST=<SEU_HOST>
DB_PORT=1433
DB_NAME=<SEU_BANCO>
DB_USER=<SEU_USUARIO>
DB_PASSWORD=<SUA_SENHA>
DB_ENCRYPT=yes
DB_TRUST_SERVER_CERT=yes
EOF
```

Comandos úteis:
```bash
journalctl -u Dashboards.service -f
sudo systemctl restart Dashboards.service
curl -I http://localhost:5500
```

Observações:
- Se usar proxy (Nginx/Apache), altere o bind do Gunicorn para `127.0.0.1:5500` e exponha só 80/443 no firewall.
- Após editar o unit/ambiente, rode `sudo systemctl daemon-reload` e reinicie o serviço.

## 🔐 Firewall (UFW) — portas essenciais

Resumo da configuração recomendada para expor somente o necessário:

- **Política padrão**: negar entradas, permitir saídas
- **SSH**: porta 22/tcp liberada com `limit`
- **Aplicação**: porta 5500/tcp (ou restrita a IPs confiáveis)
- **Proxy (opcional)**: se usar Nginx/Apache, exponha apenas 80/443

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing

sudo ufw allow 22/tcp comment 'SSH'
sudo ufw limit 22/tcp

# Aplicação (direto)
sudo ufw allow 5500/tcp comment 'Dashboards Flask'

# OU restringir 5500 a uma rede específica
# sudo ufw delete allow 5500/tcp
# sudo ufw allow from 203.0.113.0/24 to any port 5500 proto tcp comment 'Dashboards restrito'

# Se usar proxy reverso (Nginx/Apache)
# sudo ufw allow 80/tcp comment 'HTTP'
# sudo ufw allow 443/tcp comment 'HTTPS'

sudo ufw enable
sudo ufw status verbose
```

Observações:
- Libere o SSH antes de `ufw enable` para evitar bloqueio de acesso remoto.
- Em produção com proxy, deixe o serviço Flask em `127.0.0.1:5500` e exponha apenas 80/443 no UFW.

## 📋 Scripts Ativos

### 🔄 **Limpeza de Sessões (Automático)**

#### `cleanup_sessions.py`
- **Função**: Limpeza automática de sessões Flask expiradas
- **Execução**: Automática via cron (configurado)
- **Logs**: `/logs/session_cleanup.log`

```bash
# Comandos principais
python3 scripts/cleanup_sessions.py --stats          # Ver estatísticas
python3 scripts/cleanup_sessions.py --dry-run       # Simular limpeza
python3 scripts/cleanup_sessions.py --force-clean-all  # Emergência
```

#### `setup_session_cleanup.sh`
- **Função**: Configurar automação de limpeza de sessões
- **Uso**: Executar uma vez para configurar cron jobs
- **Status**: ✅ Já configurado

---

### 🔒 **Segurança e Build**

#### `obfuscate.js`
- **Função**: Ofuscação de código JavaScript para segurança
- **Execução**: Durante build (`npm run build`)
- **Arquivos**: Processa scripts em `/static/js/` → `/static/dist/js/`
- **Importância**: 🔴 **CRÍTICO** para segurança

```bash
npm run obfuscate:js
npm run build
```

---

### 🧹 **Manutenção Geral**

#### `maintenance_cleanup.py`
- **Função**: Limpeza geral da aplicação (cache, temporários)
- **Execução**: Manual ou agendada
- **Logs**: `/logs/maintenance.log`

```bash
# Comandos úteis
python3 scripts/maintenance_cleanup.py --stats              # Estatísticas
python3 scripts/maintenance_cleanup.py --dry-run           # Simular
python3 scripts/maintenance_cleanup.py --python-cache      # Apenas cache Python
python3 scripts/maintenance_cleanup.py --analyze-static    # Arquivos não usados
```


---

## ⏰ **Automações Configuradas**

### Cron Jobs Ativos:
```cron
# Limpeza de sessões (automática)
0 2 * * *   python3 /home/dashboards/Dashboards/scripts/cleanup_sessions.py --max-age-hours 24
0 */4 * * * python3 /home/dashboards/Dashboards/scripts/cleanup_sessions.py --max-age-hours 4
```

### Verificar automações:
```bash
crontab -l                    # Ver tarefas cron
tail -f logs/session_cleanup.log  # Monitorar limpeza de sessões
```

---

## 🗂️ **Estrutura de Arquivos**

```
scripts/
├── README.md                    # Este arquivo
├── cleanup_sessions.py          # 🔄 Limpeza de sessões (automático)
├── setup_session_cleanup.sh     # ⚙️  Configuração de automação
├── maintenance_cleanup.py       # 🧹 Manutenção geral (inclui análise de arquivos estáticos)
└── obfuscate.js                 # 🔒 Ofuscação de JavaScript
```

---

## 🚀 **Rotina de Manutenção Recomendada**

### **Semanal:**
```bash
# 1. Verificar limpeza de sessões
python3 scripts/cleanup_sessions.py --stats

# 2. Verificar arquivos para limpeza
python3 scripts/maintenance_cleanup.py --stats

# 3. Ver logs de automação
tail -20 logs/session_cleanup.log
```

### **Mensal:**
```bash
# 1. Limpeza geral
python3 scripts/maintenance_cleanup.py --dry-run
python3 scripts/maintenance_cleanup.py

# 2. Análise de arquivos estáticos
python3 scripts/maintenance_cleanup.py --analyze-static
```

### **Desenvolvimento:**
```bash
# Build com ofuscação
npm run build

# Limpeza de cache durante desenvolvimento
python3 scripts/maintenance_cleanup.py --python-cache
```

---

## 📊 **Monitoramento**

### **Logs importantes:**
- `logs/session_cleanup.log` - Limpeza automática de sessões
- `logs/maintenance.log` - Manutenção geral
- `logs/app.log` - Aplicação principal

### **Verificações de saúde:**
```bash
# Tamanho dos logs
du -sh logs/

# Arquivos de sessão atuais
python3 scripts/cleanup_sessions.py --stats

# Cache Python acumulado
python3 scripts/maintenance_cleanup.py --stats
```

---

## ⚠️ **Importante**

1. **Nunca remover** `obfuscate.js` - essencial para segurança
2. **Automação configurada** - sessões são limpas automaticamente
3. **Backups preservados** - scripts não removem backups importantes
4. **Logs rotativos** - sistema gerencia logs automaticamente

---

## 🔧 **Troubleshooting**

### **Sessões acumulando:**
```bash
# Verificar automação
crontab -l
# Limpeza manual forçada
python3 scripts/cleanup_sessions.py --force-clean-all
```

### **Cache ocupando espaço:**
```bash
# Limpeza de cache
python3 scripts/maintenance_cleanup.py --python-cache
```

### **Build falhando:**
```bash
# Verificar Node.js e dependências
npm install
npm run obfuscate:js
```

---

## ⚡ **Otimizações de Performance**

### **Cache de Arquivos Estáticos**
- Cache habilitado para arquivos estáticos em produção
- Arquivos CSS, JS e imagens são servidos com headers de cache apropriados
- Melhora significativa no tempo de carregamento para usuários recorrentes

### **Tailwind CSS com Purge**
- Purge automático habilitado via `tailwind.config.js`
- Remove classes CSS não utilizadas dos templates HTML
- Reduz drasticamente o tamanho do arquivo CSS final
- Configurado para escanear: `app/templates/**/*.html` e `app/static/js/**/*.js`

**Para aplicar o purge após mudanças nos templates:**
```bash
npm run build
```

**Benefícios:**
- CSS final muito menor (redução típica de 70-90%)
- Carregamento mais rápido da página
- Menor uso de banda

---

**Status**: ✅ **Totalmente Operacional**  
**Última atualização**: Scripts reorganizados e otimizados  
**Manutenção**: Zero intervenção manual necessária
