# Bot de promoções de tecnologia — Design

Status: **aprovado em 2026-12-07**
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

Candidatas: **Kabum** e **Mercado Livre**. Amazon, Pichau e Terabyte costumam
bloquear robôs — ficam para depois.

### Resultado do teste das lojas (2026-12-07)

**Kabum — funciona.**
- A página `https://www.kabum.com.br/ofertas/ofertaskabum?pagina=N` traz os
  dados das ofertas em JSON dentro do HTML (`<script id="__NEXT_DATA__">`,
  em `props.pageProps.dataOfferServer`). Sem bloqueio; o `robots.txt` não proíbe
  `/ofertas`.
- ~2.300 ofertas em ~39 páginas de 60 itens. Cada item tem: código, nome,
  `friendlyName` (para montar o link `https://www.kabum.com.br/produto/{code}/{friendlyName}`),
  categoria (ex.: `Hardware/...`, `Periféricos/...`), fabricante, imagem,
  `oldPrice`, `price`, `priceWithDiscount` (à vista/PIX), `offerDiscount` (%),
  estoque (`quantity`), avaliação e datas de início/fim da oferta.
- Armadilha: no catálogo comum (API `servicespub.../catalog/v2`), **todo produto
  mostra ~10% de "desconto"** — é só o desconto do PIX, não é promoção. Por isso
  a fonte é a página de ofertas, e o histórico de preço próprio é que confirma se
  a queda é real.
- O filtro de tecnologia é feito pela categoria (departamentos como Hardware,
  Periféricos, Computadores, Celular & Smartphone, Espaço Gamer, Games, Áudio,
  TV, Tablets, Conectividade...). Ficam de fora Eletroportáteis, Ar e Ventilação,
  Roupas, Gift Card etc.
- Coleta educada: varrer as páginas com pausa entre requisições; ~39 requisições
  por rodada.

**Mercado Livre — bloqueado sem credenciais.**
- API pública de busca (`/sites/MLB/search`): **403**.
- Destaques (`/highlights/...`): **401**, exige token.
- Página `/ofertas`: redireciona para verificação anti-robô, e o `robots.txt`
  proíbe `/ofertas?`.
- Caminho possível: criar um app no portal de desenvolvedores do Mercado Livre e
  usar a API oficial com token. Ainda não foi testado se a busca/ofertas ficam
  acessíveis com token.

**Decisão (confirmada em 2026-12-07):** a v1 começa **só com a Kabum**.

Semântica dos preços na página de ofertas (verificado em 120 itens): `price` =
`oldPrice` = preço normal (cartão/parcelado); `priceWithDiscount` = preço à vista
no PIX; `offerDiscount` = % da oferta informado pela Kabum (ex.: 13%), que **não**
inclui o desconto do PIX. O filtro de desconto mínimo usa `offerDiscount`. Link
do produto: `https://www.kabum.com.br/produto/{code}/{friendlyName}` (testado, 200). O Mercado Livre entra depois, pela
API oficial, quando houver um app de desenvolvedor criado pelo dono do projeto.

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
