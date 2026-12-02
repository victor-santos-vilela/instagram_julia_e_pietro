# Andamento (atualizar ao fim de cada etapa)

Última atualização: 02/12/2026

## No ar (conferido pela internet em 02/12/2026)
- PR afiliados-whatsapp#2 juntado ao main pelo Victor e implantado no VPS.
- https://grupodeachados.tech/juliaepietro: idêntico a `site/juliaepietro/index.html` do GitHub. Falta a `foto.jpg` (404; a página funciona sem ela).
- https://grupodeachados.tech/ig/api responde; hoje só a C01 tem grupo aberto com vaga.
- Painel (https://grupodeachados.tech/painel): igual ao `main` do afiliados-whatsapp, com a aba Instagram.
- Webhook da Meta (workflow 40) responde: token errado recebe 403, como esperado.

## Feito
- Estrutura do repo, `CLAUDE.md`, estratégia de conteúdo, plano da semana 1 (rascunho), guia de implantação e de rastreamento.
- Banco: `db/001_instagram.sql` (schema `instagram`: interações e cliques do link da bio; configurações em `afiliados.settings`).
  No repo afiliados-whatsapp: `db/007_canais_e_membros.sql` (canal de cada venda por tag/sub_id, histórico de membros dos grupos).
- Workflows gerados por `tools/build_instagram.py`: 40 webhook da Meta, 41 respostas (modo rascunho por padrão), 42 métricas, 43 links da bio, 44 vagas dos grupos.
- Site do link da bio: `site/juliaepietro/index.html` (categorias com vaga, TikTok, aviso de link de afiliado).
- Painel do Victor (repo afiliados-whatsapp): aba **Instagram** + parte `instagram`/`canais` na API (workflow 32) + rota `/ig/*` no Caddyfile.

## Testes feitos (01/12)
- Migrações aplicadas 2x num Postgres 16 local com o esquema completo dos Afiliados (idempotentes).
- Consultas dos workflows 40, 41, 42, 43, 44 e 32 executadas com dados de teste: grupo cheio é pulado (folga de 20), cai no grupo geral, sem vaga registra e avisa uma vez a cada 6 h, DM com mais de 23 h é ignorada, modo `desligado` não pega nada.
- Código JS de todos os nós compilado; troca de tag Amazon/etiqueta ML testada.
- Painel e site abertos no Chromium (1280 px e 390 px): sem erro de JS, sem rolagem lateral.
- **Não testado:** chamadas reais à API do Instagram e ao Claude (dependem da credencial), formato exato dos eventos do webhook em produção.

## Pendente do Victor
- Criar o app na Meta, gerar o token e a credencial "Instagram Graph" no n8n; permitir acesso às mensagens no app do Instagram (`docs/IMPLANTACAO.md` §2).
- Decidir sobre publicar o app da Meta (modo Live / App Review), se os eventos de seguidores comuns não chegarem em modo desenvolvimento.
- Pôr o link `https://grupodeachados.tech/juliaepietro?o=bio` na bio (o texto da bio fica como está).
- Criar ID de rastreamento da Amazon e etiqueta do ML só do Instagram (`docs/RASTREAMENTO.md`).
- Aprovar a semana 1 de conteúdo e as personalidades do casal.
- Renovar o token do Instagram a cada ~50 dias.

## Próximos passos (Claude)
1. Depois do 1º lote de rascunhos de resposta, ajustar o prompt com as correções do Victor.
2. Semana 2 de conteúdo com base nos números do painel.
