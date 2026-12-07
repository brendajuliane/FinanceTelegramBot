from datetime import date

import pytest

from models import (
    FIELDS_BY_TIPO,
    expand_parcelas,
    fields_for,
    missing_fields,
    normalize_record,
    parse_parcelas,
    primeira_parcela,
    set_field,
)


def credito(valor=300, parcelas=3, descricao="Calça jeans"):
    return {
        "tipo": "saida", "descricao": descricao, "data": "2026-11-01",
        "valor": valor, "categoria": "Outro", "pagamento": "Crédito",
        "fonte": None, "parcelas": parcelas,
    }


def test_primeira_parcela_dia_14_e_mes_atual():
    assert primeira_parcela(date(2026, 12, 14)) == date(2026, 12, 18)


def test_primeira_parcela_dia_15_e_mes_seguinte():
    assert primeira_parcela(date(2026, 12, 15)) == date(2027, 1, 18)
    assert primeira_parcela(date(2026, 12, 6)) == date(2026, 12, 18)


def test_expand_exemplo_do_usuario():
    rows = expand_parcelas(credito(), hoje=date(2026, 12, 6))
    assert [r["descricao"] for r in rows] == [
        "Calça jeans (parcela 1)", "Calça jeans (parcela 2)", "Calça jeans (parcela 3)"
    ]
    assert [r["data"] for r in rows] == ["2026-12-18", "2027-01-18", "2027-02-18"]
    assert [r["valor"] for r in rows] == [100.0, 100.0, 100.0]


def test_expand_virada_de_ano():
    rows = expand_parcelas(credito(parcelas=3), hoje=date(2026, 12, 20))
    assert [r["data"] for r in rows] == ["2027-01-18", "2027-02-18", "2027-03-18"]
    rows = expand_parcelas(credito(valor=1300, parcelas=13), hoje=date(2026, 12, 20))
    assert rows[-1]["data"] == "2028-01-18"


def test_expand_centavos_ultima_absorve():
    rows = expand_parcelas(credito(valor=100), hoje=date(2026, 12, 6))
    assert [r["valor"] for r in rows] == [33.33, 33.33, 33.34]
    assert round(sum(r["valor"] for r in rows), 2) == 100


@pytest.mark.parametrize("p", [None, 1])
def test_expand_credito_sem_parcelas_e_1x(p):
    rows = expand_parcelas(credito(parcelas=p), hoje=date(2026, 12, 6))
    assert len(rows) == 1
    assert rows[0]["data"] == "2026-12-18"
    assert rows[0]["descricao"] == "Calça jeans"


def test_expand_nao_credito_inalterado():
    deb = credito()
    deb["pagamento"] = "Débito"
    assert expand_parcelas(deb, hoje=date(2026, 12, 6)) == [deb]
    ent = {"tipo": "entrada", "descricao": "Salário", "data": "2026-12-01",
           "valor": 10, "fonte": "Salário", "parcelas": 3}
    assert expand_parcelas(ent, hoje=date(2026, 12, 6)) == [ent]


@pytest.mark.parametrize("v,exp", [
    ("3x", 3), ("3 vezes", 3), (3.0, 3), ("12", 12), (0, None), (25, None),
    ("abc", None), (None, None), (3.5, None),
])
def test_parse_parcelas(v, exp):
    assert parse_parcelas(v) == exp


def test_set_field_parcelas_valida_faixa():
    r = credito()
    assert set_field(r, "parcelas", "5") and r["parcelas"] == 5
    assert not set_field(r, "parcelas", "0")
    assert not set_field(r, "parcelas", "25")


def test_missing_fields_centavos_insuficientes():
    assert "Parcelas" in missing_fields(credito(valor=0.02, parcelas=3))
    assert "Parcelas" not in missing_fields(credito(valor=0.03, parcelas=3))


def test_fields_for_credito_sem_data():
    f = fields_for(credito())
    assert "data" not in f and "parcelas" in f
    deb = credito()
    deb["pagamento"] = "Débito"
    assert fields_for(deb) == FIELDS_BY_TIPO["saida"]


def test_normalize_record_extrai_parcelas():
    r = normalize_record({"tipo": "saida", "descricao": "x", "valor": 10,
                          "pagamento": "crédito", "parcelas": "3x"})
    assert r["parcelas"] == 3
