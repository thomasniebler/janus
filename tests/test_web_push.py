"""Web Push: message encryption, VAPID, the endpoint fence, subscriptions and inbox notifications."""

from __future__ import annotations

import json
import os
import stat
import struct

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from janus import config, models, security
from janus.services import auth_service, push_preferences, web_push
from janus.services.push_subscription_service import (
    MAX_FAILED_CHECKS,
    MAX_SINGLE_NOTIFICATIONS,
    MAX_SUBSCRIPTIONS,
    PushSubscriptionError,
    PushSubscriptionService,
)
from janus.workers import push as push_worker

PASSWORD = "push-pass-1234"
ENDPOINT = "https://web.push.apple.com/QOabc123"


@pytest.fixture(autouse=True)
def _no_quiet_hours(monkeypatch):
    """The checks must not depend on the time of day; ``test_push_occasions.py`` covers the quiet hours."""
    monkeypatch.setattr(push_preferences, "is_quiet", lambda *_args: False)


@pytest.fixture(autouse=True)
def _fresh_vapid_key():
    """Each test's ``fernet_key_path`` is its own directory, so the cached key must not carry over."""
    web_push.reset_vapid_key_cache()
    yield
    web_push.reset_vapid_key_cache()


class Device:
    """A browser's side of a subscription: its key pair, auth secret, and RFC 8291 decryption."""

    def __init__(self) -> None:
        """Create the key pair and auth secret a browser would."""
        self.private = ec.generate_private_key(ec.SECP256R1())
        self.public = self.private.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        self.auth_secret = os.urandom(16)

    @property
    def p256dh(self) -> str:
        """The public key as a browser reports it."""
        return web_push.b64url_encode(self.public)

    @property
    def auth(self) -> str:
        """The auth secret as a browser reports it."""
        return web_push.b64url_encode(self.auth_secret)

    def decrypt(self, body: bytes) -> bytes:
        """Decrypt an ``aes128gcm`` body the way a browser does (RFC 8291)."""
        salt, (record_size, key_length) = body[:16], struct.unpack("!IB", body[16:21])
        sender_public = body[21 : 21 + key_length]
        ciphertext = body[21 + key_length :]
        assert (record_size, key_length) == (4096, 65)
        shared = self.private.exchange(
            ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), sender_public)
        )

        def hkdf(salt_: bytes, material: bytes, info: bytes, length: int) -> bytes:
            return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt_, info=info).derive(material)

        material = hkdf(self.auth_secret, shared, b"WebPush: info\x00" + self.public + sender_public, 32)
        key = hkdf(salt, material, b"Content-Encoding: aes128gcm\x00", 16)
        nonce = hkdf(salt, material, b"Content-Encoding: nonce\x00", 12)
        padded = AESGCM(key).decrypt(nonce, ciphertext, None)
        assert padded.endswith(b"\x02")  # the last-record delimiter
        return padded[:-1]


def _user(db, username="owner") -> models.User:
    user = models.User(username=username, hashed_password=security.security_service.get_password_hash(PASSWORD))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _login(client, username: str):
    response = client.post("/api/auth/login", json={"username": username, "password": PASSWORD})
    assert response.status_code == 200, response.text
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    return client


def _conversation(db, user, title="Your flight moved") -> models.Conversation:
    conversation = models.Conversation(user_id=user.id, title=title, origin="janus", unread=True)
    conversation.messages.append(models.ConversationMessage(role=models.MessageRole.ASSISTANT, content="Update?"))
    db.add(conversation)
    db.commit()
    return conversation


def _subscribe(db, user, device: Device | None = None, endpoint: str = ENDPOINT) -> models.PushSubscription:
    device = device or Device()
    return PushSubscriptionService(db).subscribe(user.id, "iPhone", endpoint, device.p256dh, device.auth)


class Outbox:
    """A sender that records what would be pushed and answers with a scripted result."""

    def __init__(self, result: web_push.PushResult | None = None) -> None:
        """Answer every send with ``result`` (success by default)."""
        self.result = result or web_push.PushResult(ok=True)
        self.messages: list[dict] = []

    def __call__(self, endpoint, p256dh, auth, message) -> web_push.PushResult:
        """Record the message and answer with the scripted result."""
        self.messages.append(message)
        return self.result


# -- encryption and VAPID ---------------------------------------------------------------------------


def test_a_message_decrypts_with_the_devices_keys_only():
    """The receiver's RFC 8291 derivation opens the body; another device's keys do not."""
    device, other = Device(), Device()
    body = web_push.encrypt(b'{"title": "Janus"}', device.p256dh, device.auth)

    assert device.decrypt(body) == b'{"title": "Janus"}'
    with pytest.raises(Exception):  # noqa: B017, PT011 - any failure to authenticate will do
        other.decrypt(body)
    # Fresh salt and sender key per message: the same payload never encrypts to the same bytes.
    assert web_push.encrypt(b'{"title": "Janus"}', device.p256dh, device.auth) != body


