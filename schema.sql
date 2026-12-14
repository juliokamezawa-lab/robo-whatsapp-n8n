-- Tabelas usadas pelos fluxos (PostgreSQL).
-- Reconstruído a partir das consultas de gera_fluxos.py; confira os tipos antes de usar em produção.
-- A tabela de memória do agente (n8n_chat_kf) é criada automaticamente pelo nó "Postgres Chat Memory" do n8n.

CREATE TABLE IF NOT EXISTS atendentes (
  chat_id   bigint PRIMARY KEY,           -- chat do vendedor no Telegram
  nome      text,
  usuario   text,
  ativo     boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS conversas (
  jid            text PRIMARY KEY,        -- número do cliente no formato do WhatsApp
  nome           text,
  estado         text NOT NULL DEFAULT 'bot',   -- bot | humano | encerrado
  qualificado    boolean NOT NULL DEFAULT false,
  resumo         text,
  ultimo_autor   text,                    -- cliente | bot | vendedor | followup
  ultimo_em      timestamptz,
  fu_base        timestamptz,
  fu_etapa       int NOT NULL DEFAULT 0,  -- 0..4 (1, 7, 15 e 30 dias)
  fu_proximo     timestamptz,
  lock_ate       timestamptz,             -- trava para não responder duas vezes ao mesmo cliente
  notificado_em  timestamptz,
  atualizado     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS msgs (
  id          text PRIMARY KEY,           -- id da mensagem no WhatsApp (evita duplicata)
  jid         text NOT NULL,
  de          text NOT NULL,              -- cliente | bot | vendedor | followup
  texto       text,
  respondida  boolean NOT NULL DEFAULT false,
  criado      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS msgs_jid_criado ON msgs (jid, criado);
CREATE INDEX IF NOT EXISTS conversas_fu ON conversas (fu_proximo) WHERE fu_proximo IS NOT NULL;
