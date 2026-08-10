from app.security import hash_password, token_fingerprint, verify_password


def test_hash_round_trip():
    stored = hash_password("correct-horse-battery")
    assert verify_password("correct-horse-battery", stored)
    assert not verify_password("wrong-password", stored)


def test_hash_is_salted():
    assert hash_password("same-input") != hash_password("same-input")


def test_password_is_not_recoverable_from_hash():
    assert "correct-horse-battery" not in hash_password("correct-horse-battery")


def test_malformed_hashes_are_rejected():
    for stored in ["", "locked", "scrypt$bad", "bcrypt$1$2$3$aa$bb", "scrypt$x$y$z$aa$bb"]:
        assert not verify_password("anything", stored)


def test_fingerprint_is_stable_and_hides_the_token():
    token = "session-token-value"
    assert token_fingerprint(token) == token_fingerprint(token)
    assert token not in token_fingerprint(token)