def test_malformed_keys_and_oversized_payloads_are_refused():
    """Bad key shapes and payloads over the budget raise instead of producing a body."""
    device = Device()
    with pytest.raises(web_push.WebPushError):
        web_push.encrypt(b"x", "not-a-key", device.auth)
    with pytest.raises(web_push.WebPushError):
        web_push.encrypt(b"x", device.p256dh, web_push.b64url_encode(b"short"))
    with pytest.raises(web_push.WebPushError):
        web_push.encrypt(b"x" * (web_push.MAX_PAYLOAD_BYTES + 1), device.p256dh, device.auth)


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://web.push.apple.com/abc",
        "https://fcm.googleapis.com/fcm/send/abc",
        "https://updates.push.services.mozilla.com/wpush/v2/abc",
        "https://db5p.notify.windows.com/w/?token=abc",
    ],
)
def test_endpoints_at_the_known_push_services_are_accepted(endpoint):
    """Apple, Google, Mozilla and Microsoft endpoints pass."""
    assert web_push.validate_endpoint(endpoint) == endpoint


@pytest.mark.parametrize(
    "endpoint",
    [
        "",
        "http://web.push.apple.com/abc",
        "https://localhost:8080/internal",
        "https://169.254.169.254/latest/meta-data",
        "https://push.apple.com.evil.example/abc",
        "https://evilfcm.googleapis.com/abc",
        "https://web.push.apple.com:8443/abc",
        "https://user:pw@web.push.apple.com/abc",
        "https://web.push.apple.com/" + "a" * 1000,
        "not a url",
    ],
)
def test_any_other_endpoint_is_refused(endpoint):
    """The endpoint is a URL Janus is asked to call: nothing but https at a push service passes (SSRF)."""
    with pytest.raises(web_push.WebPushError):
        web_push.validate_endpoint(endpoint)


def test_the_vapid_key_is_created_once_private_and_signs_for_the_push_service(monkeypatch):
    """The key file is 0600 and stable; the header's JWT verifies and names the push service as audience."""
    monkeypatch.setattr(config.settings, "base_url", "https://janus.example.com/")
    public = web_push.vapid_public_key()
    key_file = config.settings.fernet_key_path.with_name(web_push.VAPID_KEY_FILE_NAME)
    assert stat.S_IMODE(key_file.stat().st_mode) == 0o600

    web_push.reset_vapid_key_cache()
    assert web_push.vapid_public_key() == public  # read back from the file, not regenerated

    header = web_push.vapid_authorization(ENDPOINT, now=1_800_000_000)
    token, key = (part.split("=", 1)[1] for part in header.removeprefix("vapid ").split(", "))
    assert key == public
    point = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), web_push.b64url_decode(public))
    claims = jwt.decode(
        token, point, algorithms=["ES256"], audience="https://web.push.apple.com", options={"verify_exp": False}
    )
    assert claims["sub"] == "https://janus.example.com"
    assert claims["exp"] - 1_800_000_000 <= 24 * 60 * 60  # push services refuse longer-lived tokens


def test_send_posts_an_encrypted_body_and_reports_what_the_push_service_said():
    """One POST per message; 404/410 mean gone, other errors a retryable failure."""
    device = Device()
    seen: list[httpx.Request] = []
    status = {"code": 201}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status["code"])

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert web_push.send(ENDPOINT, device.p256dh, device.auth, {"title": "Janus"}, client=client).ok
    request = seen[0]
    assert str(request.url) == ENDPOINT
    assert request.headers["Content-Encoding"] == "aes128gcm"
    assert request.headers["TTL"] == str(web_push.TTL_SECONDS)
    assert request.headers["Authorization"].startswith("vapid t=")
    assert json.loads(device.decrypt(request.content)) == {"title": "Janus"}

    status["code"] = 410
    gone = web_push.send(ENDPOINT, device.p256dh, device.auth, {}, client=client)
    assert (gone.ok, gone.gone) == (False, True)
    status["code"] = 500
    failed = web_push.send(ENDPOINT, device.p256dh, device.auth, {}, client=client)
    assert (failed.ok, failed.gone, failed.error) == (False, False, "HTTP 500")
    # A stored endpoint that is not at a push service is never called.
    refused = web_push.send("https://localhost/x", device.p256dh, device.auth, {}, client=client)
    assert (refused.ok, refused.gone, len(seen)) == (False, True, 3)


# -- subscriptions over the API ---------------------------------------------------------------------


