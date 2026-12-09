import pytest

from techdeals.affiliate import affiliate_url
from techdeals.categories import is_tech


@pytest.mark.parametrize(
    "cat",
    [
        "Hardware/Placas-mãe",
        "Periféricos/Mouse",
        "Computadores/Notebooks",
        "Celular & Smartphone/Smartphones",
        "Áudio/Fones",
        "Games/Playstation",
        "PERIFERICOS/Teclado",
        "Tablets, iPads e E-readers/iPad",
        "Espaço Gamer/Cadeiras",
    ],
)
def test_tech(cat):
    assert is_tech(cat)


@pytest.mark.parametrize(
    "cat",
    [
        "Eletroportáteis/Air Fryer",
        "Ar e Ventilação/Ventiladores",
        "Roupas e Acessórios/Camisetas",
        "Gift Card/Steam",
        "",
        "Hardwarezinho/X",
    ],
)
def test_not_tech(cat):
    assert not is_tech(cat)


def test_affiliate_is_passthrough_in_v1():
    url = "https://www.kabum.com.br/produto/1/x"
    assert affiliate_url(url) == url


from techdeals.categories import CATEGORY_GROUPS, category_group


@pytest.mark.parametrize(
    "category,group",
    [
        ("Hardware/Placa de vídeo (VGA)/Placa de Vídeo NVIDIA", "gpu"),
        ("Hardware/Processadores/Processador AMD", "cpu"),
        ("Hardware/Placas-mãe/Placa-Mãe AMD", "placa-mae"),
        ("Hardware/Memória RAM/DDR5", "memoria"),
        ("Hardware/SSD/SSD M.2", "armazenamento"),
        ("Hardware/Disco Rígido (HD)", "armazenamento"),
        ("Hardware/Coolers/Water Cooler", "hardware"),
        ("Computadores/Notebooks/Notebook Gamer", "notebook"),
        ("Computadores/Monitores/Monitor Gamer", "monitor"),
        ("Computadores/Softwares", None),
        ("Celular & Smartphone/Smartphones", "celular"),
        ("Periféricos/Mouse Gamer", "perifericos"),
        ("Games/Playstation", "games"),
        ("Áudio/Caixa de Som", "audio"),
        ("TV/Streaming", "tv"),
        ("Espaço Gamer/Cadeiras Gamer", "espaco-gamer"),
        ("Eletroportáteis/Air Fryer", None),
    ],
)
def test_category_group(category, group):
    assert category_group(category) == group


def test_groups_have_unique_keys_and_fit_discord_choices():
    keys = [key for key, _ in CATEGORY_GROUPS]
    assert len(keys) == len(set(keys)) <= 25
