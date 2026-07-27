from app.services.cnpj import validate_cnpj, normalize_cnpj

def test_numeric():
    assert validate_cnpj("18.400.455/0001-60")

def test_alphanumeric():
    assert validate_cnpj("LA.MZ1.W26/0001-71")

def test_invalid():
    assert not validate_cnpj("11.111.111/1111-11")

def test_normalize():
    assert normalize_cnpj("LA.MZ1.W26/0001-71") == "LAMZ1W26000171"
