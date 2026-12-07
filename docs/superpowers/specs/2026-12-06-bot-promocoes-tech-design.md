# Bot de promoções de tecnologia — Design

Status: **rascunho, aguardando aprovação**
Data: 2026-12-06

## Intenção e o porquê

Um servidor **público** no Discord que recebe, de forma automática, promoções de
produtos de tecnologia. É o primeiro passo de um projeto maior:

1. **Agora:** Discord, promoções chegando sozinhas.
2. **Depois:** os mesmos posts em grupos de **Telegram** e **WhatsApp**.
3. **Depois:** links de **afiliado** para gerar receita.

Por isso o projeto não é "um bot de Discord", e sim um **sistema de promoções**
em que o Discord é o primeiro destino.

## Objetivos (v1)

- Coletar ofertas de tecnologia automaticamente de lojas brasileiras.
- Publicar só ofertas relevantes (desconto mínimo configurável, padrão 20%).
- Nunca repetir a mesma oferta, a menos que o preço caia de novo.
- Guardar histórico de preços para, com o tempo, marcar "menor preço em 30 dias"
  e desconfiar de descontos inflados.
- Post bonito: foto, nome, preço antigo → novo, % de desconto, loja, botão
  "Ver oferta".
- Comandos de admin: `/canal`, `/desconto-minimo`, `/status`.

## Fora do escopo (v1)

- Telegram, WhatsApp.
- Links de afiliado (o passo existe, mas não altera o link).
- Postagem manual de ofertas (`/oferta`).
- Painel web.

## Anti-objetivos (seria um fracasso mesmo funcionando)

- Canal lotado de "promoções" falsas ou repetidas — o servidor perde credibilidade.
- Arquitetura presa ao Discord, que obrigue reescrever tudo para Telegram/WhatsApp.
- Coleta agressiva que faça as lojas bloquearem o bot.

## Restrições

- As lojas podem bloquear robôs; a coleta precisa ser educada (intervalos,
  poucas requisições, cabeçalhos normais) e tolerante a falhas.
- O token do bot nunca vai para o git (`.env`, ignorado).
- Precisa rodar no PC do dono para testes e numa VPS depois.

## Abordagens consideradas

| Abordagem | Prós | Contras | Decisão |
|---|---|---|---|
| A. Reaproveitar agregadores (Pelando, Promobit) | Muito volume, pouco esforço | Risco com termos de uso; quebra quando o site muda; difícil trocar link por afiliado; servidor vira espelho | Descartada |
| **B. Monitorar lojas direto** | Ofertas próprias, link original da loja (pronto para afiliado), histórico de preço real | Mais trabalho; cada loja é um coletor | **Escolhida** |
| C. B + comando manual | Curadoria humana | Não é o foco agora ("no começo chegará sozinha") | Para depois |

Stack: **Python + discord.py** escolhida sobre Node/discord.js (Python é mais
forte em coleta de dados; nenhuma vantagem do Node para o Discord) e sobre
webhook/n8n (sem comandos nem filtros). Ponto de atenção registrado: o
ecossistema de WhatsApp não oficial é mais forte em Node — decidir quando chegar
essa fase (pode ser um serviço separado).

## Arquitetura

```
Coletores (lojas) → Oferta padronizada → Banco (SQLite) → Afiliador → Publicadores
                                                         (passthrough) ├─ Discord (v1)
                                                                       ├─ Telegram (futuro)
                                                                       └─ WhatsApp (futuro)
```

- **Coletor**: uma classe por loja; devolve uma lista de `Oferta`
  (loja, id do produto, título, URL, imagem, preço atual, preço anterior,
  categoria). Falha de uma loja não derruba as outras.
- **Banco (SQLite)**: produtos, histórico de preços, ofertas já publicadas
  (por destino), configuração por servidor (canal, desconto mínimo).
- **Filtro**: desconto ≥ mínimo; não publicado antes, ou preço menor que o da
  última publicação; com histórico suficiente, marca "menor preço em 30 dias".
- **Afiliador**: `transformar(url) -> url`. Na v1 devolve a mesma URL.
- **Publicador**: interface comum (`publicar(oferta)`); v1 só Discord (embed +
  botão de link).
- **Agendador**: roda a coleta a cada 15 minutos (configurável).

## Lojas iniciais

Candidatas: **Kabum** e **Mercado Livre**. Antes de implementar, verificar quais
permitem coleta estável sem bloqueio e qual é a forma mais estável (API pública,
endpoint JSON do site ou HTML). Amazon, Pichau e Terabyte costumam bloquear
robôs — ficam para depois.

Categorias: hardware, periféricos, notebooks, celulares, monitores.

## Execução

- Configuração por `.env` (token do bot, intervalo, etc.), com `.env.example`
  versionado.
- `Dockerfile` para subir numa VPS depois.
- Testes automatizados para o filtro, a deduplicação e o parsing dos coletores
  (com respostas de exemplo salvas, sem depender da internet).

## Decisões deixadas para quem implementar

- Bibliotecas exatas (ex.: `httpx`, `aiosqlite`, `discord.ext.tasks` vs.
  APScheduler).
- Layout exato do embed e cores.
- Estratégia de coleta por loja, conforme a verificação acima.
