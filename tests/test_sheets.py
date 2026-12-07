from sheets import _row


def test_row_saida_e_entrada():
    saida = {"tipo": "saida", "descricao": "Calça (parcela 1)", "data": "2026-12-18",
             "valor": 100.0, "categoria": "Cuidado pessoal", "pagamento": "Crédito"}
    entrada = {"tipo": "entrada", "descricao": "Salário", "data": "2026-12-05",
               "valor": 3500.0, "fonte": "Salário"}
    assert _row(saida) == ["Calça (parcela 1)", "2026-12-18", 100.0, "Cuidado pessoal", "Crédito"]
    assert _row(entrada) == ["Salário", "2026-12-05", 3500.0, "Salário"]
