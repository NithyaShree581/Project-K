from app.redaction import redact_secrets

def test_redacts_credentials_and_tokens():
    text = "Authorization: Bearer abcdefghijkl password=hunter2 AKIA1234567890ABCDEF ghp_abcdefghijklmnopqrstuvwxyz123456"
    result = redact_secrets(text)
    assert "hunter2" not in result
    assert "AKIA1234567890ABCDEF" not in result
    assert "ghp_abcdefghijklmnopqrstuvwxyz123456" not in result
    assert "Bearer abcdefghijkl" not in result

def test_redacts_private_key_block():
    result = redact_secrets("-----BEGIN PRIVATE KEY-----\nsecretdata\n-----END PRIVATE KEY-----")
    assert "secretdata" not in result
