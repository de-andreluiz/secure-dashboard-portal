BASE_DIR="${OXEN_BASE_DIR:-/opt/oxen/secure-dashboard-portal}"
SCRIPT_DIR="$BASE_DIR/scripts"
LOG_DIR="$BASE_DIR/logs"
CRON_FILE="/tmp/session_cleanup_cron"

echo "🔧 Configurando limpeza automática de sessões Flask..."

if [ ! -d "$LOG_DIR" ]; then
    echo "📁 Criando diretório de logs: $LOG_DIR"
    mkdir -p "$LOG_DIR"
fi

chmod +x "$SCRIPT_DIR/cleanup_sessions.py"

echo "⏰ Configurando crontab para limpeza automática..."

echo "0 2 * * * /usr/bin/python3 $SCRIPT_DIR/cleanup_sessions.py --max-age-hours 24" > "$CRON_FILE"

echo "0 */4 * * * /usr/bin/python3 $SCRIPT_DIR/cleanup_sessions.py --max-age-hours 4" >> "$CRON_FILE"

crontab "$CRON_FILE"
rm "$CRON_FILE"

echo "✅ Configuração concluída!"
echo ""
echo "📋 Tarefas cron instaladas:"
echo "   - Limpeza diária às 02:00 (sessões > 24h)"
echo "   - Limpeza a cada 4h (sessões > 4h)"
echo ""
echo "🛠️  Comandos úteis:"
echo "   Verificar status: crontab -l"
echo "   Limpeza manual: python3 $SCRIPT_DIR/cleanup_sessions.py --stats"
echo "   Simulação: python3 $SCRIPT_DIR/cleanup_sessions.py --dry-run"
echo "   Limpeza forçada: python3 $SCRIPT_DIR/cleanup_sessions.py --force-clean-all"
