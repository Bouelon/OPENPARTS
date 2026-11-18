"""Jetons, empreintes, PKCE et données signées."""

from __future__ import annotations

from openparts.auth.tokens import new_code, new_token, pkce_challenge, sign, token_hash, unsign

KEY = "k" * 32


def test_jetons_et_empreintes() -> None:
    first, second = new_token(), new_token()
    assert first != second
    assert len(first) >= 40
    assert token_hash(first) == token_hash(first)
    assert len(token_hash(first)) == 64
    assert first not in token_hash(first)


def test_code_de_tag_lisible() -> None:
    code = new_code()
    assert len(code) == 12
    assert set(code) <= set("abcdefghjkmnpqrstuvwxyz23456789")


def test_defi_pkce_rfc7636() -> None:
    # Exemple de l'annexe B de la RFC 7636.
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert pkce_challenge(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_donnees_signees() -> None:
    value = sign({"state": "abc", "next": "/p/x"}, KEY, ttl_s=60, now=1000)
    assert unsign(value, KEY, now=1030) == {"state": "abc", "next": "/p/x"}
    assert unsign(value, KEY, now=1061) is None  # expirées
    assert unsign(value, "autre" * 8, now=1030) is None  # autre clé
    body, mac = value.split(".")
    assert unsign(f"{body}x.{mac}", KEY, now=1030) is None  # altérées
    assert unsign("n'importe quoi", KEY) is None
    assert unsign("", KEY) is None
