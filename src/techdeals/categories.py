import unicodedata

_DEPARTMENTS = (
    "Hardware",
    "Periféricos",
    "Computadores",
    "Celular & Smartphone",
    "Espaço Gamer",
    "Games",
    "Áudio",
    "TV",
    "Tablets, iPads e E-readers",
    "Conectividade",
    "Câmeras e Drones",
    "Projetores",
    "Casa Inteligente",
)


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold().strip()


TECH_DEPARTMENTS = frozenset(_normalize(d) for d in _DEPARTMENTS)


def is_tech(category: str) -> bool:
    """True se o departamento (parte antes da primeira '/') é de tecnologia."""
    return _normalize(category.split("/", 1)[0]) in TECH_DEPARTMENTS
