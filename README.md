# Secure Dashboard Portal — OXEN

## Descrição
Este projeto implementa um portal corporativo de dashboards para a empresa fictícia **OXEN**, com foco em **segurança de aplicação**, **governança de acesso** e **observabilidade operacional**.  
O sistema autentica usuários, valida sessão ativa, aplica controles de proteção em múltiplas camadas e entrega dashboards de forma controlada por perfil e permissões.

No nível técnico, a solução combina:
- autenticação com validação de credenciais no banco;
- controle de sessão com expiração e atualização de atividade;
- proteção de rotas sensíveis;
- middleware de segurança para headers, CSRF e validações de origem;
- rotinas de manutenção para sessão/log e higiene de arquivos.

## Arquitetura e Fluxo

### 1) Inicialização da aplicação
O ponto de montagem principal está em `app/__init__.py`:
- cria a instância Flask;
- aplica `ProxyFix`;
- carrega configurações centralizadas via `app/config/config.py`;
- inicializa CORS, compressão, rate limit (`flask-limiter`), CSRF e sessão server-side (`flask-session`);
- importa os módulos de rota (`auth`, `dashboard`, `admin`, `security`);
- faz pré-carga de dashboards e inicialização dos componentes de segurança.

Resultado: a aplicação sobe com middleware de segurança ativo antes do primeiro tráfego de negócio.

### 2) Fluxo de autenticação e sessão
A autenticação está em `app/routes/auth.py`:
- recebe CPF/senha via POST;
- sanitiza e valida formato do identificador;
- aplica limitação de tentativas de login por IP/usuário;
- valida senha com `verify_password` (`app/utils/password_utils.py`);
- em sucesso, limpa sessão anterior e grava contexto seguro (`autenticado`, `cpf`, `login_time`, `last_activity`, `server_id`);
- em falha, registra tentativa e retorna erro controlado.

O logout limpa estado de sessão e invalida cookie de sessão no cliente.

### 3) Fluxo de autorização e entrega de dashboards
As regras de acesso de dashboards estão em `app/routes/dashboard.py` e `app/models/dashboard.py`:
- rota `/dashboard` valida autenticação e consistência da sessão;
- carrega permissões do usuário no PostgreSQL;
- cruza permissões com catálogo ativo em memória;
- renderiza apenas os dashboards permitidos;
- bloqueia acesso com código inválido via validação de entrada (`validate_input`) e valida CPF de sessão antes de liberar conteúdo.

Entradas principais: formulário de login e parâmetros de rota/API.  
Saídas principais: páginas HTML renderizadas e respostas JSON para endpoints de suporte.

### 4) Camada transversal de segurança
A camada `app/routes/security.py` executa verificações globais:
- `before_request`: nonce CSP por requisição, validação de origem/referer para métodos mutáveis, inspeção de headers suspeitos e limites de payload;
- `after_request`: remoção de headers de fingerprint e inclusão de headers de proteção (`CSP`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control`);
- validação CSRF para métodos que alteram estado;
- endpoints de integridade para verificar hashes de artefatos críticos no frontend.

Essa camada reduz superfície de ataque para XSS, clickjacking, CSRF, replay e manipulação de assets.

### 5) Rotinas operacionais e governança técnica
Scripts em `scripts/` suportam manutenção contínua:
- `cleanup_sessions.py`: remove sessões expiradas e gera estatísticas;
- `maintenance_cleanup.py`: limpeza de cache Python, temporários, compressão de logs e análise de arquivos estáticos;
- `setup_session_cleanup.sh`: configura tarefas recorrentes de limpeza por cron.

Esses scripts desacoplam tarefas operacionais do runtime web e melhoram estabilidade ao longo do tempo.

## Tecnologias Utilizadas
- **Python 3**: lógica de negócio, segurança e automação operacional.
- **Flask**: framework web para rotas, sessão e renderização de templates.
- **Flask-Session**: sessão server-side em filesystem.
- **Flask-WTF / CSRFProtect**: proteção CSRF.
- **Flask-Limiter**: limitação de taxa por endpoint e por IP.
- **Flask-Compress**: compressão de respostas HTTP.
- **Flask-CORS**: política de CORS controlada por configuração.
- **psycopg2 + PostgreSQL**: acesso a dados de usuários, permissões e catálogos de dashboard.
- **Gunicorn**: servidor WSGI para execução da aplicação.
- **JavaScript (assets estáticos)**: validações client-side e suporte à proteção de integridade.

## Observações de Portfólio
Este repositório foi sanitizado para publicação pública:
- nomes organizacionais padronizados para **OXEN**;
- parâmetros sensíveis externalizados em variáveis de ambiente (`.env.example`);
- fingerprints de ambiente local removidos de artefatos de baseline.
