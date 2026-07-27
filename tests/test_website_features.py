from app.collectors.website import FEATURE_PATTERNS
import re

def detects(code, text):
    _, patterns = FEATURE_PATTERNS[code]
    return any(re.search(pattern, text, re.I) for pattern in patterns)

def test_password_reset():
    assert detects("PASSWORD_RESET", "Esqueci minha senha")

def test_two_factor():
    assert detects("TWO_FACTOR", "Ative a autenticação em dois fatores")

def test_order_confirmation():
    assert detects("ORDER_CONFIRMATION", "Você receberá a confirmação de pedido")
