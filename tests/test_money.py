from techdeals.money import format_brl


def test_format_brl():
    assert format_brl(12999) == "R$ 129,99"
    assert format_brl(1149999) == "R$ 11.499,99"
    assert format_brl(5) == "R$ 0,05"
    assert format_brl(100000000) == "R$ 1.000.000,00"
