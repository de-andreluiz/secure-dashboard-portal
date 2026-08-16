-- Schema PostgreSQL para o Secure Dashboard Portal (OXEN)
-- Migrado de SQL Server. Identificadores em snake_case minúsculo (convenção nativa do Postgres).
-- Aplique manualmente no banco "HubInformações" já existente, por exemplo:
--   docker exec -i postgres_hubinformacoes psql -U hubadmin -d "HubInformações" -f - < db/init.sql
--
-- As tabelas ficam num schema próprio (secure_dashboard_portal), isolado do
-- schema "public" usado por outros projetos que compartilham este banco.

CREATE SCHEMA IF NOT EXISTS secure_dashboard_portal;
SET search_path TO secure_dashboard_portal;

CREATE TABLE IF NOT EXISTS users_dashboard (
    usuario                 VARCHAR(11) PRIMARY KEY,      -- CPF (11 dígitos)
    senha                   TEXT NOT NULL,                 -- hash bcrypt (ou legado em texto puro até migração)
    ra_nome                 VARCHAR(150) NOT NULL
);

CREATE TABLE IF NOT EXISTS system_dashboards (
    codigo                  VARCHAR(50) PRIMARY KEY,
    nome                    VARCHAR(100) NOT NULL,
    url                     TEXT,
    ativo                   SMALLINT NOT NULL DEFAULT 1,
    data_criacao            TIMESTAMP NOT NULL DEFAULT NOW(),
    ultima_atualizacao      TIMESTAMP,
    usuario_atualizador     VARCHAR(11)
);

CREATE TABLE IF NOT EXISTS user_dashboard_access_manual (
    id                      SERIAL PRIMARY KEY,
    cpf                     VARCHAR(11) NOT NULL,
    codigo_dash             VARCHAR(50) NOT NULL REFERENCES system_dashboards(codigo) ON DELETE CASCADE,
    data_atribuicao         TIMESTAMP NOT NULL DEFAULT NOW(),
    usuario_atribuidor      VARCHAR(11),
    ativo                   SMALLINT NOT NULL DEFAULT 1,
    UNIQUE (cpf, codigo_dash)
);

CREATE TABLE IF NOT EXISTS user_admin (
    cpf                     VARCHAR(11) PRIMARY KEY REFERENCES users_dashboard(usuario) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS user_dashboard_access (
    id                      SERIAL PRIMARY KEY,
    cpf                     VARCHAR(11) NOT NULL,
    codigo_dash             VARCHAR(50) NOT NULL REFERENCES system_dashboards(codigo) ON DELETE CASCADE,
    UNIQUE (cpf, codigo_dash)
);

CREATE INDEX IF NOT EXISTS idx_user_dashboard_access_manual_cpf ON user_dashboard_access_manual (cpf);
CREATE INDEX IF NOT EXISTS idx_user_dashboard_access_cpf ON user_dashboard_access (cpf);

-- Dados de exemplo para rodar localmente (REMOVER/TROCAR antes de qualquer uso real)
-- usuário: 11144477735 / senha: admin123
-- (CPF repdígito como 00000000000/11111111111 é rejeitado de propósito por validate_cpf())
INSERT INTO users_dashboard (usuario, senha, ra_nome)
VALUES ('11144477735', '$2b$12$.zaN0tDq1KH/UTquW0Opxeidilt5y2BiSczJORFCGMQGFoJrFNZSe', 'Administrador Demo')
ON CONFLICT (usuario) DO NOTHING;

INSERT INTO user_admin (cpf) VALUES ('11144477735')
ON CONFLICT (cpf) DO NOTHING;

INSERT INTO system_dashboards (codigo, nome, url, ativo)
VALUES ('DEMO', 'Dashboard Demo', 'https://app.powerbi.com/view?r=exemplo', 1)
ON CONFLICT (codigo) DO NOTHING;

INSERT INTO user_dashboard_access_manual (cpf, codigo_dash, usuario_atribuidor)
VALUES ('11144477735', 'DEMO', '11144477735')
ON CONFLICT (cpf, codigo_dash) DO NOTHING;
