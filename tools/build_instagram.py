"""Gera os workflows do Instagram @julia_epietro (rodam no mesmo n8n do projeto Afiliados: https://n8n.grupodeachados.tech).
  n8n/40_ig_webhook.json    - recebe da Meta os comentários e DMs (GET = verificação, POST = eventos) e guarda em instagram.interacoes
  n8n/41_ig_responder.json  - a cada 2 min: Claude classifica e escreve a resposta; posta (modo automatico) ou manda rascunho no Telegram
  n8n/42_ig_metricas.json   - a cada 3 h: perfil, insights do dia, posts/reels e stories -> afiliados.painel_docs (painel do Victor)
  n8n/43_ig_links.json      - grupodeachados.tech/ig/...: conta visitas/cliques do site da bio e redireciona (grupo com vaga, TikTok, produto)
  n8n/44_ig_grupos.json     - a cada hora: foto dos membros dos grupos + aviso no Telegram quando faltar grupo com vaga

Uso: python -I tools/build_instagram.py   (não precisa de segredo nenhum; o token do Instagram fica só na credencial do n8n)
Importar (a partir do repo afiliados-whatsapp): python -I tools/n8n.py import ../instagram_julia_e_pietro/n8n/40_ig_webhook.json
Todo workflow tem o prefixo [Instagram] e usa o Supervisor (AFsupervisor0001) como Error workflow."""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PG = {"postgres": {"id": "VlIFi28fVFxTmr2y", "name": "Postgres account"}}
TG = {"telegramApi": {"id": "rJKgLkz4c5eEeTjR", "name": "Telegram account"}}
# Credencial existente no n8n: tipo Header Auth, header Authorization = "Bearer <token do usuário do sistema>"
IG = {"httpHeaderAuth": {"id": "noKzYHcNi0WOVfoA", "name": "Instagram Graph"}}
CHAT = "2143160410"
API = "https://graph.facebook.com/v27.0"
SITE = "https://grupodeachados.tech/juliaepietro"
SETTINGS = {"executionOrder": "v1", "errorWorkflow": "AFsupervisor0001", "timezone": "America/Sao_Paulo"}
# Comentários e DMs têm dados de pessoas: execuções bem-sucedidas não ficam salvas no n8n
PRIVADO = {**SETTINGS, "saveDataSuccessExecution": "none", "saveDataErrorExecution": "none", "saveManualExecutions": False}


def node(id, name, type, ver, pos, params, creds=None, **kw):
    n = {"parameters": params, "id": id, "name": name, "type": type, "typeVersion": ver, "position": pos}
    if creds: n["credentials"] = creds
    n.update(kw); return n

def conn(pairs):
    c = {}
    for a, b, *o in pairs:
        out = o[0] if o else 0
        c.setdefault(a, {"main": []})
        while len(c[a]["main"]) <= out: c[a]["main"].append([])
        c[a]["main"][out].append({"node": b, "type": "main", "index": 0})
    return c

def wf(id, name, nodes, pairs, settings=SETTINGS):
    return {"id": id, "name": name, "nodes": nodes, "connections": conn(pairs), "settings": settings, "active": False, "pinData": {}}

def pg(id, name, pos, sql, repl=None, **kw):
    return node(id, name, "n8n-nodes-base.postgres", 2.5, pos, {"operation": "executeQuery", "query": sql,
                "options": {"queryReplacement": repl} if repl else {}}, PG, **kw)

def code(id, name, pos, js, each=False, **kw):
    p = {"jsCode": js.strip()}
    if each: p["mode"] = "runOnceForEachItem"
    return node(id, name, "n8n-nodes-base.code", 2, pos, p, **kw)

def tg(id, name, pos, text, **kw):
    return node(id, name, "n8n-nodes-base.telegram", 1.2, pos, {"chatId": CHAT, "text": text, "additionalFields": {"appendAttribution": False}}, TG, **kw)

def ig_get(id, name, pos, url, **kw):
    """GET na API do Instagram. Erro não derruba o fluxo: a resposta (com .error) segue para o próximo nó tratar."""
    return node(id, name, "n8n-nodes-base.httpRequest", 4.2, pos, {"method": "GET", "url": url,
        "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
        "options": {"response": {"response": {"neverError": True}}, "timeout": 30000}}, IG, **kw)

def ig_post(id, name, pos, url, body, **kw):
    return node(id, name, "n8n-nodes-base.httpRequest", 4.2, pos, {"method": "POST", "url": url,
        "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
        "sendBody": True, "specifyBody": "json", "jsonBody": body,
        "options": {"response": {"response": {"neverError": True}}, "timeout": 30000}}, IG, **kw)

def ig_post_page(id, name, pos, url, body, **kw):
    """POST com token da Página recebido dinamicamente no nó anterior."""
    return node(id, name, "n8n-nodes-base.httpRequest", 4.2, pos, {"method": "POST", "url": url,
        "authentication": "none", "sendHeaders": True,
        "headerParameters": {"parameters": [{"name": "Authorization", "value": "={{ 'Bearer ' + $json.access_token }}"}]},
        "sendBody": True, "specifyBody": "json", "jsonBody": body,
        "options": {"response": {"response": {"neverError": True}}, "timeout": 30000}}, None, **kw)

def se(id, name, pos, left, op="true", right=None):
    """Nó IF simples. op: true | equals (string)."""
    if op == "true":
        cond = {"leftValue": left, "rightValue": True, "operator": {"type": "boolean", "operation": "true", "singleValue": True}}
    else:
        cond = {"leftValue": left, "rightValue": right, "operator": {"type": "string", "operation": "equals"}}
    return node(id, name, "n8n-nodes-base.if", 2.2, pos, {"conditions": {"options": {"caseSensitive": True, "typeValidation": "loose", "version": 2},
        "conditions": [cond], "combinator": "and"}, "options": {}})

def responder(id, name, pos, **opts):
    return node(id, name, "n8n-nodes-base.respondToWebhook", 1.1, pos, opts)


# =====================================================================================
# 40 Webhook da Meta (comentários e DMs)
# =====================================================================================
VERIFICAR_SQL = """select case when $1 <> '' and $1 = (select valor from afiliados.settings where chave = 'ig_verify_token')
  and $2 = 'subscribe' then $3 end as challenge;"""
