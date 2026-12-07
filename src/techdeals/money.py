def format_brl(cents: int) -> str:
    """Formata centavos como Real brasileiro: 1149999 -> 'R$ 11.499,99'."""
    reais, centavos = divmod(cents, 100)
    milhares = f"{reais:,}".replace(",", ".")
    return f"R$ {milhares},{centavos:02d}"
