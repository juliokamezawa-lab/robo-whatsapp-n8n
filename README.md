# Robô de atendimento no WhatsApp com n8n (KF Place)

Gerador dos fluxos do n8n que desenvolvi para o atendimento da KF Place, loja de iPhones e produtos Apple. Um agente de IA responde quem escreve no WhatsApp, qualifica o cliente e chama um vendedor pelo Telegram na hora certa. Também faz o follow-up de quem parou de responder.

Em vez de montar os fluxos clicando na interface, escrevi um script Python que gera os JSON dos fluxos. Assim o fluxo fica versionado, revisável e fácil de recriar em outro servidor.

## O que os fluxos fazem

1. **Cadastro de atendentes (Telegram):** o vendedor manda `/start` para o bot e passa a receber os avisos; `/sair` desliga.
2. **Entrada do WhatsApp** (webhook da Evolution API):
   - ignora grupos, status e números automáticos; tem um "modo teste" que limita o robô a alguns números;
   - registra cada mensagem no Postgres (sem duplicar, pelo id da mensagem);
   - **junta rajadas:** espera alguns segundos e responde a várias mensagens seguidas de uma vez só;
   - **trava por conversa** (`lock_ate` + `FOR UPDATE SKIP LOCKED`) para duas execuções não responderem o mesmo cliente;
   - o agente (Gemini via nós LangChain do n8n, com memória no Postgres) responde; se escrever um marcador (`[FECHAMENTO]`, `[TRANSFERIR_HUMANO]`, `[TRANSFERIR_HUMANO_PRIORIDADE]`), a conversa passa para humano e os vendedores recebem um resumo no Telegram;
   - quando o vendedor responde pelo próprio WhatsApp, a conversa sai do robô sozinha.
3. **Follow-up:** a cada 15 min procura conversas paradas e manda mensagens escritas pela IA em 1, 7, 15 e 30 dias, só em horário comercial (seg. a sáb., 9h–19h).

## Stack

Python (gerador) · n8n · Evolution API (WhatsApp) · PostgreSQL · Telegram Bot API · Google Gemini

## Como usar

```bash
cp .env.example .env            # ajuste instância, URL e caminho do webhook
python gera_fluxos.py           # gera saida/kf_cadastro.json, kf_whatsapp.json, kf_followup.json
psql -f schema.sql              # cria as tabelas no Postgres
```

Depois, no n8n: importe os 3 JSON, crie as credenciais (Postgres, Telegram, Gemini e o header de autenticação da Evolution API) e ligue cada uma aos nós. **Nenhuma credencial fica nos arquivos gerados:** os ids vêm vazios de propósito.

O prompt da loja real não está no repositório. `prompt_exemplo.txt` é uma loja fictícia que mostra o formato, inclusive os marcadores que o fluxo entende.

## Decisões técnicas e o que aprendi

- **Fluxo como código:** gerar o JSON por script evitou erro de clique e deixou fácil mudar regra em um lugar só.
- **Concorrência no banco, não no n8n:** a trava e o `SKIP LOCKED` resolvem o caso de duas mensagens chegarem juntas.
- **Humano tem prioridade:** basta o vendedor responder para o robô parar naquela conversa.
- **Webhook:** use um caminho aleatório e longo (`WEBHOOK_PATH`) e proteja a entrada com autenticação ou restrição de rede antes de colocar no ar.
- `schema.sql` foi reconstruído a partir das consultas do gerador; confira os tipos antes de usar em produção.
