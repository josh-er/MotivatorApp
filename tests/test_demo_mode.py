"""Reviewer demo mode (SPEC §12).

Demo mode is controlled by DEMO_PHONE (default +15555550100) and
DEMO_SETTINGS_TOKEN (no default; demo mode is fully off when unset).
"""
from datetime import datetime, timedelta, timezone

import pytest

from Motivator.models import EventLog, SettingsToken, User
from Motivator.scheduler import select_due_users
from Motivator.send_quotes import send_users

DEMO_PHONE = "+15555550100"
DEMO_TOKEN = "demo-token-for-reviewers"

# 15:30 UTC == 11:30 America/New_York in July; a 09:00 user is due.
NOW_UTC = datetime(2026, 7, 3, 15, 30, tzinfo=timezone.utc)


@pytest.fixture
def demo_on(monkeypatch):
    monkeypatch.delenv("DEMO_PHONE", raising=False)  # exercise the default
    monkeypatch.setenv("DEMO_SETTINGS_TOKEN", DEMO_TOKEN)


@pytest.fixture
def demo_off(monkeypatch):
    monkeypatch.delenv("DEMO_PHONE", raising=False)
    monkeypatch.delenv("DEMO_SETTINGS_TOKEN", raising=False)


def _submit(client, phone=DEMO_PHONE, **overrides):
    payload = {
        "phone": phone,
        "local_time": "08:30",
        "timezone": "America/Chicago",
        "consent": True,
    }
    payload.update(overrides)
    return client.post("/submit", json=payload)


def _demo_user(db):
    db.expire_all()
    return db.query(User).filter_by(phone=DEMO_PHONE).first()


# ---------------------------------------------------------------- POST /submit

def test_submit_demo_creates_user_without_sms(demo_on, client, db, sent_sms):
    resp = _submit(client)

    assert resp.status_code == 201
    assert resp.get_json()["status"] == "success"
    user = _demo_user(db)
    assert user is not None
    assert user.opted_in is True
    assert user.local_time == "08:30"
    assert user.timezone == "America/Chicago"
    assert sent_sms == []


def test_submit_demo_accepts_formatted_phone(demo_on, client, db, sent_sms):
    resp = _submit(client, phone="(555) 555-0100")

    assert resp.status_code == 201
    assert _demo_user(db) is not None
    assert sent_sms == []


def test_submit_demo_existing_user_updates_preferences(demo_on, client, db, make_user, sent_sms):
    make_user(phone=DEMO_PHONE, local_time="09:00", timezone="America/New_York")

    resp = _submit(client, local_time="17:45", timezone="America/Los_Angeles")

    assert resp.status_code == 201
    user = _demo_user(db)
    assert user.local_time == "17:45"
    assert user.timezone == "America/Los_Angeles"
    assert db.query(User).filter_by(phone=DEMO_PHONE).count() == 1
    assert sent_sms == []


def test_submit_demo_repeated_always_201(demo_on, client, sent_sms):
    assert _submit(client).status_code == 201
    assert _submit(client).status_code == 201
    assert _submit(client, local_time="10:00").status_code == 201
    assert sent_sms == []


def test_submit_demo_still_requires_consent(demo_on, client, db):
    resp = _submit(client, consent=False)

    assert resp.status_code == 400
    assert _demo_user(db) is None


def test_submit_demo_custom_demo_phone(monkeypatch, client, db, sent_sms):
    monkeypatch.setenv("DEMO_PHONE", "+15555550177")
    monkeypatch.setenv("DEMO_SETTINGS_TOKEN", DEMO_TOKEN)

    resp = _submit(client, phone="+15555550177")

    assert resp.status_code == 201
    assert db.query(User).filter_by(phone="+15555550177").first() is not None
    assert sent_sms == []

    # The default demo number is a normal number once DEMO_PHONE is overridden.
    resp = _submit(client, phone=DEMO_PHONE)
    assert resp.status_code == 201
    assert len(sent_sms) == 1


def test_submit_other_user_unaffected_by_demo_mode(demo_on, client, db, sent_sms):
    resp = _submit(client, phone="+15551234567")

    assert resp.status_code == 201
    user = db.query(User).filter_by(phone="+15551234567").first()
    assert user.received_compliance is True
    assert len(sent_sms) == 1
    assert sent_sms[0][0] == "+15551234567"

    # Duplicate non-demo signup still fails as before.
    assert _submit(client, phone="+15551234567").status_code == 400


