# tek-deals

Bot que posta promoções de tecnologia da KaBuM! automaticamente no Discord e, se quiser, num canal do Telegram.

## Como usar

1. Crie um bot no [Discord Developer Portal](https://discord.com/developers/applications) e convide para o seu servidor (escopos `bot` e `applications.commands`; permissões Ver canais, Enviar mensagens, Inserir links e Gerenciar cargos).
2. Copie `.env.example` para `.env` e coloque o token do bot.
3. Instale e rode:

```powershell
pip install -e .
python -m techdeals
```

Para o Telegram, preencha também `TELEGRAM_BOT_TOKEN` (do @BotFather) e `TELEGRAM_CHAT_ID` (ex.: `@meucanal`) no `.env`. O bot precisa ser administrador do canal.

## Comandos

- `/canal` — escolhe o canal das promoções
- `/desconto-minimo` — define o desconto mínimo
- `/status` — mostra o status do bot
- `/alerta criar|remover|lista` — cria cargos que são marcados quando entra promoção de uma categoria (ex.: Placas de vídeo)
- `/seguir` e `/parar` — cada membro escolhe de quais categorias quer ser avisado
