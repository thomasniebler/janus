"""The one-time login code: the numbers, enrolment, the second step at sign-in, recovery, switching off."""

import time

import pytest
from typer.testing import CliRunner

from janus import cli, database, models, security
from janus.security import security_service
from janus.services import auth_service, login_codes, totp
from janus.services.user_deletion import delete_user

PASSWORD = "a-long-password-1234"
RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # "12345678901234567890" in Base32 (RFC 6238, appendix B)


@pytest.fixture
def owner(db):
    """A user with a password and no session yet."""
    auth_service.reset_runtime_state()
    user = models.User(username="owner", hashed_password=security_service.get_password_hash(PASSWORD))
    db.add(user)
    db.commit()
    return user


def _enrol(db, user) -> tuple[str, list[str]]:
    secret = login_codes.start(db, user).secret
    recovery = login_codes.confirm(db, user, totp.code_for(secret, totp.step_at(time.time())))
    assert recovery is not None
    return secret, recovery


def _fresh_code(db, user, secret: str) -> str:
    """A code the server has not taken yet: the step after the last accepted one, still inside the window."""
    last = db.query(models.LoginCode).filter_by(user_id=user.id).one().last_step
    return totp.code_for(secret, max(totp.step_at(time.time()), last + 1))


def _login(client, **more):
    response = client.post("/api/auth/login", json={"username": "owner", "password": PASSWORD, **more})
    if response.status_code == 200:
        client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    return response


@pytest.mark.parametrize(
    ("at", "code"),
    [(59, "94287082"), (1111111109, "07081804"), (1234567890, "89005924"), (20000000000, "65353130")],
)
def test_codes_match_the_rfc_6238_test_vectors(at, code):
    """The published SHA-1 vectors, eight digits."""
    assert totp.code_for(RFC_SECRET, totp.step_at(at), digits=8) == code


def test_a_code_fits_one_step_back_and_ahead_and_never_twice():
    """Clocks drift by a step; a code that was taken is not taken again."""
    now = 1_800_000_000.0
    step = totp.step_at(now)
    for near in (step - 1, step, step + 1):
        assert totp.matching_step(RFC_SECRET, totp.code_for(RFC_SECRET, near), now) == near
    assert totp.matching_step(RFC_SECRET, totp.code_for(RFC_SECRET, step - 2), now) is None
    assert totp.matching_step(RFC_SECRET, totp.code_for(RFC_SECRET, step), now, after_step=step) is None
    assert totp.matching_step(RFC_SECRET, "abcdef", now) is None


def test_the_address_for_the_app_names_janus_and_the_account():
    """What the QR code and the link carry."""
    assert totp.provisioning_uri("ABC", "the owner") == "otpauth://totp/Janus%3Athe%20owner?secret=ABC&issuer=Janus"


def test_nothing_changes_at_sign_in_until_the_first_code_confirmed_the_setup(client, db, owner):
    """A started setup locks nobody out; a wrong first code switches nothing on."""
    secret = login_codes.start(db, owner).secret

    assert db.query(models.LoginCode).one().secret != secret  # encrypted at rest
    assert login_codes.confirm(db, owner, "000000", now=0) is None
    assert login_codes.is_on(db, owner.id) is False
    assert _login(client).status_code == 200


def test_sign_in_asks_for_the_code_after_the_password_and_takes_each_code_once(client, db, owner):
    """Password alone is not enough; the enrolment code itself cannot be replayed."""
    secret, _ = _enrol(db, owner)
    used = totp.code_for(secret, db.query(models.LoginCode).one().last_step)

    asked = _login(client)
    assert (asked.status_code, asked.json()["detail"]) == (401, "login_code_required")
    assert "access_token" not in client.cookies
    assert _login(client, code=used).status_code == 401
    assert _login(client, code="12345").status_code == 401

    fine = _login(client, code=_fresh_code(db, owner, secret))
    assert fine.status_code == 200
    assert client.get("/api/auth/me").json()["username"] == "owner"


def test_a_wrong_password_never_says_whether_a_code_is_set_up(client, db, owner):
    """The code step is only reached with the right password."""
    _enrol(db, owner)

    wrong = client.post("/api/auth/login", json={"username": "owner", "password": "not-it", "code": "123456"})

    assert (wrong.status_code, wrong.json()["detail"]) == (401, "Incorrect username or password")


