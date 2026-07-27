from app.services import email_tools


def test_confidence_is_never_absolute(monkeypatch):
    monkeypatch.setattr(email_tools, "mx_valid", lambda domain: True)
    result = email_tools.inspect_email(
        "contato@empresa.com.br",
        source_type="SITE_CORPORATIVO",
        official_domain="empresa.com.br",
    )
    assert result["syntax_valid"] is True
    assert result["mx_valid"] is True
    assert result["generic_role"] is True
    assert result["same_official_domain"] is True
    assert result["confidence"] == 85


def test_personal_provider_has_lower_confidence(monkeypatch):
    monkeypatch.setattr(email_tools, "mx_valid", lambda domain: True)
    result = email_tools.inspect_email(
        "pessoa@gmail.com",
        source_type="SITE_CORPORATIVO",
        official_domain="empresa.com.br",
    )
    assert result["consumer_provider"] is True
    assert result["confidence"] < 75