EVENTOS_JS = r"""
// Formato da Meta: { object: 'instagram', entry: [ { id: <id da conta>, changes: [...], messaging: [...] } ] }
const b = $json.body || {};
const out = [];
for (const e of (b.entry || [])) {
  const conta = String(e.id || '');
  for (const ch of (e.changes || [])) {
    if (ch.field !== 'comments' && ch.field !== 'live_comments') continue;
    const v = ch.value || {};
    const autor = String(v.from?.id || '');
    if (!v.id || !autor || autor === conta) continue;            // ignora as próprias respostas da conta
    out.push({ json: { id: String(v.id), tipo: 'comentario', media_id: String(v.media?.id || ''), parent_id: String(v.parent_id || ''),
      autor_id: autor, autor_user: String(v.from?.username || ''), texto: String(v.text || '').slice(0, 2000) } });
  }
  for (const m of (e.messaging || [])) {
    const msg = m.message;
    if (!msg || msg.is_echo || msg.is_deleted || !msg.mid) continue;   // eco = mensagem enviada pela própria conta
    const autor = String(m.sender?.id || '');
    if (!autor || autor === conta) continue;
    let texto = String(msg.text || '');
    if (!texto && (msg.attachments || []).length) texto = '[anexo: ' + msg.attachments.map(a => a.type).join(', ') + ']';
    if (msg.reply_to?.story) texto = '[resposta a story] ' + texto;
    out.push({ json: { id: String(msg.mid), tipo: 'dm', media_id: '', parent_id: '', autor_id: autor, autor_user: '', texto: texto.slice(0, 2000) } });
  }
}
return out;
"""
GRAVAR_EVENTO_SQL = """insert into instagram.interacoes (id, tipo, media_id, parent_id, autor_id, autor_user, texto)
values ($1, $2, nullif($3,''), nullif($4,''), $5, nullif($6,''), $7) on conflict (id) do nothing;"""
w40 = wf("IGwebhookMeta001", "[Instagram] 40 Webhook da Meta (comentários e DMs)", [
    node("a0", "Verificação da Meta", "n8n-nodes-base.webhook", 2, [0, 0],
         {"httpMethod": "GET", "path": "instagram-meta", "responseMode": "responseNode", "options": {}}, webhookId="instagram-meta-get"),
    pg("a1", "Conferir token", [220, 0], VERIFICAR_SQL,
       "={{ [ $json.query['hub.verify_token'] || '', $json.query['hub.mode'] || '', $json.query['hub.challenge'] || '' ] }}"),
    se("a2", "Token certo?", [440, 0], "={{ !!$json.challenge }}"),
    responder("a3", "Devolver challenge", [660, -80], respondWith="text", responseBody="={{ $json.challenge }}", options={"responseCode": 200}),
    responder("a4", "Recusar", [660, 80], respondWith="text", responseBody="forbidden", options={"responseCode": 403}),
    node("b0", "Evento da Meta", "n8n-nodes-base.webhook", 2, [0, 300],
         {"httpMethod": "POST", "path": "instagram-meta", "responseMode": "onReceived", "options": {}}, webhookId="instagram-meta-post"),
    code("b1", "Separar comentários e DMs", [220, 300], EVENTOS_JS),
    pg("b2", "Guardar", [440, 300], GRAVAR_EVENTO_SQL,
       "={{ [ $json.id, $json.tipo, $json.media_id, $json.parent_id, $json.autor_id, $json.autor_user, $json.texto ] }}"),
], [("Verificação da Meta", "Conferir token"), ("Conferir token", "Token certo?"), ("Token certo?", "Devolver challenge", 0), ("Token certo?", "Recusar", 1),
    ("Evento da Meta", "Separar comentários e DMs"), ("Separar comentários e DMs", "Guardar")], PRIVADO)


# =====================================================================================
# 41 Responder comentários e DMs
# =====================================================================================
PEGAR_SQL = """with cfg as (select coalesce((select valor from afiliados.settings where chave = 'ig_respostas_modo'), 'rascunho') modo),
velhas as (update instagram.interacoes set status = 'ignorado', erro = 'DM fora da janela de 24 h da Meta'
  where tipo = 'dm' and status in ('novo', 'falhou') and recebido_em < now() - interval '23 hours' returning 1),
presas as (update instagram.interacoes set status = 'falhou', erro = 'ficou presa em processando'
  where status = 'processando' and recebido_em < now() - interval '30 minutes' returning 1),
fila as (select id from instagram.interacoes
  where (status = 'novo' or (status = 'falhou' and tentativas < 3)) and (select modo from cfg) <> 'desligado'
    and not (tipo = 'dm' and recebido_em < now() - interval '23 hours')
  order by recebido_em limit 8 for update skip locked)
update instagram.interacoes i set status = 'processando', tentativas = tentativas + 1
from fila where i.id = fila.id
returning i.id, i.tipo, i.media_id, i.parent_id, i.autor_id, i.autor_user, i.texto, (select modo from cfg) as modo,
  (select string_agg(c.nome, '; ' order by c.id) from afiliados.category_config c
     where c.id = any(string_to_array((select valor from afiliados.settings where chave = 'ig_categorias'), ','))
       and exists (select 1 from afiliados.groups g where g.categoria_id = c.id and g.estado = 'aberto' and g.invite_link is not null
         and g.membros < g.limite - coalesce((select valor::int from afiliados.settings where chave = 'ig_folga_grupo'), 20))) as categorias,
  (select valor from afiliados.settings where chave = 'ig_user_id') as ig_user_id,
  (select valor from afiliados.settings where chave = 'ig_page_id') as ig_page_id;"""

