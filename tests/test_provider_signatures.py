from app.collectors.dns_intelligence import provider_hint

def test_sendgrid():
    assert provider_hint("include:sendgrid.net") == "SendGrid"

def test_amazon_ses():
    assert provider_hint("feedback-smtp.us-east-1.amazonses.com") == "Amazon SES"

def test_zeptomail():
    assert provider_hint("bounce.zeptomail.com") == "ZeptoMail"

def test_google():
    assert provider_hint("aspmx.l.google.com") == "Google Workspace"
