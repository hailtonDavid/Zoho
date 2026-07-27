from app.services.intelligence import normalize_name

def test_normalize_name():
    assert normalize_name("Empresa Ágil Ltda.") == "EMPRESA AGIL"

def test_normalize_name_epp():
    assert normalize_name("Loja Digital EPP") == "LOJA DIGITAL"