PERSONA = """Você responde comentários e mensagens diretas do Instagram @julia_epietro ("Julia & Pietro | Rotina e Achadinhos").
Perfil de entretenimento e achadinhos de um casal, Júlia e Pietro.
O perfil mostra rotina leve do casal, humor e achadinhos de lojas (TikTok Shop, Shopee, Mercado Livre, Amazon) e chama para os grupos de ofertas no WhatsApp.

Como escrever:
- Português do Brasil, coloquial, simpático, curto (comentário: até 20 palavras; DM: até 45 palavras). No máximo 1 emoji.
- Reaja ao que a pessoa disse de verdade. Nunca a mesma frase pronta para todo mundo.
- Escreva no plural ("a gente", "nós") como a dupla. Nunca use travessão (—).
- Pergunta sobre produto, preço, link ou "onde compra": responda útil e indique o link da bio ({site}), onde ficam os grupos de ofertas por categoria e o perfil do TikTok. Não invente preço, estoque, frete, desconto, prazo ou característica que não esteja no texto.
- Quer entrar no grupo de ofertas: indique o link da bio ({site}) e diga que lá dá para escolher a categoria. Categorias disponíveis agora: {categorias}.

Proibido:
- Inventar experiência com produto (que compraram, usaram, testaram ou que funcionou com vocês) que não esteja no texto do post.
- Se perguntarem se vocês são reais, se é IA ou quem responde as mensagens: não responda; escalar=true e categoria duvida_conta (o Victor responde pessoalmente).
- Prometer resultado de produto (saúde, emagrecimento, beleza garantida), inventar depoimento, avaliação ou número de vendas.
- Política, religião, futebol como lado, temas sensíveis. Não discutir com ninguém.
- Pedir dados pessoais, CPF, telefone, senha, pagamento. Fechar negócio, aceitar parceria ou combinar preço.

Classifique em UMA categoria: pergunta_produto, quer_grupo, elogio, conversa, duvida_conta, reclamacao, parceria, spam, ofensa, outro.
- spam e ofensa: responder=false.
- reclamacao (pedido com problema, produto que não chegou, cobrança), parceria/publi/proposta comercial, assunto sensível (saúde, menor de idade em risco, ameaça), ou qualquer coisa que você não tenha certeza: escalar=true e responder=false. Para parceria em DM, pode responder=true com "Obrigado pelo contato! Vamos ver com a equipe e já voltamos aqui." e escalar=true.
- Comentário que é só emoji ou marcação de amigo: resposta curtinha no mesmo clima.
- Cumprimento ("oi", "olá", "tudo bem?") ou papo simples, em DM ou comentário: categoria conversa, responder=true, escalar=false. Responda no mesmo clima, puxe assunto e, em DM, conte em poucas palavras que no link da bio ({site}) ficam os grupos de ofertas.

Responda SÓ com JSON válido: {"categoria":"...","responder":true,"resposta":"...","escalar":false,"motivo":"em 5 palavras"}"""

MONTAR_PEDIDO_JS = (r"""
const PERSONA = %s;
const i = $('Pegar fila').item.json;
const api = $json || {};
// Comentário: a API precisa confirmar que ele existe e é de um post nosso (protege contra evento falso no webhook)
let contexto = '', valido = true, motivo = '';
if (i.tipo === 'comentario') {
  if (api.error || !api.id) { valido = false; motivo = 'comentário não confirmado na API: ' + (api.error?.message || 'sem id'); }
  else contexto = 'Legenda do post: ' + String(api.media?.caption || '(sem legenda)').slice(0, 600) + '\nTipo do post: ' + (api.media?.media_product_type || '?');
}
const sistema = PERSONA.replaceAll('{site}', %s).replace('{site}', %s).replace('{categorias}', i.categorias || 'achadinhos gerais');
const usuario = (i.tipo === 'dm' ? 'MENSAGEM DIRETA (DM)' : 'COMENTÁRIO') + (i.parent_id ? ' (resposta a outro comentário)' : '') +
  (i.autor_user ? ' de @' + i.autor_user : '') + '\n' + contexto + '\nTexto: «' + String(i.texto || '') + '»';
return { json: { ...i, valido, motivo_invalido: motivo,
  corpo: { model: 'claude-sonnet-5-5', max_tokens: 400, system: sistema, messages: [{ role: 'user', content: usuario }] } } };
""" % (json.dumps(PERSONA, ensure_ascii=False), json.dumps(SITE), json.dumps(SITE)))

DECIDIR_JS = r"""
const i = $('Montar pedido').item.json;
const r = $json || {};
let d = null;
const txt = (r.content || []).map(c => c.text || '').join('');
const m = txt.match(/\{[\s\S]*\}/);
try { d = m ? JSON.parse(m[0]) : null; } catch (e) { d = null; }
if (!d) return { json: { id: i.id, tipo: i.tipo, autor_id: i.autor_id, acao: 'falhou', status: 'falhou', categoria: null, resposta: null,
  erro: 'Claude não devolveu JSON: ' + (r.error?.message || txt.slice(0, 200)) } };
let resposta = String(d.resposta || '').replace(/\s?—\s?/g, ', ').replace(/!{2,}/g, '!').trim().slice(0, i.tipo === 'dm' ? 900 : 300);
const categoria = String(d.categoria || 'outro');
let acao;
if (['spam', 'ofensa'].includes(categoria)) acao = 'ignorar';
else if (d.escalar && !(d.responder && resposta)) acao = 'humano';
else if (!d.responder || !resposta) acao = d.escalar ? 'humano' : 'ignorar';
else acao = i.modo === 'automatico' ? 'postar' : 'rascunho';
const status = { postar: 'respondido', rascunho: 'rascunho', ignorar: 'ignorado', humano: 'humano' }[acao];
return { json: { id: i.id, tipo: i.tipo, autor_id: i.autor_id, autor_user: i.autor_user, texto: i.texto, acao, status,
  escalar: !!d.escalar, categoria, resposta, motivo: String(d.motivo || ''), erro: acao === 'humano' ? ('motivo: ' + String(d.motivo || '?')).slice(0, 200) : null } };
"""

POSTAR_URL = "={{ $('Postar agora?').item.json.tipo === 'dm' ? '" + API + "/' + $('Pegar fila').item.json.ig_page_id + '/messages' : '" + API + "/' + $('Postar agora?').item.json.id + '/replies' }}"
POSTAR_BODY = "={{ JSON.stringify($('Postar agora?').item.json.tipo === 'dm' ? { recipient: { id: $('Postar agora?').item.json.autor_id }, message: { text: $('Postar agora?').item.json.resposta } } : { message: $('Postar agora?').item.json.resposta }) }}"

GRAVAR_SQL = """update instagram.interacoes set status = $2, categoria = nullif($3,''), resposta = nullif($4,''), erro = nullif($5,''),
  respondido_em = case when $2 = 'respondido' then now() else respondido_em end where id = $1;"""

