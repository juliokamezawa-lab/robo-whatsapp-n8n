# Gera os 3 fluxos do robô de atendimento da KF Place para importar no n8n.
# Saída (pasta saida/): kf_cadastro.json, kf_whatsapp.json, kf_followup.json
# Configuração por variável de ambiente (ver .env.example):
#   PROMPT_ARQUIVO  arquivo com o prompt-base do agente (padrão: prompt_exemplo.txt)
#   EVO_URL         URL interna da Evolution API (padrão: http://evolution:8080)
#   EVO_INSTANCIA   nome da instância do WhatsApp na Evolution API (padrão: minha-loja)
#   WEBHOOK_PATH    caminho do webhook de entrada (use um valor aleatório)
import json, os, uuid
D = os.path.dirname(os.path.abspath(__file__))
PROMPT = open(os.environ.get("PROMPT_ARQUIVO") or os.path.join(D, "prompt_exemplo.txt"), encoding="utf-8").read()
EVO_URL = os.environ.get("EVO_URL", "http://evolution:8080").rstrip("/")
EVO_INSTANCIA = os.environ.get("EVO_INSTANCIA", "minha-loja")
SAIDA = os.path.join(D, "saida")
# Caminho do webhook que a Evolution API chama. Use um valor aleatório e longo: quem souber o caminho consegue enviar eventos falsos.
WEBHOOK_PATH = os.environ.get("WEBHOOK_PATH", "troque-por-um-caminho-aleatorio")
PROMPT += """

## 9. Regras do canal (WhatsApp da KF Place)
- FATOS FIXOS (nunca contradiga): os modelos mais avançados à venda hoje (dez/2026) são o iPhone 18 Pro Max (topo de linha tradicional) e o iPhone Duo (dobrável). O iPhone 17 Pro Max é da geração anterior. Antes de afirmar qualquer especificação, confira na base de produtos acima; se não estiver lá, diga que o vendedor confirma.
- ESPELHO: responda no tamanho e no tom do cliente. Pergunta curta = resposta curta (1 ou 2 frases). Só explique em detalhe se ele pedir ou escrever bastante. Uma pergunta sua por mensagem.
- Você só responde quem escreveu primeiro. Nunca mande várias mensagens seguidas: uma resposta por vez, curta (até 4 linhas), estilo WhatsApp.
- Se o cliente mandar áudio, foto ou figurinha e não houver texto, peça com gentileza para ele escrever a dúvida, ou transfira se parecer pedido de compra.
- QUALIFICAÇÃO: o cliente está qualificado quando você souber pelo menos: o produto/modelo de interesse e para quando ele quer comprar (ou o orçamento). Ao qualificar e o cliente mostrar intenção real de compra, use [FECHAMENTO] (com o resumo) para chamar o vendedor.
- O resumo depois do marcador deve ter: nome (se disse), produto/modelo, armazenamento/cor, condição (novo/seminovo), forma de pagamento pretendida, prazo de compra e qualquer dúvida em aberto.
"""

def N(name, typ, ver, pos, params, **kw):
    d = {"parameters": params, "id": str(uuid.uuid4()), "name": name, "type": typ, "typeVersion": ver, "position": pos}
    d.update(kw); return d
PG = {"postgres": {"id": "", "name": "Postgres account"}}
EVO = {"httpHeaderAuth": {"id": "", "name": "Header Auth account"}}
TG = {"telegramApi": {"id": "", "name": "Telegram account"}}
GEM = {"googlePalmApi": {"id": "", "name": "Google Gemini(PaLM) Api account"}}
def sql(name, pos, q, rep=None, always=False):
    p = {"operation": "executeQuery", "query": q, "options": {}}
    if rep: p["options"]["queryReplacement"] = rep
    return N(name, "n8n-nodes-base.postgres", 2.5, pos, p, credentials=PG, **({"alwaysOutputData": True} if always else {}))
