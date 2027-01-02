"""The first steps after setup are offered to the setup page's admin, once."""

from thread_fixtures import user as user  # noqa: PLC0414  (fixture)

from janus.services import auth_service


def _setup_admin(db, monkeypatch):
    monkeypatch.setattr(auth_service, "needs_initial_setup", lambda db: True)
    monkeypatch.setattr(auth_service, "get_active_setup_token", lambda: "printed-token")
    return auth_service.create_initial_admin(db, "printed-token", "owner", "a-long-password-1234")


def test_the_setup_pages_admin_has_the_first_steps_ahead(db, monkeypatch):
    """Only this account is sent through the first steps."""
    assert _setup_admin(db, monkeypatch).first_run_pending is True


def test_an_admin_from_the_command_line_and_later_users_do_not(db):
    """Scripted installs and accounts an admin adds start in the chat as before."""
    admin = auth_service.bootstrap_initial_admin(db, "owner", "a-long-password-1234")
    other = auth_service.AuthService(db).create_user("second", "a-long-password-1234")

    assert admin.first_run_pending is False
    assert other.first_run_pending is False


def test_me_says_so_until_the_steps_are_done_and_done_twice_is_fine(client, db, user):
    """The flag reaches the browser with the account and is cleared for good."""
    user.first_run_pending = True
    db.commit()

    assert client.get("/api/auth/me").json()["first_run_pending"] is True

    for _ in range(2):
        done = client.post("/api/first-run/done")
        assert done.status_code == 200
        assert done.json()["first_run_pending"] is False
    assert client.get("/api/auth/me").json()["first_run_pending"] is False


def test_done_needs_a_session(client):
    """Nobody clears it from outside."""
    assert client.post("/api/first-run/done").status_code == 401