RESULTADO_POST_JS = r"""
const d = $('Decidir').item.json;
const r = $json || {};
const ok = !r.error && (r.id || r.message_id);
return { json: { ...d, status: ok ? 'respondido' : 'falhou', erro: ok ? null : ('Instagram: ' + (r.error?.message || 'sem resposta')).slice(0, 300) } };
"""

RESUMO_JS = r"""
const itens = $('Juntar decisões').all().map(x => x.json);
const corta = s => String(s || '').replace(/\s+/g, ' ').slice(0, 140);
const linhas = [];
for (const x of itens) {
  // item vazio (sem id, texto nem autor) não é interação real: não avisa
  if (!x.id && !x.texto && !x.autor_user) continue;
  if (!x.texto && !x.autor_user && x.status !== 'falhou') continue;
  const quem = x.tipo === 'dm' ? 'DM' : ('comentário' + (x.autor_user ? ' @' + x.autor_user : ''));
  if (x.status === 'rascunho') linhas.push('📝 ' + quem + ': "' + corta(x.texto) + '"\n   ↳ ' + corta(x.resposta));
  else if (x.status === 'humano' || x.escalar) linhas.push('🙋 PRECISA DE VOCÊ (' + x.categoria + ') ' + quem + ': "' + corta(x.texto) + '"' + (x.resposta ? '\n   ↳ já respondi: ' + corta(x.resposta) : ''));
  else if (x.status === 'falhou') linhas.push('⚠️ falhou ' + quem + ': ' + corta(x.erro));
}
if (!linhas.length) return [];
return [{ json: { texto: '📸 Instagram @julia_epietro\n\n' + linhas.join('\n\n') +
  (itens.some(x => x.status === 'rascunho') ? '\n\n(Modo rascunho: nada foi postado. Para postar sozinho: afiliados.settings ig_respostas_modo = automatico)' : '') } }];
"""

w41 = wf("IGresponder00001", "[Instagram] 41 Responder comentários e DMs (2 em 2 min)", [
    node("r0", "A cada 2 min", "n8n-nodes-base.scheduleTrigger", 1.2, [0, 0], {"rule": {"interval": [{"field": "minutes", "minutesInterval": 2}]}}),
    node("r0b", "Teste manual", "n8n-nodes-base.manualTrigger", 1, [0, 160], {}),
    pg("r1", "Pegar fila", [220, 0], PEGAR_SQL),
    ig_get("r2", "Conferir comentário", [440, 0],
           "={{ $json.tipo === 'comentario' ? '" + API + "/' + $json.id + '?fields=id,text,username,media{id,caption,media_product_type}' : '" + API + "/' + $json.ig_user_id + '?fields=id,username' }}"),
    code("r3", "Montar pedido", [660, 0], MONTAR_PEDIDO_JS, each=True),
    node("r4", "Claude escreve", "n8n-nodes-base.httpRequest", 4.2, [880, 0], {"method": "POST", "url": "https://api.anthropic.com/v1/messages",
        "authentication": "predefinedCredentialType", "nodeCredentialType": "anthropicApi",
        "sendHeaders": True, "headerParameters": {"parameters": [{"name": "anthropic-version", "value": "2023-06-01"}]},
        "sendBody": True, "specifyBody": "json", "jsonBody": "={{ JSON.stringify($json.valido ? $json.corpo : { model: 'x' }) }}",
        "options": {"response": {"response": {"neverError": True}}, "timeout": 60000}}, {"anthropicApi": {"id": "jDYsfBp9NHGNiomo", "name": "Anthropic account"}}),
    code("r5", "Decidir", [1100, 0], r"""
const i = $('Montar pedido').item.json;
if (!i.valido) return { json: { id: i.id, tipo: i.tipo, autor_id: i.autor_id, acao: 'ignorar', status: 'ignorado', categoria: null, resposta: null, erro: i.motivo_invalido } };
""" + DECIDIR_JS.strip().split("\n", 1)[1], each=True),
    se("r6", "Postar agora?", [1320, 0], "={{ $json.acao }}", "equals", "postar"),
    ig_get("r6b", "Token da Página", [1540, -300],
            "={{ '" + API + "/' + $('Pegar fila').item.json.ig_page_id + '?fields=access_token' }}"),
    ig_post_page("r7", "Responder no Instagram", [1760, -100], POSTAR_URL, POSTAR_BODY),
    code("r8", "Resultado do post", [1760, -100], RESULTADO_POST_JS, each=True),
    node("r9", "Juntar decisões", "n8n-nodes-base.noOp", 1, [1980, 0], {}),
    pg("r10", "Gravar resultado", [2200, 0], GRAVAR_SQL,
       "={{ [ $json.id, $json.status, $json.categoria || '', $json.resposta || '', $json.erro || '' ] }}"),
    code("r11", "Resumo para o Victor", [2420, 0], RESUMO_JS),
    tg("r12", "Avisar no Telegram", [2640, 0], "={{ $json.texto }}"),
], [("A cada 2 min", "Pegar fila"), ("Teste manual", "Pegar fila"), ("Pegar fila", "Conferir comentário"), ("Conferir comentário", "Montar pedido"),
    ("Montar pedido", "Claude escreve"), ("Claude escreve", "Decidir"), ("Decidir", "Postar agora?"),
    ("Postar agora?", "Token da Página", 0), ("Token da Página", "Responder no Instagram"), ("Postar agora?", "Juntar decisões", 1),
    ("Responder no Instagram", "Resultado do post"), ("Resultado do post", "Juntar decisões"),
    ("Juntar decisões", "Gravar resultado"), ("Gravar resultado", "Resumo para o Victor"), ("Resumo para o Victor", "Avisar no Telegram")], PRIVADO)
# O nó "Claude escreve" com corpo inválido ({model:'x'}) só acontece quando o comentário não foi confirmado: a API devolve erro e "Decidir" ignora.
# "Resumo para o Victor" roda uma vez com todos os itens (modo padrão runOnceForAllItems).


