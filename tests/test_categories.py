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