def _payload(device: Device, endpoint: str = ENDPOINT, name: str = "iPhone") -> dict:
    return {"name": name, "endpoint": endpoint, "keys": {"p256dh": device.p256dh, "auth": device.auth}}


def test_a_browser_subscribes_lists_and_unsubscribes(client, db):
    """The round trip a browser makes; the list never returns the keys."""
    _user(db)
    _login(client, "owner")
    public_key = client.get("/api/push/config").json()["public_key"]
    assert len(web_push.b64url_decode(public_key)) == 65

    created = client.post("/api/push/subscriptions", json=_payload(Device()))
    assert created.status_code == 201, created.text
    listed = client.get("/api/push/subscriptions").json()
    assert [(row["name"], row["endpoint"]) for row in listed] == [("iPhone", ENDPOINT)]
    assert "p256dh" not in listed[0] and "auth" not in listed[0]
    assert listed[0]["created_at"].endswith(("Z", "+00:00"))

    assert client.delete(f"/api/push/subscriptions/{created.json()['id']}").status_code == 204
    assert client.get("/api/push/subscriptions").json() == []
    assert client.delete(f"/api/push/subscriptions/{created.json()['id']}").status_code == 404


def test_the_api_needs_a_session_and_refuses_other_endpoints(client, db):
    """Anonymous calls are 401; an endpoint outside the push services or bad keys are 422 and store nothing."""
    assert client.get("/api/push/config").status_code == 401
    assert client.post("/api/push/subscriptions", json=_payload(Device())).status_code == 401
    _user(db)
    _login(client, "owner")
    refused = client.post("/api/push/subscriptions", json=_payload(Device(), endpoint="https://localhost:8080/x"))
    assert refused.status_code == 422
    assert "known push service" in refused.json()["detail"]
    bad_keys = _payload(Device())
    bad_keys["keys"]["p256dh"] = "AAAA"
    assert client.post("/api/push/subscriptions", json=bad_keys).status_code == 422
    assert db.query(models.PushSubscription).count() == 0


def test_a_subscription_is_private_to_its_owner(client, db):
    """Another user sees, deletes and tests nothing of it."""
    owner, _other = _user(db), _user(db, "other")
    record = _subscribe(db, owner)
    _login(client, "other")
    assert client.get("/api/push/subscriptions").json() == []
    assert client.delete(f"/api/push/subscriptions/{record.id}").status_code == 404
    assert client.post(f"/api/push/subscriptions/{record.id}/test").status_code == 404
    assert db.query(models.PushSubscription).count() == 1


def test_resubscribing_a_browser_moves_it_to_the_current_user_with_a_fresh_baseline(db):
    """One browser has one endpoint: signing in as someone else must not keep the first user's notifications."""
    owner, other = _user(db), _user(db, "other")
    device = Device()
    first = _subscribe(db, owner, device)
    first.seen_keys = '["conversation:1"]'
    db.commit()

    second = _subscribe(db, other, device)
    assert second.id == first.id
    assert (second.user_id, second.seen_keys) == (other.id, None)
    assert PushSubscriptionService(db).list_subscriptions(owner.id) == []


def test_the_number_of_devices_is_capped(db):
    """The cap names the way out."""
    user = _user(db)
    for index in range(MAX_SUBSCRIPTIONS):
        _subscribe(db, user, endpoint=f"{ENDPOINT}-{index}")
    with pytest.raises(PushSubscriptionError, match="remove one first"):
        _subscribe(db, user, endpoint=f"{ENDPOINT}-more")


def test_a_test_notification_reports_the_outcome_and_drops_a_dead_subscription(client, db, monkeypatch):
    """The test button reports success, and a subscription the push service dropped disappears."""
    user = _user(db)
    record = _subscribe(db, user)
    _login(client, "owner")
    outbox = Outbox()
    monkeypatch.setattr(web_push, "send", outbox)

    assert client.post(f"/api/push/subscriptions/{record.id}/test").json() == {"ok": True, "error": None}
    assert outbox.messages[0]["body"] == "Notifications work on this device."
    db.refresh(record)
    assert record.last_success_at is not None

    outbox.result = web_push.PushResult(ok=False, gone=True, error="HTTP 410")
    assert client.post(f"/api/push/subscriptions/{record.id}/test").json() == {"ok": False, "error": "HTTP 410"}
    assert client.get("/api/push/subscriptions").json() == []


# -- inbox notifications ----------------------------------------------------------------------------