# =====================================================================================
# 42 Métricas do Instagram -> painel
# =====================================================================================
DATAS_JS = r"""
// Dia de Brasília: ontem e hoje (o dia atual é parcial)
const agora = Date.now(), dia = 864e5, off = 3 * 36e5;
const hoje0 = Math.floor((agora - off) / dia) * dia + off;
const resposta = $('Perfil').first().json;
const pages = Array.isArray(resposta.data) ? resposta.data : [];
const page = pages.find(x => String(x.instagram_business_account?.username || '').toLowerCase() === 'julia_epietro')
  || pages.find(x => x.instagram_business_account?.id) || {};
const perfil = page.instagram_business_account || {};
const uid = String(perfil.id || '');
const erroPerfil = resposta.error?.message || (!uid ? 'Nenhuma Página retornou uma conta profissional Instagram vinculada.' : '');
return [
  { json: { data: new Date(hoje0 - dia - off).toISOString().slice(0, 10), since: Math.floor((hoje0 - dia) / 1000), until: Math.floor(hoje0 / 1000), uid, page_id: String(page.id || ''), profile_error: erroPerfil } },
  { json: { data: new Date(hoje0 - off).toISOString().slice(0, 10), since: Math.floor(hoje0 / 1000), until: Math.floor(agora / 1000) - 60, uid, page_id: String(page.id || ''), profile_error: erroPerfil } },
];
"""
DIA_METRICAS = "reach,views,profile_views,website_clicks,accounts_engaged,total_interactions,likes,comments,shares,saves"
SEPARAR_MIDIAS_JS = r"""
const r = $('Listar posts e reels').first().json;
const lista = (r.data || []);
if (!lista.length) return [{ json: { vazio: true, id: 'nenhum', tipo: '' } }];
return lista.map(m => ({ json: { id: m.id, tipo: m.media_product_type === 'REELS' ? 'REELS' : (m.media_type === 'CAROUSEL_ALBUM' ? 'CARROSSEL' : 'FEED'),
  data: String(m.timestamp || '').slice(0, 10), ts: m.timestamp, legenda: String(m.caption || '').slice(0, 160), link: m.permalink,
  curtidas: m.like_count ?? null, comentarios: m.comments_count ?? null } }));
"""
SEPARAR_STORIES_JS = r"""
const r = $('Listar stories').first().json;
const lista = (r.data || []);
if (!lista.length) return [{ json: { vazio: true, id: 'nenhum' } }];
return lista.map(m => ({ json: { id: m.id, data: String(m.timestamp || '').slice(0, 10), ts: m.timestamp, link: m.permalink, tipo_midia: m.media_type } }));
"""
JUNTAR42_JS = r"""
const valor = (r, nome) => { const x = (r?.data || []).find(z => z.name === nome); if (!x) return null;
  if (x.total_value) return Number(x.total_value.value ?? 0); if (x.values?.length) return Number(x.values.at(-1).value ?? 0); return null; };
const docs = [], erros = [];
const respostaPerfil = $('Perfil').first().json;
const pages = Array.isArray(respostaPerfil.data) ? respostaPerfil.data : [];
const page = pages.find(x => String(x.instagram_business_account?.username || '').toLowerCase() === 'julia_epietro')
  || pages.find(x => x.instagram_business_account?.id) || {};
const perfil = page.instagram_business_account || {};
if (respostaPerfil.error) erros.push('perfil: ' + respostaPerfil.error.message);
else if (!perfil.id) erros.push('perfil: nenhuma conta profissional Instagram vinculada a uma Página acessível pelo token');
const datas = $('Dias').all().map(x => x.json);
if (!respostaPerfil.error && perfil.id) {
  const hoje = datas[1]?.data || new Date().toISOString().slice(0, 10);
  docs.push({ colecao: 'ig_perfil', doc_id: hoje, dados: { data: hoje, usuario: perfil.username, seguidores: perfil.followers_count ?? null,
    seguindo: perfil.follows_count ?? null, publicacoes: perfil.media_count ?? null, page_id: page.id } });
}
const ins = $('Insights do dia').all().map(x => x.json), seg = $('Seguidores do dia').all().map(x => x.json);
datas.forEach((d, k) => {
  const r = ins[k] || {}, s = seg[k] || {};
  if (r.error) { erros.push('insights ' + d.data + ': ' + r.error.message); return; }
  const fu = (s.data || []).find(z => z.name === 'follows_and_unfollows');
  const br = fu?.total_value?.breakdowns?.[0]?.results || [];
  const pega = t => { const x = br.find(z => (z.dimension_values || []).includes(t)); return x ? Number(x.value) : null; };
  docs.push({ colecao: 'ig_dia', doc_id: d.data, dados: { data: d.data, parcial: k === 1,
    alcance: valor(r, 'reach'), views: valor(r, 'views'), visitas_perfil: valor(r, 'profile_views'), cliques_link_bio: valor(r, 'website_clicks'),
    contas_engajadas: valor(r, 'accounts_engaged'), interacoes: valor(r, 'total_interactions'), curtidas: valor(r, 'likes'),
    comentarios: valor(r, 'comments'), compartilhamentos: valor(r, 'shares'), salvos: valor(r, 'saves'),
    novos_seguidores: pega('FOLLOWER'), deixaram_de_seguir: pega('NON_FOLLOWER') } });
});
const mids = $('Separar posts').all().map(x => x.json), mins = $('Insights do post').all().map(x => x.json);
mids.forEach((m, k) => {
  if (m.vazio) return;
  const r = mins[k] || {};
  docs.push({ colecao: 'ig_midia', doc_id: m.id, dados: { ...m, alcance: valor(r, 'reach'), views: valor(r, 'views'),
    curtidas: valor(r, 'likes') ?? m.curtidas, comentarios: valor(r, 'comments') ?? m.comentarios, compartilhamentos: valor(r, 'shares'),
    salvos: valor(r, 'saved'), interacoes: valor(r, 'total_interactions'), tempo_medio_reels_ms: valor(r, 'ig_reels_avg_watch_time'),
    erro: r.error ? String(r.error.message).slice(0, 120) : null } });
});
const sts = $('Separar stories').all().map(x => x.json), sins = $('Insights do story').all().map(x => x.json);
sts.forEach((m, k) => {
  if (m.vazio) return;
  const r = sins[k] || {};
  docs.push({ colecao: 'ig_story', doc_id: m.id, dados: { ...m, alcance: valor(r, 'reach'), views: valor(r, 'views'),
    compartilhamentos: valor(r, 'shares'), interacoes: valor(r, 'total_interactions'), cliques_link: valor(r, 'link_clicks') ?? null } });
});
docs.push({ colecao: 'ig_sistema', doc_id: 'leitura', dados: { lido_em: new Date().toISOString(), erros, ig_user_id: perfil.id || null } });
return [{ json: { docs: JSON.stringify(docs), n: docs.length, uid: String(perfil.id || ''), page_id: String(page.id || ''), erros } }];
"""
GRAVAR42_SQL = """with d as (insert into afiliados.painel_docs (colecao, doc_id, dados)
  select x->>'colecao', x->>'doc_id', x->'dados' from jsonb_array_elements($1::jsonb) x
  on conflict (colecao, doc_id) do update set dados = afiliados.painel_docs.dados || excluded.dados, atualizado_em = now() returning 1),
u as (update afiliados.settings set valor = $2 where chave = 'ig_user_id' and valor is distinct from $2 returning 1),
p as (insert into afiliados.settings (chave, valor)
  select 'ig_page_id', $3 where nullif($3, '') is not null
  on conflict (chave) do update set valor = excluded.valor where afiliados.settings.valor is distinct from excluded.valor returning 1)
select count(*) gravados from d;"""
MIDIA_INSIGHTS = ("={{ $json.vazio ? '" + API + "/me?fields=id' : '" + API + "/' + $json.id + '/insights?metric=' + "
                  "($json.tipo === 'REELS' ? 'reach,views,likes,comments,shares,saved,total_interactions,ig_reels_avg_watch_time' : 'reach,views,likes,comments,shares,saved,total_interactions') }}")
