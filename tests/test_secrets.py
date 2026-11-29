"""Secrets: encryption at rest, masking, never leaking the full value."""
from app.security import decrypt_value, encrypt_value, mask_value


def test_encrypt_decrypt_roundtrip():
    enc = encrypt_value("my-secret-value-123")
    assert enc != "my-secret-value-123"
    assert decrypt_value(enc) == "my-secret-value-123"


def test_mask_long_value():
    masked = mask_value("https://example.com/api-key-abcdef")
    assert "abcdef" not in masked
    assert "api-key" not in masked
    assert masked.startswith("ht")
    assert masked.endswith("ef")
    assert "•" in masked


def test_mask_short_value():
    assert mask_value("abc") == "•••"
    assert "abc" not in mask_value("abc")


def test_masked_value_in_api_never_contains_full_value(client, session, admin_headers, operator_headers):
    resp = client.post("/api/projects/opsbridge/config",
                       json={"key": "MY_TOKEN", "value": "super-secret-token-xyz"},
                       headers=admin_headers)
    assert resp.status_code == 201, resp.text
    assert "super-secret-token-xyz" not in resp.text
    resp = client.get("/api/projects/opsbridge/config", headers=operator_headers)
    assert resp.status_code == 200
    assert "super-secret-token-xyz" not in resp.text
    assert resp.json()[0]["masked_value"].startswith("su")