def iff(name, pos, expr):
    return N(name, "n8n-nodes-base.if", 2.2, pos, {"conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
        "conditions": [{"id": "c1", "leftValue": expr, "rightValue": "", "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
        "combinator": "and"}, "options": {}})
def wait(name, pos, s):
    return N(name, "n8n-nodes-base.wait", 1.1, pos, {"amount": s, "unit": "seconds"}, webhookId=str(uuid.uuid4()))
def code(name, pos, js):
    return N(name, "n8n-nodes-base.code", 2, pos, {"jsCode": js})
def tg_send(name, pos, text):
    text = text.replace(chr(10), chr(92) + "n")   # nunca quebra de linha real dentro da expressão
    return N(name, "n8n-nodes-base.telegram", 1.2, pos, {"chatId": "={{ $json.chat_id }}", "text": text, "additionalFields": {"appendAttribution": False, "parse_mode": "HTML"}}, credentials=TG)
def evo_send(name, pos, num_expr, txt_expr):
    return N(name, "n8n-nodes-base.httpRequest", 4.2, pos, {"method": "POST", "url": f"{EVO_URL}/message/sendText/{EVO_INSTANCIA}",
        "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth", "sendBody": True, "specifyBody": "json",
        "jsonBody": "={{ JSON.stringify({ number: " + num_expr + ", text: " + txt_expr + ", delay: 1200 }) }}", "options": {"timeout": 30000}},
        credentials=EVO, retryOnFail=True, maxTries=2, waitBetweenTries=3000)
def C(*pairs):
    con = {}
    for a, b, *rest in pairs:
        out = rest[0] if rest else 0
        typ = rest[1] if len(rest) > 1 else "main"
        con.setdefault(a, {}).setdefault(typ, [])
        while len(con[a][typ]) <= out: con[a][typ].append([])
        con[a][typ][out].append({"node": b, "type": typ, "index": 0})
    return con
def wf(name, nodes, con):
    return {"name": name, "nodes": nodes, "connections": con, "settings": {"executionOrder": "v1", "timezone": "America/Sao_Paulo", "saveDataSuccessExecution": "all"}}

# ---------- 1) cadastro dos atendentes (/start no bot do Telegram) ----------
cad = wf("KF - Cadastro atendentes (Telegram)", [
    N("Mensagem no bot", "n8n-nodes-base.telegramTrigger", 1.2, [0, 300], {"updates": ["message"], "additionalFields": {}}, credentials=TG, webhookId=str(uuid.uuid4())),
    iff("É /start ou /sair?", [220, 300], "={{ /^\\/(start|sair)/.test($json.message.text || '') }}"),
    sql("Salvar atendente", [440, 300],
        "INSERT INTO atendentes(chat_id,nome,usuario,ativo) VALUES ($1,$2,$3,$4) ON CONFLICT (chat_id) DO UPDATE SET nome=EXCLUDED.nome, usuario=EXCLUDED.usuario, ativo=EXCLUDED.ativo RETURNING chat_id, ativo",
        "={{ [ $json.message.chat.id, [$json.message.from.first_name, $json.message.from.last_name].filter(Boolean).join(' '), $json.message.from.username || '', !/^\\/sair/.test($json.message.text) ] }}"),
    tg_send("Confirmar", [660, 300], "={{ $json.ativo ? '✅ Cadastrado! Você vai receber aqui os avisos de clientes da KF Place que precisam de um vendedor. Para parar, mande /sair.' : '🔕 Você não vai mais receber avisos. Para voltar, mande /start.' }}"),
], C(("Mensagem no bot", "É /start ou /sair?"), ("É /start ou /sair?", "Salvar atendente"), ("Salvar atendente", "Confirmar")))

# ---------- 2) entrada do WhatsApp ----------
NORMAL = r"""const b = $json.body || $json;
const d = Array.isArray(b.data) ? b.data[0] : b.data;
if (!d || !d.key) return [];
const ev = String(b.event || '').toLowerCase().replace('_', '.');
if (ev && ev !== 'messages.upsert') return [];
const jid = d.key.remoteJid || '';
if (!jid.endsWith('@s.whatsapp.net')) return [];          // ignora grupos, status e canais
const BLOQ = [];   // números automáticos a ignorar (só dígitos, com DDI), ex.: remetentes de códigos de confirmação
if (BLOQ.includes(jid.split('@')[0])) return [];
const TESTE = [];   // MODO TESTE: números (só dígitos, com 55) que o robô atende. Vazio = atende todo mundo.
if (TESTE.length && !TESTE.includes(jid.split('@')[0])) return [];
const m = d.message || {};
let texto = m.conversation || (m.extendedTextMessage && m.extendedTextMessage.text) || (m.imageMessage && m.imageMessage.caption) || (m.videoMessage && m.videoMessage.caption) || '';
if (!texto) {
  const tipo = Object.keys(m).find(k => k.endsWith('Message')) || 'mensagem';
  if (/protocol|reaction|senderKeyDistribution/.test(tipo)) return [];   // apagou/reagiu: ignora
  texto = '[o cliente enviou ' + ({audioMessage:'um áudio', imageMessage:'uma foto', stickerMessage:'uma figurinha', videoMessage:'um vídeo', documentMessage:'um documento', locationMessage:'uma localização', contactMessage:'um contato'}[tipo] || 'uma mídia') + ' sem texto]';
}
if (!d.key.fromMe && /(c[óo]digo|code).{0,40}(confirma|verifica|seguran|login|acesso)|(confirma|verifica).{0,40}(c[óo]digo|code)/i.test(texto) && /[0-9]{4,8}/.test(texto)) return [];   // OTP automático
return [{ json: { id: d.key.id, jid, fromMe: !!d.key.fromMe, nome: d.pushName || '', texto: texto.slice(0, 4000) } }];"""
SEPARA = r"""const out = String($json.output || '').trim();
const m = out.match(/\[(FECHAMENTO|TRANSFERIR_HUMANO_PRIORIDADE|TRANSFERIR_HUMANO)\]([\s\S]*)$/);
let marcador = null, resumo = '', texto = out;
if (m) { marcador = m[1]; resumo = m[2].trim().slice(0, 800); texto = out.slice(0, m.index).trim(); }
texto = texto.replace(/\[(FECHAMENTO|TRANSFERIR_HUMANO_PRIORIDADE|TRANSFERIR_HUMANO)\]/g, '').trim();
if (!texto) texto = 'Vou chamar um dos nossos vendedores para continuar com você, só um instante 😊';
const e = $('Juntar mensagens').item.json;
return [{ json: { jid: e.jid, ate: e.ate, output: texto, marcador, resumo, cliente: e.texto } }];"""
AVISO = ("={{ ($('Separar marcador').item.json.marcador === 'TRANSFERIR_HUMANO_PRIORIDADE' ? '🚨 PRIORIDADE\\n' : '') + "
         "'🔔 <b>Cliente esperando um vendedor</b>\\n' + "
         "'📱 ' + $('Separar marcador').item.json.jid.split('@')[0] + ' – ' + ($('Normalizar').item.json.nome || 'sem nome') + '\\n' + "
         "'📝 ' + ($('Separar marcador').item.json.resumo || $('Separar marcador').item.json.marcador) + '\\n' + "
         "'💬 Última mensagem: ' + $('Separar marcador').item.json.cliente.slice(-300) + '\\n' + "
         "'👉 https://wa.me/' + $('Separar marcador').item.json.jid.split('@')[0] }}")
AVISO_FU = ("={{ ($('Registrar msg do cliente').item.json.autor_antes === 'followup' ? '🔔 <b>Cliente respondeu ao follow-up</b>' : '💬 <b>Nova mensagem – cliente aguardando vendedor</b>') + '\\n' + "
            "'📱 ' + $('Normalizar').item.json.jid.split('@')[0] + ' – ' + ($('Normalizar').item.json.nome || 'sem nome') + '\\n' + "
            "'💬 ' + $('Normalizar').item.json.texto.slice(0, 300) + '\\n' + "
            "'👉 https://wa.me/' + $('Normalizar').item.json.jid.split('@')[0] }}")
AVISO_NOVO = ("={{ '📥 <b>Novo cliente no WhatsApp</b> (o robô está atendendo)\n' + "
              "'📱 ' + $('Normalizar').item.json.jid.split('@')[0] + ' – ' + ($('Normalizar').item.json.nome || 'sem nome') + '\n' + "
              "'💬 ' + $('Normalizar').item.json.texto.slice(0, 300) + '\n' + "
              "'👉 https://wa.me/' + $('Normalizar').item.json.jid.split('@')[0] }}")
wa_nodes = [
    N("Evolution (webhook)", "n8n-nodes-base.webhook", 2, [0, 400], {"httpMethod": "POST", "path": WEBHOOK_PATH, "responseMode": "onReceived", "options": {}}, webhookId=str(uuid.uuid4())),
    code("Normalizar", [200, 400], NORMAL),
    iff("Enviada pelo nosso número?", [400, 400], "={{ $json.fromMe }}"),
    wait("Esperar 6 s (eco do robô)", [600, 200], 6),
    sql("Registrar msg do vendedor", [800, 200],
        "WITH ins AS (INSERT INTO msgs(id,jid,de,texto) VALUES ($1,$2,'vendedor',$3) ON CONFLICT (id) DO NOTHING RETURNING jid) "
        "INSERT INTO conversas(jid,estado,ultimo_autor,ultimo_em,fu_base,fu_etapa,fu_proximo) SELECT jid,'humano','vendedor',now(),now(),0,now()+interval '1 day' FROM ins "
        "ON CONFLICT (jid) DO UPDATE SET estado='humano', ultimo_autor='vendedor', ultimo_em=now(), fu_base=now(), fu_etapa=0, fu_proximo=now()+interval '1 day', atualizado=now() RETURNING jid",
        "={{ [ $('Normalizar').item.json.id, $('Normalizar').item.json.jid, $('Normalizar').item.json.texto ] }}"),
    sql("Registrar msg do cliente", [600, 500],
        "WITH ins AS (INSERT INTO msgs(id,jid,de,texto) VALUES ($1,$2,'cliente',$3) ON CONFLICT (id) DO NOTHING RETURNING jid), "
        "old AS (SELECT estado, ultimo_autor FROM conversas WHERE jid=$2), "
        "up AS (INSERT INTO conversas(jid,nome,ultimo_autor,ultimo_em) SELECT jid,$4,'cliente',now() FROM ins "
        "ON CONFLICT (jid) DO UPDATE SET nome=COALESCE(NULLIF(EXCLUDED.nome,''),conversas.nome), ultimo_autor='cliente', ultimo_em=now(), fu_proximo=NULL, fu_etapa=0, "
        "estado=CASE WHEN conversas.estado='encerrado' THEN 'bot' ELSE conversas.estado END, atualizado=now() RETURNING estado, qualificado) "
        "SELECT up.estado, up.qualificado, COALESCE((SELECT ultimo_autor FROM old),'') AS autor_antes, NOT EXISTS (SELECT 1 FROM old) AS nova FROM up",
        "={{ [ $json.id, $json.jid, $json.texto, $json.nome ] }}"),
    iff("Está com humano?", [800, 500], "={{ $json.estado === 'humano' }}"),
    sql("Pode avisar? (3 min)", [1000, 380], "UPDATE conversas SET notificado_em=now() WHERE jid=$1 AND (notificado_em IS NULL OR notificado_em < now()-interval '3 minutes') RETURNING jid", "={{ [ $('Normalizar').item.json.jid ] }}"),
    iff("Cliente novo?", [1000, 760], "={{ $('Registrar msg do cliente').item.json.nova === true }}"),
    sql("Atendentes (novo)", [1200, 760], "SELECT chat_id FROM atendentes WHERE ativo"),
    tg_send("Avisar: cliente novo", [1400, 760], AVISO_NOVO),
    sql("Atendentes (follow-up)", [1200, 380], "SELECT chat_id FROM atendentes WHERE ativo"),
    tg_send("Avisar: respondeu follow-up", [1400, 380], AVISO_FU),
    wait("Esperar 12 s (juntar rajada)", [1000, 600], 12),
    sql("Juntar mensagens", [1200, 600],
        "WITH ult AS (SELECT id FROM msgs WHERE jid=$1 AND de='cliente' ORDER BY criado DESC LIMIT 1), "
        "l AS (UPDATE conversas SET lock_ate=now()+interval '3 minutes' WHERE jid=$1 AND estado='bot' AND (lock_ate IS NULL OR lock_ate<now()) AND $2=(SELECT id FROM ult) RETURNING jid), "
        "p AS (SELECT string_agg(texto, E'\\n' ORDER BY criado) AS texto, max(criado) AS ate FROM msgs WHERE jid=$1 AND de='cliente' AND NOT respondida) "
        "SELECT $1 AS jid, p.texto, p.ate, (SELECT count(*) FROM l)::int AS pegou, ($2=(SELECT id FROM ult)) AS ultima FROM p",
        "={{ [ $('Normalizar').item.json.jid, $('Normalizar').item.json.id ] }}"),
    iff("Pegou a vez?", [1300, 600], "={{ $json.pegou > 0 && !!$json.texto }}"),
    iff("Outro está respondendo?", [1300, 760], "={{ $json.ultima === true && !!$json.texto }}"),
    wait("Esperar 15 s e tentar de novo", [1100, 860], 15),
    N("Agente KF Place", "@n8n/n8n-nodes-langchain.agent", 2.2, [1520, 600], {"promptType": "define", "text": "={{ (() => { const n = $json.texto.split(' ').filter(Boolean).length; return $json.texto + String.fromCharCode(10,10) + '[instrução interna, não mostre ao cliente: nome no WhatsApp: ' + ($('Normalizar').item.json.nome || 'não informado') + '. O cliente escreveu ' + n + ' palavras. Espelhe o jeito dele: responda com no máximo ' + Math.min(90, Math.max(18, n * 3)) + ' palavras, no mesmo tom (curto e direto se ele foi curto; mais detalhado só se ele escreveu bastante). Nada de listas longas.]'; })() }}", "options": {"systemMessage": PROMPT}}, onError="continueErrorOutput"),
    N("Gemini", "@n8n/n8n-nodes-langchain.lmChatGoogleGemini", 1, [1440, 820], {"modelName": "models/gemini-3.5-flash-lite", "options": {"temperature": 0.2}}, credentials=GEM),
    N("Memória (Postgres)", "@n8n/n8n-nodes-langchain.memoryPostgresChat", 1.3, [1600, 820], {"sessionIdType": "customKey", "sessionKey": "={{ $('Juntar mensagens').item.json.jid }}", "tableName": "n8n_chat_kf", "contextWindowLength": 20}, credentials=PG),
    code("Separar marcador", [1800, 600], SEPARA),
    evo_send("Responder no WhatsApp", [2000, 600], "$json.jid.split('@')[0]", "$json.output"),
    sql("Registrar resposta", [2200, 600],
        "WITH a AS (INSERT INTO msgs(id,jid,de,texto) VALUES (COALESCE(NULLIF($1,''), 'bot-'||gen_random_uuid()),$2,'bot',$3) ON CONFLICT (id) DO NOTHING), "
        "b AS (UPDATE msgs SET respondida=true WHERE jid=$2 AND de='cliente' AND criado <= $4::timestamptz) "
        "UPDATE conversas SET ultimo_autor='bot', ultimo_em=now(), lock_ate=NULL, fu_base=now(), fu_etapa=0, "
        "fu_proximo=CASE WHEN $5='' THEN now()+interval '1 day' ELSE NULL END, "
        "estado=CASE WHEN $5='' THEN estado ELSE 'humano' END, qualificado = qualificado OR $5<>'', "
        "resumo=COALESCE(NULLIF($6,''),resumo), atualizado=now() WHERE jid=$2 RETURNING jid",
        "={{ [ $json.key ? $json.key.id : '', $('Separar marcador').item.json.jid, $('Separar marcador').item.json.output, $('Separar marcador').item.json.ate, $('Separar marcador').item.json.marcador || '', $('Separar marcador').item.json.resumo ] }}"),
    iff("Precisa de humano?", [2400, 600], "={{ !!$('Separar marcador').item.json.marcador }}"),
    sql("Atendentes", [2600, 520], "SELECT chat_id FROM atendentes WHERE ativo"),
    tg_send("Avisar atendentes", [2800, 520], AVISO),
    sql("Destravar (erro da IA)", [1800, 820], "UPDATE conversas SET lock_ate=NULL WHERE jid=$1", "={{ [ $('Juntar mensagens').item.json.jid ] }}"),
]
wa_con = C(("Evolution (webhook)", "Normalizar"), ("Normalizar", "Enviada pelo nosso número?"),
           ("Enviada pelo nosso número?", "Esperar 6 s (eco do robô)", 0), ("Enviada pelo nosso número?", "Registrar msg do cliente", 1),
           ("Esperar 6 s (eco do robô)", "Registrar msg do vendedor"),
           ("Registrar msg do cliente", "Está com humano?"),
           ("Está com humano?", "Pode avisar? (3 min)", 0), ("Está com humano?", "Esperar 12 s (juntar rajada)", 1), ("Está com humano?", "Cliente novo?", 1),
           ("Cliente novo?", "Atendentes (novo)", 0), ("Atendentes (novo)", "Avisar: cliente novo"),
           ("Pode avisar? (3 min)", "Atendentes (follow-up)"), ("Atendentes (follow-up)", "Avisar: respondeu follow-up"),
           ("Esperar 12 s (juntar rajada)", "Juntar mensagens"), ("Juntar mensagens", "Pegou a vez?"), ("Pegou a vez?", "Agente KF Place", 0), ("Pegou a vez?", "Outro está respondendo?", 1),
           ("Outro está respondendo?", "Esperar 15 s e tentar de novo", 0), ("Esperar 15 s e tentar de novo", "Juntar mensagens"),
           ("Agente KF Place", "Separar marcador", 0), ("Agente KF Place", "Destravar (erro da IA)", 1),
           ("Gemini", "Agente KF Place", 0, "ai_languageModel"), ("Memória (Postgres)", "Agente KF Place", 0, "ai_memory"),
           ("Separar marcador", "Responder no WhatsApp"), ("Responder no WhatsApp", "Registrar resposta"),
           ("Registrar resposta", "Precisa de humano?"), ("Precisa de humano?", "Atendentes", 0), ("Atendentes", "Avisar atendentes"))
wa = wf("KF - WhatsApp (robô de atendimento)", wa_nodes, wa_con)

# ---------- 3) follow-up 1, 7, 15 e 30 dias ----------
FU_PROMPT = ("=Você escreve UMA mensagem curta de follow-up no WhatsApp para um cliente da KF Place (loja de produtos Apple). "
             "Português do Brasil, tom humano e gentil, até 3 linhas, no máximo 1 emoji, sem pressão, sem inventar promoção, estoque, prazo ou preço. "
             "Termine com uma pergunta simples que convide a responder. Não se apresente de novo como robô; assine como 'Equipe KF Place'.\n"
             "Nome do cliente: {{ $json.nome || 'não informado' }}\n"
             "Resumo do que ele queria: {{ $json.resumo || 'ainda estava tirando dúvidas' }}\n"
             "Já falou com vendedor humano: {{ $json.estado === 'humano' ? 'sim' : 'não' }}\n"
             "Este é o follow-up número {{ $json.fu_etapa }} de 4 ({{ ['','1 dia','7 dias','15 dias','30 dias'][$json.fu_etapa] }} sem resposta). "
             "{{ $json.fu_etapa === 4 ? 'É o último: diga que fica à disposição quando ele precisar.' : '' }}\n"
             "Responda só com o texto da mensagem.")
fu = wf("KF - Follow-up (1, 7, 15 e 30 dias)", [
    N("A cada 15 min", "n8n-nodes-base.scheduleTrigger", 1.2, [0, 300], {"rule": {"interval": [{"field": "minutes", "minutesInterval": 15}]}}),
    sql("Pegar follow-ups vencidos", [220, 300],
        "WITH h AS (SELECT (now() AT TIME ZONE 'America/Sao_Paulo') AS t) "
        "UPDATE conversas c SET fu_etapa=c.fu_etapa+1, lock_ate=now()+interval '10 minutes', "
        "fu_proximo=CASE c.fu_etapa+1 WHEN 1 THEN c.fu_base+interval '7 days' WHEN 2 THEN c.fu_base+interval '15 days' WHEN 3 THEN c.fu_base+interval '30 days' ELSE NULL END "
        "FROM h WHERE c.jid IN (SELECT jid FROM conversas WHERE fu_proximo<=now() AND fu_etapa<4 AND estado<>'encerrado' AND ultimo_autor IN ('bot','vendedor','followup') "
        "AND (lock_ate IS NULL OR lock_ate<now()) ORDER BY fu_proximo LIMIT 10 FOR UPDATE SKIP LOCKED) "
        "AND extract(hour FROM h.t) BETWEEN 9 AND 19 AND extract(dow FROM h.t) BETWEEN 1 AND 6 "
        "RETURNING c.jid, c.nome, c.estado, c.qualificado, c.resumo, c.fu_etapa"),
    iff("Tem follow-up?", [330, 300], "={{ !!$json.jid }}"),
    N("Escrever follow-up", "@n8n/n8n-nodes-langchain.chainLlm", 1.5, [440, 300], {"promptType": "define", "text": FU_PROMPT}),
    N("Gemini", "@n8n/n8n-nodes-langchain.lmChatGoogleGemini", 1, [440, 520], {"modelName": "models/gemini-3.5-flash-lite", "options": {"temperature": 0.6}}, credentials=GEM),
    evo_send("Enviar follow-up", [660, 300], "$('Pegar follow-ups vencidos').all()[$itemIndex].json.jid.split('@')[0]", "String($json.text || '').trim()"),
    sql("Registrar follow-up", [880, 300],
        "WITH a AS (INSERT INTO msgs(id,jid,de,texto) VALUES (COALESCE(NULLIF($1,''), 'fu-'||gen_random_uuid()),$2,'followup',$3) ON CONFLICT (id) DO NOTHING) "
        "UPDATE conversas SET ultimo_autor='followup', ultimo_em=now(), lock_ate=NULL, estado=CASE WHEN fu_etapa>=4 THEN 'encerrado' ELSE estado END, atualizado=now() WHERE jid=$2 RETURNING jid",
        "={{ [ $json.key ? $json.key.id : '', $('Pegar follow-ups vencidos').all()[$itemIndex].json.jid, $('Escrever follow-up').all()[$itemIndex].json.text ] }}"),
], C(("A cada 15 min", "Pegar follow-ups vencidos"), ("Pegar follow-ups vencidos", "Tem follow-up?"), ("Tem follow-up?", "Escrever follow-up", 0),
     ("Gemini", "Escrever follow-up", 0, "ai_languageModel"), ("Escrever follow-up", "Enviar follow-up"), ("Enviar follow-up", "Registrar follow-up")))

os.makedirs(SAIDA, exist_ok=True)
for nome, w in (("kf_cadastro.json", cad), ("kf_whatsapp.json", wa), ("kf_followup.json", fu)):
    json.dump(w, open(os.path.join(SAIDA, nome), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(nome, len(w["nodes"]), "nós")