w42 = wf("IGmetricas000001", "[Instagram] 42 Métricas para o painel (3 em 3 h)", [
    node("m0", "A cada 3 h", "n8n-nodes-base.scheduleTrigger", 1.2, [0, 0], {"rule": {"interval": [{"field": "hours", "hoursInterval": 3}]}}),
    node("m0b", "Teste manual", "n8n-nodes-base.manualTrigger", 1, [0, 160], {}),
    ig_get("m1", "Perfil", [220, 0], API + "/me/accounts?fields=id,name,instagram_business_account{id,username,followers_count,follows_count,media_count},connected_instagram_account{id,username},tasks&limit=100"),
    code("m2", "Dias", [440, 0], DATAS_JS),
    ig_get("m3", "Insights do dia", [660, 0], "={{ '" + API + "/' + $json.uid + '/insights?metric=" + DIA_METRICAS + "&period=day&metric_type=total_value&since=' + $json.since + '&until=' + $json.until }}"),
    ig_get("m4", "Seguidores do dia", [880, 0], "={{ '" + API + "/' + $('Dias').item.json.uid + '/insights?metric=follows_and_unfollows&period=day&metric_type=total_value&breakdown=follow_type&since=' + $('Dias').item.json.since + '&until=' + $('Dias').item.json.until }}"),
    ig_get("m5", "Listar posts e reels", [1100, 0], "={{ '" + API + "/' + $('Dias').first().json.uid + '/media?fields=id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count&limit=40' }}", executeOnce=True),
    code("m6", "Separar posts", [1320, 0], SEPARAR_MIDIAS_JS),
    ig_get("m7", "Insights do post", [1540, 0], MIDIA_INSIGHTS),
    ig_get("m8", "Listar stories", [1760, 0], "={{ '" + API + "/' + $('Dias').first().json.uid + '/stories?fields=id,media_type,permalink,timestamp' }}", executeOnce=True),
    code("m9", "Separar stories", [1980, 0], SEPARAR_STORIES_JS),
    ig_get("m10", "Insights do story", [2200, 0], "={{ $json.vazio ? '" + API + "/me?fields=id' : '" + API + "/' + $json.id + '/insights?metric=reach,views,replies,shares,total_interactions' }}"),
    code("m11", "Juntar", [2420, 0], JUNTAR42_JS),
    pg("m12", "Gravar no painel", [2640, 0], GRAVAR42_SQL, "={{ [ $json.docs, $json.uid, $json.page_id ] }}"),
], [("A cada 3 h", "Perfil"), ("Teste manual", "Perfil"), ("Perfil", "Dias"), ("Dias", "Insights do dia"), ("Insights do dia", "Seguidores do dia"),
    ("Seguidores do dia", "Listar posts e reels"), ("Listar posts e reels", "Separar posts"), ("Separar posts", "Insights do post"),
    ("Insights do post", "Listar stories"), ("Listar stories", "Separar stories"), ("Separar stories", "Insights do story"),
    ("Insights do story", "Juntar"), ("Juntar", "Gravar no painel")], {**SETTINGS, "saveDataSuccessExecution": "none"})


