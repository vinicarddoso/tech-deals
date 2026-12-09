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


# Grupos para alertas por cargo no Discord: (chave, nome mostrado).
CATEGORY_GROUPS: tuple[tuple[str, str], ...] = (
    ("gpu", "Placas de vídeo"),
    ("cpu", "Processadores"),
    ("placa-mae", "Placas-mãe"),
    ("memoria", "Memória RAM"),
    ("armazenamento", "SSD e HD"),
    ("hardware", "Outros de hardware"),
    ("notebook", "Notebooks"),
    ("monitor", "Monitores"),
    ("celular", "Celulares"),
    ("perifericos", "Periféricos"),
    ("games", "Games e consoles"),
    ("audio", "Áudio"),
    ("tv", "TVs"),
    ("espaco-gamer", "Cadeiras e mesas gamer"),
)
GROUP_LABELS = dict(CATEGORY_GROUPS)

_HARDWARE_SUBGROUPS = (
    ("placa de video", "gpu"),
    ("processador", "cpu"),
    ("placas-mae", "placa-mae"),
    ("placa-mae", "placa-mae"),
    ("memoria", "memoria"),
    ("ssd", "armazenamento"),
    ("disco rigido", "armazenamento"),
    ("hd", "armazenamento"),
)
_DEPARTMENT_GROUPS = {
    "celular & smartphone": "celular",
    "perifericos": "perifericos",
    "games": "games",
    "audio": "audio",
    "tv": "tv",
    "espaco gamer": "espaco-gamer",
}


def category_group(category: str) -> str | None:
    """Grupo de alerta de uma categoria da loja, ou None se não houver."""
    parts = [_normalize(p) for p in category.split("/")]
    department = parts[0]
    sub = parts[1] if len(parts) > 1 else ""
    if sub.startswith("monitor"):
        return "monitor"
    if department == "hardware":
        for prefix, group in _HARDWARE_SUBGROUPS:
            if sub.startswith(prefix):
                return group
        return "hardware"
    if department == "computadores" and sub.startswith("notebook"):
        return "notebook"
    return _DEPARTMENT_GROUPS.get(department)
