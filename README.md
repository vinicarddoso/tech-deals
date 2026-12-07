# tek-deals

Bot do Discord que encontra **promoções de tecnologia** sozinho e publica no canal
do seu servidor.

- A cada 15 minutos lê as ofertas da **KaBuM!** e fica só com as de tecnologia
  (hardware, periféricos, computadores, celulares, games, áudio, TV...).
- Publica só o que tem **desconto mínimo** (padrão 20%, ajustável por servidor).
- **Não repete** promoções: um produto só volta a ser postado se o preço cair.
- Guarda o **histórico de preços**: depois de ~7 dias de histórico, marca
  "🔥 Menor preço em 30 dias" e ignora "descontos" que não são reais (preço acima
  do menor preço recente).
- No máximo 10 posts por canal a cada rodada, começando pelos maiores descontos.

Telegram, WhatsApp e links de afiliado vêm nas próximas versões.

## 1. Criar o bot no Discord

1. Abra o [Discord Developer Portal](https://discord.com/developers/applications)
   e clique em **New Application**.
2. Em **Bot**, clique em **Reset Token** e copie o token. Guarde-o: ele é a senha
   do bot e **nunca** deve ir para o GitHub.
3. Em **OAuth2 → URL Generator**, marque os escopos `bot` e
   `applications.commands`, e as permissões **View Channels**, **Send Messages** e
   **Embed Links**. Abra a URL gerada e adicione o bot ao seu servidor.

## 2. Configurar

Copie o arquivo de exemplo e cole o token:

```powershell
Copy-Item .env.example .env
```

Abra o `.env` e preencha `DISCORD_TOKEN=`. As outras opções já têm valores
padrão explicados no próprio arquivo.

## 3. Rodar no seu computador

Precisa de Python 3.12 ou mais novo.

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\Activate.ps1
```

```powershell
pip install -e .
```

```powershell
python -m techdeals
```

## 4. Rodar com Docker (para deixar numa VPS)

```powershell
docker build -t tek-deals .
```

```powershell
docker run -d --name tek-deals --restart unless-stopped --init --env-file .env -v tek-deals-data:/app/data tek-deals
```

O volume `tek-deals-data` guarda o banco de dados (histórico de preços e
configurações). Mantenha-o entre atualizações para não perder o histórico nem
repostar ofertas. Use um volume com nome, como acima: se você montar uma pasta do
servidor (`-v ./data:/app/data`), ela precisa pertencer ao usuário 1000
(`chown 1000:1000 data`), senão o bot não consegue abrir o banco.

## 5. Comandos no Discord

Só quem tem a permissão **Gerenciar servidor** vê estes comandos. As respostas
aparecem só para quem usou o comando.

| Comando | O que faz |
|---|---|
| `/canal canal:#promocoes` | Define o canal que recebe as promoções. Sem isso, o bot não posta nada no servidor. |
| `/desconto-minimo porcentagem:30` | Muda o desconto mínimo deste servidor (1 a 90). |
| `/status` | Mostra o canal, o desconto mínimo e o resultado da última rodada, com erros se houver. |

## Desenvolvimento

```powershell
pip install -e ".[dev]"
```

```powershell
python -m pytest
```

O teste que acessa o site real da KaBuM! fica desligado por padrão:

```powershell
python -m pytest -m live
```

Design e plano: [`docs/superpowers`](docs/superpowers).