# =====================================================================================
# 43 Links do site da bio (/ig/...)
# =====================================================================================
#   /ig/v?v=<visita>&o=<origem>     -> registra a visita (o site chama ao abrir); responde 204
#   /ig/g/<categoria>?v=...         -> grupo ABERTO com vaga da categoria (senão o geral C01; senão volta ao site com aviso)
#   /ig/t?v=...                     -> perfil do TikTok (ig_tiktok_url)
#   /ig/l/<slug>?v=...              -> landing page do grupo (grupodeachados.tech/<slug>), marcada como vinda do Instagram
#   /ig/o/<produto_id>?v=...        -> link de afiliado do produto, com a tag/etiqueta do Instagram quando configurada
#   /ig/api                         -> JSON com as categorias que têm grupo com vaga (o site usa para montar os botões)
ENTENDER_JS = r"""
const q = $json.query || {};
const partes = String(q.c || '').replace(/^\/+/, '').split(/[/?#]/).filter(Boolean);
const mapa = { v: 'visita', g: 'grupo', t: 'tiktok', o: 'produto', l: 'landing', api: 'api' };
const tipo = mapa[partes[0]] || 'outro';
const limpa = (s, n) => String(s || '').replace(/[^\w.-]/g, '').slice(0, n);
return [{ json: { tipo, alvo: limpa(partes[1], 40).toUpperCase(), visita: limpa(q.v, 32),
  origem: limpa(q.o || q.utm_content || q.utm_source, 40) } }];
"""
LINK_SQL = """with cfg as (select
  coalesce((select valor::int from afiliados.settings where chave = 'ig_folga_grupo'), 20) folga,
  coalesce((select valor from afiliados.settings where chave = 'categoria_geral'), 'C01') geral,
  (select valor from afiliados.settings where chave = 'ig_tiktok_url') tiktok,
  coalesce((select valor from afiliados.settings where chave = 'site_base'), 'https://grupodeachados.tech') base,
  (select valor from afiliados.settings where chave = 'amazon_tag_instagram') tag_amz,
  (select valor from afiliados.settings where chave = 'ml_matt_word_instagram') ml_word,
  string_to_array(coalesce((select valor from afiliados.settings where chave = 'ig_categorias'), 'C01'), ',') cats),
grupo as (select g.codigo, g.invite_link from afiliados.groups g, cfg
  where $1 = 'grupo' and g.estado = 'aberto' and g.invite_link is not null and g.membros < g.limite - cfg.folga
    and (g.categoria_id = $2 or g.categoria_id = cfg.geral)
  order by (g.categoria_id = $2) desc, g.criado_em limit 1),
prod as (select p.marketplace, p.link_afiliado from afiliados.products p where $1 = 'produto' and p.id::text = $2 and p.ativo and p.link_afiliado is not null),
dest as (select case $1 when 'grupo' then (select invite_link from grupo) when 'tiktok' then (select tiktok from cfg)
  when 'produto' then (select link_afiliado from prod)
  -- landing page do grupo (ex.: /ig/l/achadinhos): a landing repassa utm_campaign=instagram ao botão Entrar (workflow 25)
  when 'landing' then (select base from cfg) || '/' || lower($2) || '?utm_source=instagram&utm_campaign=instagram' end as d),
ins as (insert into instagram.cliques (visita, tipo, alvo, grupo_codigo, origem, destino, sem_vaga)
  select nullif($3,''), case when $1 = 'landing' then 'outro' else $1 end, case when $1 = 'landing' then 'landing ' || lower($2) else nullif($2,'') end,
    (select codigo from grupo), nullif($4,''), (select d from dest), ($1 = 'grupo' and not exists (select 1 from grupo))
  where $1 in ('visita', 'grupo', 'tiktok', 'produto') or ($1 = 'landing' and $2 <> '') returning 1)
select $1 as tipo, (select d from dest) as destino, (select marketplace from prod) as loja, (select tag_amz from cfg) as tag_amz,
  (select ml_word from cfg) as ml_word, (select count(*) from ins) as gravou,
  case when $1 = 'api' then (select coalesce(json_agg(json_build_object('id', c.id, 'nome', c.nome) order by array_position(cfg.cats, c.id)), '[]')
    from afiliados.category_config c, cfg where c.id = any(cfg.cats) and exists (
      select 1 from afiliados.groups g where g.estado = 'aberto' and g.invite_link is not null and g.membros < g.limite - cfg.folga
        and (g.categoria_id = c.id or (c.id = cfg.geral and g.categoria_id = cfg.geral)))) end as categorias;"""
DESTINO_JS = r"""
const x = $json, e = $('Entender pedido').first().json;
let destino = x.destino || '';
// Produto: troca o identificador de afiliado pelo do Instagram, para a loja separar as vendas deste canal
if (e.tipo === 'produto' && destino) {
  if (x.loja === 'amazon' && x.tag_amz) destino = destino.replace(/([?&]tag=)[^&#]*/, '$1' + encodeURIComponent(x.tag_amz));
  if (x.loja === 'mercadolivre' && x.ml_word) destino = destino.replace(/([?&]matt_word=)[^&#]*/, '$1' + encodeURIComponent(x.ml_word));
}
if (!destino) destino = %s + (e.tipo === 'grupo' ? '?sem_vaga=1' : '');
const modo = e.tipo === 'api' ? 'json' : (e.tipo === 'visita' ? 'vazio' : 'redirect');
return [{ json: { modo, destino, categorias: x.categorias || [] } }];
""" % json.dumps(SITE)
w43 = wf("IGlinksBio000001", "[Instagram] 43 Links do site da bio (/ig/...)", [
    node("l0", "Clique no site", "n8n-nodes-base.webhook", 2, [0, 0], {"httpMethod": "GET", "path": "instagram-link", "responseMode": "responseNode", "options": {}},
         webhookId="instagram-link"),
    code("l1", "Entender pedido", [220, 0], ENTENDER_JS),
    pg("l2", "Contar e escolher", [440, 0], LINK_SQL, "={{ [ $json.tipo, $json.alvo, $json.visita, $json.origem ] }}"),
    code("l3", "Destino", [660, 0], DESTINO_JS),
    se("l4", "É redirecionamento?", [880, 0], "={{ $json.modo }}", "equals", "redirect"),
    responder("l5", "Redirecionar", [1100, -100], respondWith="redirect", redirectURL="={{ $json.destino }}", options={"responseCode": 302}),
    se("l6", "É a lista?", [1100, 100], "={{ $json.modo }}", "equals", "json"),
    responder("l7", "Lista de categorias", [1320, 40], respondWith="json", responseBody="={{ { categorias: $json.categorias } }}",
              options={"responseCode": 200, "responseHeaders": {"entries": [{"name": "Cache-Control", "value": "no-store"}]}}),
    responder("l8", "Visita anotada", [1320, 200], respondWith="noData", options={"responseCode": 204}),
], [("Clique no site", "Entender pedido"), ("Entender pedido", "Contar e escolher"), ("Contar e escolher", "Destino"), ("Destino", "É redirecionamento?"),
    ("É redirecionamento?", "Redirecionar", 0), ("É redirecionamento?", "É a lista?", 1), ("É a lista?", "Lista de categorias", 0), ("É a lista?", "Visita anotada", 1)],
   {**SETTINGS, "saveDataSuccessExecution": "none"})


