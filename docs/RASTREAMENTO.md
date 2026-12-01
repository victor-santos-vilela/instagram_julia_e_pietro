# O que dá para medir (e o que não dá)

Regra do painel: **exato** quando a gente conta; **número da Meta/loja** quando vem da plataforma; **estimativa** rotulada quando não existe fonte exata. Nunca inventar o que falta.

| Pergunta | Como é medido | Qualidade |
|---|---|---|
| Seguidores, alcance, views, visitas ao perfil, interações, salvos, compartilhamentos | API do Instagram (workflow 42, a cada 3 h) | Número da Meta. Seguidores ganhos/perdidos só aparecem com 100+ seguidores |
| Desempenho de cada post/reel/story | API, por mídia | Número da Meta. Story só é lido enquanto está no ar (24 h) |
| Quantos clicaram no link da bio | Meta (`website_clicks`) **e** nosso site (visitas contadas pelo `/ig/v`) | Os dois aparecem; a diferença é gente que saiu antes de a página carregar |
| Quem abriu o site e depois foi para o perfil do TikTok | Mesmo id de visita no clique `/ig/t` | **Exato** (no mesmo navegador/sessão) |
| Quem abriu o site e clicou num grupo | Clique `/ig/g/<categoria>`, com o grupo que recebeu a pessoa | **Exato** para o clique |
| Quantas pessoas **entraram** no grupo vindas do Instagram | O WhatsApp não informa de onde a pessoa veio. Contamos as entradas de membros hora a hora (workflow 44) e dividimos proporcionalmente aos cliques de cada origem (Instagram × landing de anúncio) | **Estimativa** (rotulada) |
| Venda de produto mandado no grupo do WhatsApp | Link rastreado `/r/<codigo>` conta o clique; a venda chega pela loja com a tag/sub_id do WhatsApp | Exato por canal **se** cada canal usa um identificador próprio (abaixo) |
| Venda de produto divulgado no Instagram (Amazon, ML, Shopee) | `/ig/o/<produto>` troca a tag/etiqueta pela do Instagram | Exato por canal, depois que o Victor criar os identificadores |
| Venda no TikTok Shop vinda de vídeo dentro do TikTok × link de fora | O próprio TikTok Shop separa os pedidos por origem do conteúdo (vídeo, LIVE, vitrine/cartão de produto) no Creator Center. Se a tarefa que alimenta o painel mandar esse campo (`canal`/`origem`/`tipo_conteudo` em `tiktok_vendas`), a tabela "Vendas por canal" separa sozinha | Depende do relatório do TikTok. **Não** dá para ligar um comprador específico a um clique no Instagram: o TikTok não entrega quem comprou |

## Identificador por canal (sem isso, a loja junta tudo)
| Loja | Onde fica | WhatsApp | Instagram |
|---|---|---|---|
| Amazon | parâmetro `tag=` (ID de rastreamento) | `vilela085-20` | criar, ex.: `jpinsta-20` |
| Mercado Livre | `matt_word=` (etiqueta) | atual (`ml_matt_word`) | criar uma etiqueta e pôr em `ml_matt_word_instagram` |
| Shopee | `sub_id` (até 5 níveis) | `wa` | `ig` (quando a API sair) |
| TikTok Shop | relatório do Creator Center | — | — |

A tabela `afiliados.rastreio_canais` liga cada identificador ao canal; a view `afiliados.commissions_canal` usa isso. Ao importar relatório de comissão de uma loja, gravar o identificador em `commissions.rastreio`.
