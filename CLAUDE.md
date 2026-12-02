# Projeto Instagram @julia_epietro

Instagram "Julia & Pietro | Rotina e Achadinhos". Serve para dar força aos outros dois projetos do Victor:
- **TikTok Shop** (repo `victor-santos-vilela/TikTokShop`, perfil @valeoucilada → @juliaepietro.shop a partir de 18/12/2026);
- **Grupos de ofertas no WhatsApp** (repo `victor-santos-vilela/afiliados-whatsapp`, marca "Radar da Promo", site grupodeachados.tech).

Responda sempre em português do Brasil, direto e prático. **Comece lendo `ANDAMENTO.md`** e atualize-o ao fim de cada etapa.

## Onde fica cada coisa
| O quê | Onde |
|---|---|
| Plano de conteúdo (feed, reels, stories), voz, regras | `docs/ESTRATEGIA_CONTEUDO.md` e `conteudo/` |
| Implantação (Meta, n8n, banco, site) passo a passo | `docs/IMPLANTACAO.md` |
| O que dá e o que não dá para medir (vendas por canal) | `docs/RASTREAMENTO.md` |
| Banco (schema `instagram`, mesmo Supabase dos Afiliados) | `db/*.sql` |
| Workflows do n8n 40–44 (gerados, não editar o JSON à mão) | `tools/build_instagram.py` → `n8n/*.json` |
| Site do link da bio | `site/juliaepietro/index.html` → servido em https://grupodeachados.tech/juliaepietro |
| Aba Instagram do Painel do Victor | repo afiliados-whatsapp: `site/painel/index.html` + `tools/build_painel.py` (workflow 32) |
| Rota `/ig/*` do site | repo afiliados-whatsapp: `infra/vps/Caddyfile` |

O n8n, o banco, o Supervisor e as ferramentas (`tools/n8n.py`, `tools/sql.py`) são os do repo **afiliados-whatsapp**: rode-as de lá, apontando para os arquivos deste repo (ex.: `python -I tools/n8n.py import ../instagram_julia_e_pietro/n8n/41_ig_responder.json`). Todo workflow deste projeto tem nome começando com `[Instagram]` e usa o Supervisor (`AFsupervisor0001`) como Error workflow.

## Regras que nunca mudam
1. **Apresentação do casal e regras do Instagram sobre o perfil são decisão do Victor** (conta no CPF dele). A bio fica como ele deixou; o site e o conteúdo não levam aviso sobre como o casal é produzido. A resposta automática não fala desse assunto: pergunta sobre "vocês são reais / é IA / quem responde" vai para o Victor no Telegram. Não inventar experiência com produto (compra, uso, teste, resultado).
2. **Nada é publicado sem "pode publicar" do Victor no chat.** Preparar, sim. Respostas automáticas começam em modo `rascunho` e só passam a `automatico` quando o Victor mandar.
3. Claude não cria conta, não digita senha/token/código, não paga, não aceita termos nem App Review. Tokens ficam só na credencial do n8n.
4. Sem depoimento, avaliação, número de vendas, desconto, estoque ou urgência inventados. Sem promessa de saúde/beleza/emagrecimento.
5. Métrica sem fonte não existe: no painel, dado que não chegou é "Aguardando dados"/"N/A", nunca zero. Estimativa vai rotulada como estimativa.
6. Não mandar mensagem em grupos de clientes, não adicionar pessoas a grupos, não gastar dinheiro sem aprovação.
7. Privacidade: texto de DM fica só no banco para responder; não vai para o painel, para o Telegram em lote nem para o GitHub. Execuções com comentários/DMs não ficam salvas no n8n.

## Links do site da bio (todos passam pelo workflow 43 e são contados)
- `/ig/g/<categoria>` → grupo **aberto** da categoria com vaga (membros < limite − `ig_folga_grupo`); senão o grupo geral C01 com vaga; senão volta ao site com aviso e o workflow 44 avisa o Victor no Telegram.
- `/ig/l/<slug>` → landing page do grupo (`grupodeachados.tech/<slug>?utm_campaign=instagram`). **O botão Achadinhos (C01) do site usa `/ig/l/achadinhos`** (decisão do Victor, 02/12/2026); a landing leva ao grupo aberto e o clique de entrar fica marcado como campanha `instagram`.
- `/ig/t` → perfil do TikTok (`ig_tiktok_url` em `afiliados.settings`; trocar quando o @ mudar).
- `/ig/o/<id do produto>` → link de afiliado do produto com a tag/etiqueta do Instagram (para a loja separar as vendas do canal). Use em sticker de link nos stories.
- Parâmetro `?o=` diz a origem (bio, story, reel...). Ex.: link da bio = `https://grupodeachados.tech/juliaepietro?o=bio`.