# =====================================================================================
# 44 Grupos: foto dos membros + aviso quando faltar grupo com vaga
# =====================================================================================
FOTO_SQL = """insert into afiliados.group_membros_hist (group_codigo, membros)
select codigo, membros from afiliados.groups where estado in ('criado', 'aberto', 'cheio') and membros > 0
on conflict do nothing;"""
SAUDE_SQL = """with cfg as (select coalesce((select valor::int from afiliados.settings where chave = 'ig_folga_grupo'), 20) folga,
  coalesce((select valor from afiliados.settings where chave = 'categoria_geral'), 'C01') geral,
  string_to_array(coalesce((select valor from afiliados.settings where chave = 'ig_categorias'), 'C01'), ',') cats,
  nullif((select valor from afiliados.settings where chave = 'ig_alerta_grupos_em'), '')::timestamptz ultimo),
cat as (select c.id, c.nome,
   (select count(*) from afiliados.groups g where g.categoria_id = c.id and g.estado = 'aberto' and g.invite_link is not null and g.membros < g.limite - cfg.folga) com_vaga,
   (select max(round(100.0 * g.membros / nullif(g.limite, 0))) from afiliados.groups g where g.categoria_id = c.id and g.estado = 'aberto') ocupacao
  from afiliados.category_config c, cfg where c.id = any(cfg.cats)),
falta as (select string_agg(id || ' ' || nome, ', ') l from cat where com_vaga = 0),
quase as (select string_agg(id || ' (' || ocupacao || '%)', ', ') l from cat where com_vaga = 1 and ocupacao >= 85),
semvaga as (select count(*) n from instagram.cliques where tipo = 'grupo' and sem_vaga and ts > now() - interval '1 hour'),
avisar as (select ((select l from falta) is not null or (select l from quase) is not null or (select n from semvaga) > 0)
  and coalesce((select ultimo from cfg) < now() - interval '6 hours', true) v),
marca as (update afiliados.settings set valor = now()::text where chave = 'ig_alerta_grupos_em' and (select v from avisar) returning 1)
select (select v from avisar) avisar, (select l from falta) falta, (select l from quase) quase, (select n from semvaga) semvaga, (select count(*) from marca) marcou;"""
w44 = wf("IGgruposSaude001", "[Instagram] 44 Grupos - membros por hora e falta de vaga", [
    node("g0", "A cada hora", "n8n-nodes-base.scheduleTrigger", 1.2, [0, 0], {"rule": {"interval": [{"field": "hours", "hoursInterval": 1}]}}),
    node("g0b", "Teste manual", "n8n-nodes-base.manualTrigger", 1, [0, 160], {}),
    pg("g1", "Foto dos membros", [220, 0], FOTO_SQL),
    pg("g2", "Checar vagas", [440, 0], SAUDE_SQL, executeOnce=True, alwaysOutputData=True),
    se("g3", "Avisar?", [660, 0], "={{ $json.avisar }}"),
    tg("g4", "Avisar Victor", [880, -60], "=👥 Grupos de WhatsApp (link da bio do Instagram)\n{{ $json.falta ? '❌ Sem grupo aberto com vaga: ' + $json.falta + '. Quem clica nessas categorias está indo para o grupo geral.\\n' : '' }}{{ $json.quase ? '⚠️ Último grupo quase cheio: ' + $json.quase + '. Bom criar o próximo grupo agora.\\n' : '' }}{{ Number($json.semvaga) > 0 ? '🚫 ' + $json.semvaga + ' clique(s) na última hora sem NENHUM grupo com vaga (a pessoa voltou para o site).' : '' }}"),
], [("A cada hora", "Foto dos membros"), ("Teste manual", "Foto dos membros"), ("Foto dos membros", "Checar vagas"), ("Checar vagas", "Avisar?"), ("Avisar?", "Avisar Victor")],
   {**SETTINGS, "saveDataSuccessExecution": "none"})


os.makedirs(os.path.join(ROOT, "n8n"), exist_ok=True)
# 45: o app da Meta está "Não publicado" (publicar exige verificação de empresa/CNPJ, que o Victor não tem).
# Nesse modo a Meta não entrega ao webhook (40) comentários de quem não tem papel no app. A API, porém, lê os
# comentários dos posts da própria conta. Este workflow busca os comentários recentes e os põe na fila do 41.
# O id do comentário é a chave: o que o webhook já gravou não duplica.
COMENT_JS = r"""
const m = $input.first().json;
if (m.error) throw new Error('API do Instagram: ' + m.error.message);
const proprio = 'julia_epietro', limite = Date.now() - 2 * 86400e3;
// literal SQL comum; '$' vira chr(36) porque o nó do Postgres trata '$<número>' como parâmetro
const q = s => "'" + String(s ?? '').replace(/'/g, "''").replace(/\$/g, "'||chr(36)||'") + "'";
const linhas = [];
for (const md of (m.data || [])) for (const c of ((md.comments || {}).data || [])) {
  if ((c.username || '') === proprio || new Date(c.timestamp).getTime() < limite) continue;
  linhas.push(`(${q(c.id)},'comentario',${q(md.id)},null,${q((c.from || {}).id || '')},${q(c.username)},${q(c.text)},${q(c.timestamp)}::timestamptz)`);
}
const sql = linhas.length
  ? 'insert into instagram.interacoes (id, tipo, media_id, parent_id, autor_id, autor_user, texto, recebido_em) values '
    + linhas.join(',') + ' on conflict (id) do nothing returning id'
  : 'select 1 where false';
return [{ json: { sql, candidatos: linhas.length } }];
"""
w45 = wf("IGcomentApi00001", "[Instagram] 45 Buscar comentários pela API (2 em 2 min)", [
    node("k0", "A cada 2 min", "n8n-nodes-base.scheduleTrigger", 1.2, [0, 0], {"rule": {"interval": [{"field": "minutes", "minutesInterval": 2}]}}),
    node("k1", "Teste manual", "n8n-nodes-base.manualTrigger", 1, [0, 200], {}),
    ig_get("k2", "Posts e comentários", [220, 100],
           "https://graph.facebook.com/v27.0/17841480765185597/media?limit=10&fields=id,timestamp,comments.limit(50){id,timestamp,username,text,from}"),
    code("k3", "Montar inserção", [440, 100], COMENT_JS),
    pg("k4", "Pôr na fila do 41", [660, 100], "={{ $json.sql }}", alwaysOutputData=True),
], [("A cada 2 min", "Posts e comentários"), ("Teste manual", "Posts e comentários"),
    ("Posts e comentários", "Montar inserção"), ("Montar inserção", "Pôr na fila do 41")], settings=PRIVADO)


for nome, data in [("40_ig_webhook", w40), ("41_ig_responder", w41), ("42_ig_metricas", w42), ("43_ig_links", w43), ("44_ig_grupos", w44), ("45_ig_comentarios_api", w45)]:
    json.dump(data, open(os.path.join(ROOT, "n8n", nome + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("ok")