def test_a_recovery_code_signs_in_once(client, db, owner):
    """For a lost phone: each of the eight works one time, written with or without the dash."""
    _, recovery = _enrol(db, owner)
    assert len(recovery) == len(set(recovery)) == login_codes.RECOVERY_CODES

    assert _login(client, code=recovery[0].upper()).status_code == 200
    client.cookies.clear()
    assert _login(client, code=recovery[0]).status_code == 401
    assert _login(client, code=recovery[1].replace("-", "")).status_code == 200
    assert login_codes.recovery_codes_left(db, owner.id) == login_codes.RECOVERY_CODES - 2


def test_wrong_codes_are_throttled_like_wrong_passwords(client, db, owner):
    """Six digits must not be guessable by trying."""
    _enrol(db, owner)

    answers = [_login(client, code="000000").status_code for _ in range(12)]

    assert 429 in answers
    assert set(answers) <= {401, 429}


def test_setting_up_takes_the_password_and_shows_the_recovery_codes_once(client, db, owner):
    """The routes behind the settings card."""
    assert _login(client).status_code == 200
    assert client.get("/api/auth/login-code").json() == {"enabled": False, "recovery_codes_left": 0}
    assert client.post("/api/auth/login-code/start", json={"password": "not-it"}).status_code == 403
    assert client.post("/api/auth/login-code/confirm", json={"code": "123456"}).status_code == 409

    started = client.post("/api/auth/login-code/start", json={"password": PASSWORD}).json()
    assert started["uri"].startswith("otpauth://totp/Janus%3Aowner?secret=" + started["secret"])
    assert client.post("/api/auth/login-code/confirm", json={"code": "000000"}).status_code == 400

    code = totp.code_for(started["secret"], totp.step_at(time.time()))
    confirmed = client.post("/api/auth/login-code/confirm", json={"code": code})
    assert len(confirmed.json()["recovery_codes"]) == login_codes.RECOVERY_CODES
    assert client.get("/api/auth/login-code").json() == {"enabled": True, "recovery_codes_left": 8}
    assert client.post("/api/auth/login-code/start", json={"password": PASSWORD}).status_code == 409


def test_switching_off_takes_the_password_and_a_code(client, db, owner):
    """A stolen session alone cannot remove the second step."""
    secret, recovery = _enrol(db, owner)
    assert _login(client, code=recovery[0]).status_code == 200

    off = "/api/auth/login-code/off"
    assert client.post(off, json={"password": "not-it", "code": recovery[1]}).status_code == 403
    assert client.post(off, json={"password": PASSWORD, "code": "000000"}).status_code == 401
    assert login_codes.is_on(db, owner.id) is True

    done = client.post(off, json={"password": PASSWORD, "code": _fresh_code(db, owner, secret)})
    assert done.json() == {"enabled": False, "recovery_codes_left": 0}
    client.cookies.clear()
    assert _login(client).status_code == 200


def test_the_command_line_switches_a_lost_code_off(db, owner, monkeypatch, testing_session_local):
    """Recovery when the phone and the recovery codes are gone: whoever reaches the server resets it."""
    _enrol(db, owner)
    monkeypatch.setattr(database, "SessionLocal", testing_session_local)
    monkeypatch.setattr(database, "ensure_schema_up_to_date", lambda database_url=None: None)
    runner = CliRunner()

    done = runner.invoke(cli.app, ["user", "reset-login-code", "owner"])
    again = runner.invoke(cli.app, ["user", "reset-login-code", "owner"])
    nobody = runner.invoke(cli.app, ["user", "reset-login-code", "stranger"])

    assert "switched off" in done.output
    assert "had no login code" in again.output
    assert nobody.exit_code == 1
    db.expire_all()
    assert login_codes.is_on(db, owner.id) is False


def test_a_deleted_user_leaves_no_code_for_whoever_gets_the_id_next(db, owner):
    """SQLite may reuse the id; the next user must not inherit a second step."""
    _enrol(db, owner)

    delete_user(db, owner)

    assert db.query(models.LoginCode).count() == 0