# ------------------------------------------------- POST /request-settings-link

def test_request_link_demo_phone_no_sms_no_token(demo_on, client, db, make_user, sent_sms):
    make_user(phone=DEMO_PHONE)

    resp = client.post("/request-settings-link", json={"phone": DEMO_PHONE})

    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"
    assert sent_sms == []
    assert db.query(SettingsToken).count() == 0


def test_request_link_demo_phone_returns_demo_link(demo_on, client, make_user, monkeypatch):
    from Motivator.admin import routes
    monkeypatch.setattr(routes, "BASE_URL", "https://example.test")
    make_user(phone=DEMO_PHONE)

    resp = client.post("/request-settings-link", json={"phone": DEMO_PHONE})

    assert resp.status_code == 200
    body = resp.get_json()
    assert body["status"] == "ok"
    assert body["demo_settings_link"] == f"https://example.test/settings?token={DEMO_TOKEN}"


def test_request_link_demo_phone_creates_missing_user(demo_on, client, db, sent_sms):
    assert _demo_user(db) is None

    resp = client.post("/request-settings-link", json={"phone": DEMO_PHONE})

    assert resp.status_code == 200
    assert "demo_settings_link" in resp.get_json()
    user = _demo_user(db)
    assert user is not None
    assert user.opted_in is True
    assert user.local_time == "09:00"
    assert user.timezone == "America/New_York"
    assert sent_sms == []

    # Second call must not duplicate or reset the user.
    user.local_time = "07:15"
    db.commit()
    client.post("/request-settings-link", json={"phone": DEMO_PHONE})
    assert db.query(User).filter_by(phone=DEMO_PHONE).count() == 1
    assert _demo_user(db).local_time == "07:15"


def test_request_link_demo_link_opens_settings_page(demo_on, client):
    link = client.post("/request-settings-link", json={"phone": DEMO_PHONE}).get_json()["demo_settings_link"]
    path = link.split("://", 1)[1].split("/", 1)[1]

    resp = client.get("/" + path)

    assert resp.status_code == 200


def test_request_link_demo_accepts_formatted_phone(demo_on, client):
    resp = client.post("/request-settings-link", json={"phone": "(555) 555-0100"})

    assert "demo_settings_link" in resp.get_json()


def test_request_link_non_demo_phones_never_get_link(demo_on, client, make_user, sent_sms):
    make_user(phone="+15551234567")
    registered = client.post("/request-settings-link", json={"phone": "+15551234567"})
    unknown = client.post("/request-settings-link", json={"phone": "+15559998888"})

    assert registered.status_code == unknown.status_code == 200
    assert "demo_settings_link" not in registered.get_json()
    assert "demo_settings_link" not in unknown.get_json()
    assert registered.get_json() == unknown.get_json()
    assert DEMO_TOKEN not in registered.get_data(as_text=True)


def test_request_link_demo_off_returns_no_link(demo_off, client, db, make_user, sent_sms):
    # Demo phone is an ordinary number when demo mode is off: no link, no
    # auto-created user, and a registered one gets a real SMS.
    unknown = client.post("/request-settings-link", json={"phone": DEMO_PHONE})
    assert unknown.status_code == 200
    assert "demo_settings_link" not in unknown.get_json()
    assert _demo_user(db) is None
    assert sent_sms == []

    make_user(phone=DEMO_PHONE)
    registered = client.post("/request-settings-link", json={"phone": DEMO_PHONE})
    assert "demo_settings_link" not in registered.get_json()
    assert len(sent_sms) == 1


def test_request_link_demo_phone_not_rate_limited(demo_on, client, make_user, sent_sms):
    make_user(phone=DEMO_PHONE)
    for _ in range(3):
        resp = client.post("/request-settings-link", json={"phone": DEMO_PHONE})
        assert resp.status_code == 200
    assert sent_sms == []


def test_request_link_other_user_unaffected(demo_on, client, db, make_user, sent_sms):
    make_user(phone="+15551234567")

    resp = client.post("/request-settings-link", json={"phone": "+15551234567"})

    assert resp.status_code == 200
    assert len(sent_sms) == 1
    assert sent_sms[0][0] == "+15551234567"
    assert db.query(SettingsToken).count() == 1


