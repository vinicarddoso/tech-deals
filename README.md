# tek-deals

Bot do Discord que posta promoções de tecnologia da KaBuM! automaticamente.

## Como usar

1. Crie um bot no [Discord Developer Portal](https://discord.com/developers/applications) e convide para o seu servidor (escopos `bot` e `applications.commands`).
2. Copie `.env.example` para `.env` e coloque o token do bot.
3. Instale e rode:

```powershell
pip install -e .
python -m techdeals
```

## Comandos

- `/canal` — escolhe o canal das promoções
- `/desconto-minimo` — define o desconto mínimo
- `/status` — mostra o status do bot
