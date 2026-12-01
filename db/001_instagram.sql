-- 001: Instagram @julia_epietro (mesmo banco Supabase do projeto Afiliados, schema próprio "instagram").
-- Idempotente: pode rodar de novo. Rodar a partir do repo afiliados-whatsapp:
--   python -I tools/sql.py "$(cat ../instagram_julia_e_pietro/db/001_instagram.sql)"
create schema if not exists instagram;

-- Comentários e DMs recebidos pelo webhook da Meta (workflow 40) e a resposta gerada (workflow 41).
-- Guarda só o necessário para responder e medir: id da pessoa no Instagram, @, texto e a resposta.
create table if not exists instagram.interacoes (
  id            text primary key,                 -- id do comentário ou mid da DM
  tipo          text not null check (tipo in ('comentario','dm')),
  media_id      text,                             -- post/reel do comentário
  parent_id     text,                             -- comentário respondido (se for resposta)
  autor_id      text,                             -- IGSID (DM) ou id do autor do comentário
  autor_user    text,
  texto         text,
  recebido_em   timestamptz not null default now(),
  categoria     text,                             -- pergunta_produto, elogio, duvida_grupo, reclamacao, parceria, spam, ofensa, outro
  resposta      text,
  status        text not null default 'novo'
                check (status in ('novo','processando','rascunho','respondido','ignorado','humano','falhou')),
  tentativas    int not null default 0,
  respondido_em timestamptz,
  erro          text
);
create index if not exists interacoes_status on instagram.interacoes (status, recebido_em);

-- Cliques do link da bio (site grupodeachados.tech/juliaepietro -> /ig/...): visita, grupo, TikTok, produto.
create table if not exists instagram.cliques (
  id           bigserial primary key,
  ts           timestamptz not null default now(),
  visita       text,          -- id aleatório da visita (gerado no navegador), liga "abriu o site" -> "clicou"
  tipo         text not null check (tipo in ('visita','grupo','tiktok','produto','outro')),
  alvo         text,          -- categoria (C04), produto (id), destino
  grupo_codigo text,          -- grupo escolhido no redirecionamento
  origem       text,          -- utm_source/utm_content (bio, story, reel...)
  destino      text,
  sem_vaga     boolean not null default false
);
create index if not exists cliques_ts on instagram.cliques (ts);
create index if not exists cliques_tipo_ts on instagram.cliques (tipo, ts);

-- Configurações (não secretas). Ficam em afiliados.settings para o Victor mudar num lugar só.
insert into afiliados.settings (chave, valor) values
  ('ig_respostas_modo', 'rascunho'),       -- rascunho: gera e manda no Telegram sem postar | automatico: posta | desligado
  ('ig_verify_token', ''),                 -- texto qualquer combinado no painel da Meta (verificação do webhook). Não é senha.
  ('ig_user_id', ''),                      -- id da conta @julia_epietro (preenchido pelo workflow 42 na 1ª leitura)
  ('ig_tiktok_url', 'https://www.tiktok.com/@valeoucilada'),   -- trocar quando o @ do TikTok mudar (18/12)
  ('amazon_tag_instagram', ''),            -- ID de rastreamento da Amazon só do Instagram (criar no painel Associados)
  ('ml_matt_word_instagram', ''),          -- etiqueta do Mercado Livre só do Instagram (opcional)
  ('ig_folga_grupo', '20'),                -- vagas de folga: grupo com membros >= limite - folga não recebe mais gente
  ('ig_categorias', 'C01,C03,C04,C11,C12'), -- categorias que aparecem no site da bio (só as que têm grupo aberto com vaga)
  ('ig_alerta_grupos_em', '')             -- controle interno: último aviso de "falta grupo" (evita repetir)
on conflict (chave) do nothing;