# ------------------------------------------------------------- GET /settings

def test_get_settings_page_demo_token_valid(demo_on, client, make_user):
    make_user(phone=DEMO_PHONE, local_time="07:15", timezone="America/Denver")

    resp = client.get(f"/settings?token={DEMO_TOKEN}")

    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "07:15" in body
    assert "America/Denver" in body
    assert '<p class="error">' not in body
    assert DEMO_TOKEN in body  # form rendered with the token embedded


def test_get_settings_page_demo_token_reusable(demo_on, client, db, make_user):
    make_user(phone=DEMO_PHONE)
    for _ in range(3):
        body = client.get(f"/settings?token={DEMO_TOKEN}").get_data(as_text=True)
        assert '<p class="error">' not in body
        assert DEMO_TOKEN in body
    assert db.query(SettingsToken).count() == 0  # never persisted / marked used


def test_get_settings_page_demo_token_without_demo_user(demo_on, client):
    resp = client.get(f"/settings?token={DEMO_TOKEN}")

    assert resp.status_code == 200
    assert '<p class="error">User not found.</p>' in resp.get_data(as_text=True)


def test_get_settings_page_wrong_token_rejected_in_demo_mode(demo_on, client, make_user):
    make_user(phone=DEMO_PHONE)

    resp = client.get("/settings?token=not-the-demo-token")

    assert '<p class="error">This link is invalid.</p>' in resp.get_data(as_text=True)


def test_get_api_settings_demo_token(demo_on, client, make_user):
    user = make_user(phone=DEMO_PHONE, local_time="07:15", timezone="America/Denver")

    resp = client.get(f"/api/settings?token={DEMO_TOKEN}")

    assert resp.status_code == 200
    data = resp.get_json()
    assert data["user_id"] == user.id
    assert data["local_time"] == "07:15"
    assert data["timezone"] == "America/Denver"


def test_get_api_settings_wrong_token_404_in_demo_mode(demo_on, client, make_user):
    make_user(phone=DEMO_PHONE)
    assert client.get("/api/settings?token=nope").status_code == 404


# ------------------------------------------------------------ POST /settings

def test_post_settings_demo_token_updates_demo_user(demo_on, client, db, make_user):
    make_user(phone=DEMO_PHONE, local_time="09:00", timezone="America/New_York")

    resp = client.post("/settings", json={
        "token": DEMO_TOKEN,
        "local_time": "06:05",
        "timezone": "America/Los_Angeles",
    })

    assert resp.status_code == 200
    user = _demo_user(db)
    assert user.local_time == "06:05"
    assert user.timezone == "America/Los_Angeles"


def test_post_settings_demo_token_is_reusable(demo_on, client, db, make_user):
    make_user(phone=DEMO_PHONE)

    for t in ("06:00", "07:00", "08:00"):
        resp = client.post("/settings", json={
            "token": DEMO_TOKEN, "local_time": t, "timezone": "America/Chicago",
        })
        assert resp.status_code == 200

    assert _demo_user(db).local_time == "08:00"
    assert db.query(SettingsToken).count() == 0
    # GET still works after POSTs — token was never marked used.
    assert client.get(f"/api/settings?token={DEMO_TOKEN}").status_code == 200


def test_post_settings_demo_token_does_not_touch_other_users(demo_on, client, db, make_user):
    other = make_user(phone="+15551234567", local_time="09:00", timezone="America/New_York")
    make_user(phone=DEMO_PHONE)

    client.post("/settings", json={
        "token": DEMO_TOKEN, "local_time": "06:05", "timezone": "America/Los_Angeles",
    })

    db.expire_all()
    other = db.query(User).filter_by(phone="+15551234567").first()
    assert other.local_time == "09:00"
    assert other.timezone == "America/New_York"


def test_post_settings_wrong_token_404_in_demo_mode(demo_on, client, make_user):
    make_user(phone=DEMO_PHONE)
    resp = client.post("/settings", json={"token": "nope", "local_time": "06:05"})
    assert resp.status_code == 404


