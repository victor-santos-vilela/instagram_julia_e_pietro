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

## 2. Credencial Meta/n8n (Victor)
1. A conta @julia_epietro precisa ser **profissional** (Criador de conteúdo ou Empresa).
2. A configuração escolhida no app é **API do Instagram (login unificado)**, variação **Geral**, tipo **Token de acesso do usuário do sistema**. O token fica sem expiração; trate-o como segredo.
3. No **Meta Business Settings → Usuários → Usuários do sistema**, abra o usuário do sistema que gerou o token e confirme que ele tem acesso ao ativo Instagram **@julia_epietro**. Se não aparecer, use **Adicionar ativos → Contas do Instagram** e conceda as tarefas necessárias: **Analisar (ANALYZE)**, **Atividade da comunidade (COMMUNITY_ACTIVITY)**, **Mensagens (MESSAGES)** e **Conteúdo (CONTENT)**. O fato de a configuração do app listar “Contas do Instagram” não garante que o ativo já está atribuído ao usuário do sistema.
4. Para a API com Login do Facebook, a conta profissional precisa estar vinculada a uma Página do Facebook. Confirme também que essa Página está acessível ao usuário do sistema. A consulta de diagnóstico confirmou que `/me/accounts` retorna a Página conectada à conta profissional `@julia_epietro`; o workflow 42 usa o ID da conta do Instagram (`17841480765185597`), não o ID da Página.
5. O token/configuração precisa ter as permissões apropriadas para cada recurso:
   - Perfil, publicações e comentários: `instagram_basic`, `instagram_manage_comments` e permissões de Página aplicáveis.
   - Métricas: **`instagram_manage_insights`** e `pages_read_engagement` (ou `pages_show_list`, conforme o endpoint).
   - Mensagens e webhook: `instagram_manage_messages`, `pages_manage_metadata`; para chamadas de mensagens, a Meta exige token de acesso à Página vinculada e tarefa **MESSAGING**. O workflow 41 agora solicita o token da Página em tempo de execução usando a credencial de usuário do sistema; o nó de envio usa esse token dinamicamente e os dados de execução não são salvos.
   
   A leitura de permissões da API confirmou que `instagram_basic`, `instagram_manage_comments`, `instagram_manage_insights`, `instagram_manage_messages`, `pages_show_list`, `pages_read_engagement` e `pages_manage_metadata` estão concedidas. A Página conectada retornou as tarefas `MANAGE`, `CREATE_CONTENT`, `MODERATE`, `MESSAGING` e `ANALYZE`.
   
   **Mensagens:** a Meta exige um **token de acesso da Página** com a tarefa `MESSAGING` para chamadas de mensagens. A credencial atual é o token de usuário do sistema; portanto, mantenha os workflows 40/41 desativados até configurar e testar uma credencial de token da Página. [Documentação oficial](https://developers.facebook.com/docs/graph-api/reference/page/conversations/).
6. No n8n, a credencial já criada chama-se **Instagram Graph**: tipo **Header Auth**, nome do header `Authorization`, valor `Bearer <token>` (com um espaço depois de `Bearer`). O token não deve ser colocado em código, GitHub ou mensagens.
7. Os workflows foram ajustados para usar `https://graph.facebook.com/v27.0`. Não use o endpoint de renovação `graph.instagram.com/refresh_access_token`, que pertence ao fluxo diferente de Login do Instagram.
8. No app do Instagram: Configurações → Mensagens e respostas a stories → Ferramentas conectadas → **permitir acesso às mensagens**.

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
Status em 01/12/2026: workflows 40 (webhook) e 42 (métricas) ativados; workflow 42 testado com sucesso, retornando métricas e salvando os IDs da conta Instagram e da Página. O webhook 40 aguarda cadastrar/verificar o callback no painel da Meta. Workflow 41 (respostas) permanece desativado até validar o token dinâmico da Página e o recebimento de um evento de teste. Os workflows 43 (links) e 44 (grupos) já estão ativos.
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