def test_the_first_check_records_what_waits_and_later_checks_announce_only_new_items(db):
    """No flood on subscribe; each later item is announced exactly once with its title and link."""
    user = _user(db)
    waiting = _conversation(db, user, "Already waiting")
    record = _subscribe(db, user)
    service, outbox = PushSubscriptionService(db), Outbox()

    assert service.notify_new_items(user, outbox) == 0
    assert json.loads(record.seen_keys) == [f"conversation:{waiting.id}"]

    fresh = _conversation(db, user, "Your flight moved")
    assert service.notify_new_items(user, outbox) == 1
    assert outbox.messages == [
        {
            "title": "Janus wrote to you",
            "body": "Your flight moved",
            "url": f"/chat?conversation={fresh.id}",
            "tag": f"conversation:{fresh.id}",
            "badge": 2,
        }
    ]
    assert service.notify_new_items(user, outbox) == 0  # announced once
    assert record.last_success_at is not None


def test_many_new_items_become_one_summary(db):
    """A burst is one notification, and the baseline still covers every item."""
    user = _user(db)
    record = _subscribe(db, user)
    service, outbox = PushSubscriptionService(db), Outbox()
    service.notify_new_items(user, outbox)
    for index in range(MAX_SINGLE_NOTIFICATIONS + 1):
        _conversation(db, user, f"Message {index}")

    assert service.notify_new_items(user, outbox) == 1
    assert outbox.messages[0]["body"] == f"{MAX_SINGLE_NOTIFICATIONS + 1} new items are waiting for you."
    assert len(json.loads(record.seen_keys)) == MAX_SINGLE_NOTIFICATIONS + 1


def test_a_subscription_the_push_service_dropped_is_deleted(db):
    """HTTP 404/410 from the push service removes the device."""
    user = _user(db)
    _subscribe(db, user)
    service = PushSubscriptionService(db)
    service.notify_new_items(user, Outbox())
    _conversation(db, user)

    assert service.notify_new_items(user, Outbox(web_push.PushResult(ok=False, gone=True, error="HTTP 410"))) == 0
    assert service.list_subscriptions(user.id) == []


def test_a_failed_delivery_is_retried_then_given_up(db):
    """A transient failure keeps the item owed; after the limit it is dropped and later items still go out."""
    user = _user(db)
    record = _subscribe(db, user)
    service = PushSubscriptionService(db)
    service.notify_new_items(user, Outbox())
    baseline = record.seen_keys
    _conversation(db, user)
    failing = Outbox(web_push.PushResult(ok=False, error="HTTP 500"))

    for _attempt in range(MAX_FAILED_CHECKS - 1):
        assert service.notify_new_items(user, failing) == 0
        assert record.seen_keys == baseline  # still owed
    assert record.last_error == "HTTP 500"

    service.notify_new_items(user, failing)
    assert record.seen_keys != baseline  # given up: a broken device does not retry forever
    working = Outbox()
    assert service.notify_new_items(user, working) == 0
    _conversation(db, user, "Next one")
    assert service.notify_new_items(user, working) == 1
    assert (record.failure_count, record.last_error) == (0, None)


def test_the_worker_checks_every_subscribed_user_and_survives_one_failing(db, monkeypatch, testing_session_local):
    """One user's failure does not stop the others; users without a device are skipped."""
    from janus import database as db_module

    monkeypatch.setattr(db_module, "SessionLocal", testing_session_local)
    first, second = _user(db, "first"), _user(db, "second")
    _user(db, "unsubscribed")
    _subscribe(db, first, endpoint=f"{ENDPOINT}-1")
    _subscribe(db, second, endpoint=f"{ENDPOINT}-2")
    checked: list[str] = []

    def fake_notify(self, user, sender=None):
        checked.append(user.username)
        if user.username == "first":
            raise RuntimeError("boom")
        return 2

    monkeypatch.setattr(PushSubscriptionService, "notify_new_items", fake_notify)
    assert push_worker.run_push_check() == 2
    assert checked == ["first", "second"]


# -- lifecycle --------------------------------------------------------------------------------------


def test_a_password_change_and_revoke_sessions_remove_subscriptions(db):
    """Account recovery also closes the devices."""
    user = _user(db)
    _subscribe(db, user)
    auth_service.AuthService(db).change_password(user, PASSWORD, "another-pass-5678")
    assert db.query(models.PushSubscription).count() == 0

    _subscribe(db, user)
    auth_service.AuthService(db).revoke_user_sessions(user, reason="test")
    assert db.query(models.PushSubscription).count() == 0


def test_deleting_a_user_deletes_their_subscriptions(client, db):
    """SQLite may reuse a deleted user's id; a leftover row would notify the old device about the next user."""
    admin = _user(db, "admin-owner")
    admin.is_admin = True
    victim = _user(db, "victim")
    _subscribe(db, victim)
    _login(client, admin.username)

    assert client.delete(f"/api/auth/users/{victim.username}").status_code == 200
    assert db.query(models.PushSubscription).count() == 0
