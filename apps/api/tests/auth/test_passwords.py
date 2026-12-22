from twiggy_api.auth.passwords import hash_password, password_problems, verify_password


def test_hash_round_trip_and_wrong_password() -> None:
    h = hash_password("correct horse battery")
    assert h.startswith("$argon2id$")
    assert verify_password(h, "correct horse battery")
    assert not verify_password(h, "wrong horse battery")
    assert not verify_password("not-a-hash", "anything")


def test_policy() -> None:
    assert password_problems("short")
    assert password_problems("aaaaaaaaaaaa")
    assert password_problems("password123")
    assert password_problems("drishya-is-cool", email="drishya@example.com")
    assert password_problems("tandoori-sunset-42") == []
