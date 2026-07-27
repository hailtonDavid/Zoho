import re

W1 = [5,4,3,2,9,8,7,6,5,4,3,2]
W2 = [6,5,4,3,2,9,8,7,6,5,4,3,2]

def normalize_cnpj(value):
    return re.sub(r"[^0-9A-Za-z]", "", str(value or "")).upper()

def _value(char):
    return ord(char) - 48

def _digit(base, weights):
    total = sum(_value(char) * weight for char, weight in zip(base, weights))
    remainder = total % 11
    return "0" if remainder < 2 else str(11 - remainder)

def validate_cnpj(value):
    cnpj = normalize_cnpj(value)
    if len(cnpj) != 14:
        return False
    base, dv = cnpj[:12], cnpj[12:]
    if not re.fullmatch(r"[0-9A-Z]{12}", base) or not dv.isdigit():
        return False
    if len(set(cnpj)) == 1:
        return False
    first = _digit(base, W1)
    return dv == first + _digit(base + first, W2)
