"""JWT and password hashing. No network, no Firestore."""

import base64
import json

import pytest

from backend.users import passwords, tokens

SECRET = "s" * 40


def test_token_round_trip():
    claims = tokens.verify(tokens.issue("u1", SECRET, 60), SECRET)
    assert claims["sub"] == "u1"


def test_expired_token_rejected():
    token = tokens.issue("u1", SECRET, 60, now=1000)
    with pytest.raises(tokens.InvalidToken, match="expired"):
        tokens.verify(token, SECRET, now=1061)


def test_wrong_secret_rejected():
    with pytest.raises(tokens.InvalidToken, match="signature"):
        tokens.verify(tokens.issue("u1", SECRET, 60), "other" * 10)


def _b64(obj) -> str:
    return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()


def test_tampered_claims_rejected():
    header, _, sig = tokens.issue("u1", SECRET, 60).split(".")
    forged = _b64({"sub": "someone-else", "iat": 0, "exp": 9_999_999_999})
    with pytest.raises(tokens.InvalidToken, match="signature"):
        tokens.verify(f"{header}.{forged}.{sig}", SECRET)


def test_alg_none_rejected():
    token = f"{_b64({'alg': 'none'})}.{_b64({'sub': 'u1', 'exp': 9_999_999_999})}."
    with pytest.raises(tokens.InvalidToken, match="algorithm"):
        tokens.verify(token, SECRET)


@pytest.mark.parametrize("junk", ["", "a.b", "a.b.c.d", "!!!.###.$$$"])
def test_malformed_tokens_rejected(junk):
    with pytest.raises(tokens.InvalidToken):
        tokens.verify(junk, SECRET)


def test_password_hash_and_verify():
    stored = passwords.hash_password("correct horse")
    assert stored.startswith("scrypt$16384$8$1$")
    assert passwords.verify_password("correct horse", stored)
    assert not passwords.verify_password("wrong horse", stored)
    assert stored != passwords.hash_password("correct horse")  # random salt


@pytest.mark.parametrize("stored", ["", "plain", "bcrypt$1$2$3$4$5", "scrypt$x$8$1$AAAA$AAAA"])
def test_bad_stored_hash_is_false_not_crash(stored):
    assert not passwords.verify_password("anything", stored)
