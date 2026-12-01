# Implantação passo a passo

Ordem importa: banco → workflows → site → Meta. Itens marcados **(Victor)** só o Victor pode fazer (login, token, aprovação).
Comandos rodam a partir do repo `afiliados-whatsapp` (onde estão `tools/sql.py` e `tools/n8n.py`), com os dois repos lado a lado.

## 1. Banco (Supabase)
```bash
python -I tools/sql.py "$(cat db/007_canais_e_membros.sql)"
```
```bash
python -I tools/sql.py "$(cat ../instagram_julia_e_pietro/db/001_instagram.sql)"
```
Os dois são idempotentes (podem rodar de novo). **Antes** de importar o workflow 32 novo: a consulta do painel lê o schema `instagram` e a view `commissions_canal`; sem eles o painel inteiro dá erro.

## 2. Credencial do Instagram no n8n (Victor)
1. Conta @julia_epietro precisa ser **profissional** (Criador de conteúdo ou Empresa). Pela tela, já é de criador.
2. https://developers.facebook.com → Criar app → caso de uso **"Gerenciar mensagens e conteúdo no Instagram"** (API do Instagram com login do Instagram).
3. Em "Configuração da API com login do Instagram": adicionar a conta @julia_epietro e **gerar o token** com as permissões
   `instagram_business_basic`, `instagram_business_manage_comments`, `instagram_business_manage_messages`, `instagram_business_manage_insights`.
4. No n8n: Credentials → New → **Header Auth** → nome `Instagram Graph`, Name `Authorization`, Value `Bearer <token>`.
   Depois de criar, abra os workflows 41/42 e confira se os nós HTTP apontam para essa credencial (o JSON traz o id `IGgraphApi000001`; se o n8n criar outro id, é só selecionar a credencial no nó).
5. **O token de longa duração vale 60 dias.** Renovar antes de vencer (Meta: `GET https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token&access_token=<token>`) e trocar na credencial. Se vencer, o Supervisor avisa ("PRECISA DE VOCÊ": token expirado).
6. No app do Instagram: Configurações → Mensagens e respostas a stories → Ferramentas conectadas → **permitir acesso às mensagens** (sem isso as DMs não chegam pela API).

## 3. Workflows (n8n do VPS)
```bash
python -I ../instagram_julia_e_pietro/tools/build_instagram.py
```
```bash
for f in 40_ig_webhook 41_ig_responder 42_ig_metricas 43_ig_links 44_ig_grupos; do python -I tools/n8n.py import ../instagram_julia_e_pietro/n8n/$f.json; done
```
```bash
python -I tools/build_painel.py && python -I tools/n8n.py import n8n/32_painel_dados.json
```
Ligar: 43 (links) e 44 (grupos) logo; 42 (métricas) quando a credencial existir; 40 (webhook) e 41 (respostas) depois do passo 5.
Testes seguros: `python -I tools/n8n.py run IGmetricas000001` (só lê) e `run IGgruposSaude001` (só lê e avisa).

## 4. Site da bio e rota /ig/
1. Copiar a página para a pasta servida pelo Caddy: `site/juliaepietro/index.html` → `/opt/afiliados/arquivos/site/juliaepietro/index.html`. Pôr a foto do casal como `foto.jpg` na mesma pasta (a mesma da foto de perfil).
2. Atualizar `/opt/afiliados/Caddyfile` com o `infra/vps/Caddyfile` do repo afiliados-whatsapp (bloco `handle_path /ig/*`) e recarregar o Caddy (`docker compose exec caddy caddy reload --config /etc/caddy/Caddyfile`).
3. Conferir: `https://grupodeachados.tech/juliaepietro` abre; `https://grupodeachados.tech/ig/api` devolve `{"categorias":[...]}`; tocar em um grupo leva ao convite.
4. **(Victor)** Instagram → Editar perfil → Links → `https://grupodeachados.tech/juliaepietro?o=bio`.
5. Escolher quais categorias aparecem: `afiliados.settings` chave `ig_categorias` (ex.: `C01,C04,C11`). Só aparecem as que têm grupo **aberto com vaga**; as outras ficam escondidas sozinhas.

## 5. Webhook da Meta (comentários e DMs)
1. Escolher um texto qualquer de verificação e gravar: `python -I tools/sql.py "update afiliados.settings set valor = '<texto>' where chave = 'ig_verify_token'"`.
2. Ligar o workflow 40. No app da Meta → Webhooks (Instagram): URL de callback `https://n8n.grupodeachados.tech/webhook/instagram-meta`, token de verificação = o texto acima → Verificar e salvar. Assinar os campos **comments** e **messages**.
3. Ligar o workflow 41 (começa em `ig_respostas_modo = rascunho`: escreve a resposta e manda no Telegram, **não posta**).
4. Teste: comentar num post com outra conta. Deve aparecer em `instagram.interacoes` e no Telegram em até 2 min.
5. **Atenção (confirmar no painel da Meta):** com o app em modo de desenvolvimento, a Meta costuma entregar eventos só de contas com função no app. Para receber comentários/DMs de qualquer seguidor, o app precisa ser publicado (modo Live), o que pode exigir verificação da empresa e App Review das permissões. Isso é do Victor.
6. Quando o Victor aprovar a qualidade dos rascunhos: `update afiliados.settings set valor = 'automatico' where chave = 'ig_respostas_modo'`. Para parar tudo: `desligado`.

Limites da Meta que a automação respeita: DM só pode ser respondida até 24 h depois da última mensagem da pessoa (mais velhas viram `ignorado`); comentário é confirmado na API antes de responder (evento falso no webhook não gera resposta).

## 6. Rastreamento de vendas por canal (Victor)
Ver `docs/RASTREAMENTO.md`. Resumo do que o Victor cria nas lojas:
- Amazon Associados → Gerenciar IDs de rastreamento → criar um só do Instagram (ex.: `jpinsta-20`). Depois:
  `update afiliados.settings set valor = 'jpinsta-20' where chave = 'amazon_tag_instagram'` e
  `insert into afiliados.rastreio_canais values ('amazon', 'jpinsta-20', 'instagram')`.
- Mercado Livre: criar uma etiqueta só do Instagram no portal de afiliados e gravar em `ml_matt_word_instagram` + `rastreio_canais`.
- Shopee: quando a API sair, usar `sub_id` = `ig` nos links do Instagram e `wa` nos do WhatsApp.