def test_normal_token_still_single_use_in_demo_mode(demo_on, client, db, make_user):
    from Motivator.utils.tokens import generate_settings_token

    user = make_user(phone="+15551234567")
    raw = generate_settings_token(user.id)

    ok = client.post("/settings", json={"token": raw, "local_time": "10:00",
                                        "timezone": "America/Chicago"})
    replay = client.post("/settings", json={"token": raw, "local_time": "11:00",
                                            "timezone": "America/Chicago"})

    assert ok.status_code == 200
    assert replay.status_code == 403
    db.expire_all()
    assert db.query(SettingsToken).one().used is True


def test_normal_token_expiry_still_enforced_in_demo_mode(demo_on, client, db, make_user):
    from Motivator.utils.tokens import generate_settings_token

    user = make_user(phone="+15551234567")
    raw = generate_settings_token(user.id)
    row = db.query(SettingsToken).one()
    row.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1)
    db.commit()

    assert client.get(f"/api/settings?token={raw}").status_code == 403
    assert client.post("/settings", json={"token": raw, "local_time": "10:00"}).status_code == 403


# ----------------------------------------------------------------- Scheduler

def test_scheduler_never_selects_demo_phone(demo_on, db, make_user):
    make_user(phone=DEMO_PHONE, local_time="09:00", timezone="America/New_York")
    normal = make_user(phone="+15551234567", local_time="09:00", timezone="America/New_York")

    due = select_due_users(db, NOW_UTC)

    assert [u.id for u in due] == [normal.id]


def test_send_users_skips_demo_phone(demo_on, db, make_user, make_quote, sent_sms):
    demo = make_user(phone=DEMO_PHONE, local_time="09:00", timezone="America/New_York")
    normal = make_user(phone="+15551234567", local_time="09:00", timezone="America/New_York")
    make_quote("Keep going.")

    send_users(db, [demo, normal])

    assert [to for to, _ in sent_sms] == ["+15551234567"]
    db.refresh(demo)
    assert demo.last_sent is None


# ------------------------------------------------------ Demo mode fully off

def test_demo_off_submit_behaves_normally(demo_off, client, db, sent_sms):
    resp = _submit(client)

    assert resp.status_code == 201
    user = _demo_user(db)
    assert user.received_compliance is True
    assert len(sent_sms) == 1  # compliance SMS is sent like any other number
    assert sent_sms[0][0] == DEMO_PHONE
    assert db.query(EventLog).filter_by(event_type="user_signed_up_via_app").count() == 1

    # Duplicate signup is a normal 400, not a demo-style 201.
    dup = _submit(client)
    assert dup.status_code == 400
    assert dup.get_json()["error"] == "user_exists"


def test_demo_off_request_link_behaves_normally(demo_off, client, db, make_user, sent_sms):
    make_user(phone=DEMO_PHONE)

    resp = client.post("/request-settings-link", json={"phone": DEMO_PHONE})

    assert resp.status_code == 200
    assert len(sent_sms) == 1
    assert db.query(SettingsToken).count() == 1


@pytest.mark.parametrize("token", ["", "anything", DEMO_TOKEN])
def test_demo_off_no_static_token_accepted(demo_off, client, make_user, token):
    make_user(phone=DEMO_PHONE)

    page = client.get(f"/settings?token={token}")
    api = client.get(f"/api/settings?token={token}")
    post = client.post("/settings", json={"token": token, "local_time": "06:05"})

    assert '<p class="error">' in page.get_data(as_text=True)
    assert DEMO_TOKEN not in page.get_data(as_text=True).replace("const token = null", "")
    assert api.status_code in (400, 404)
    assert post.status_code in (400, 404)


def test_demo_off_empty_env_token_is_disabled(monkeypatch, client, make_user):
    monkeypatch.setenv("DEMO_SETTINGS_TOKEN", "")
    make_user(phone=DEMO_PHONE)

    assert client.get("/api/settings?token=").status_code == 400
    assert client.post("/settings", json={"token": "", "local_time": "06:05"}).status_code == 400


def test_demo_off_scheduler_treats_demo_phone_like_any_user(demo_off, db, make_user, make_quote, sent_sms):
    demo = make_user(phone=DEMO_PHONE, local_time="09:00", timezone="America/New_York")
    make_quote("Keep going.")

    assert [u.id for u in select_due_users(db, NOW_UTC)] == [demo.id]

    send_users(db, [demo])
    assert [to for to, _ in sent_sms] == [DEMO_PHONE]
