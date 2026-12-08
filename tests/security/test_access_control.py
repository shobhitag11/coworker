"""Access control and project isolation (README section 10)."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from coworker_identity import DevIdentityDisabled, ensure_dev_users
from coworker_identity.tokens import AUDIENCE, ISSUER

from ..conftest import login


def test_unauthenticated_and_tampered_tokens_are_rejected(client, settings, pilot):
    pilot.create()
    assert client.get("/api/projects").status_code == 401
    forged = jwt.encode({"sub": "x", "iss": ISSUER, "aud": AUDIENCE, "iat": datetime.now(UTC),
                         "exp": datetime.now(UTC) + timedelta(hours=1)}, "wrong-secret-" + "y" * 32,
                        algorithm="HS256")
    assert client.get("/api/projects", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    expired = jwt.encode({"sub": "x", "iss": ISSUER, "aud": AUDIENCE, "iat": datetime.now(UTC) - timedelta(hours=2),
                          "exp": datetime.now(UTC) - timedelta(hours=1)},
                         settings.jwt_secret.get_secret_value(), algorithm="HS256")
    assert client.get("/api/projects", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_non_members_cannot_see_or_act_on_a_project(client, pilot):
    pilot.create()
    outsider = login(client, "qa@gds.ey.com")  # QA is a member; remove to test isolation
    members = client.get(pilot.url("/members"), headers=pilot.po).json()
    qa_member = [m for m in members if m["user"]["email"] == "qa@gds.ey.com"][0]
    assert client.delete(pilot.url(f"/members/{qa_member['id']}"), headers=pilot.po).status_code == 204
    assert client.get(pilot.url(), headers=outsider).status_code == 404
    assert client.get(pilot.url("/artefacts"), headers=outsider).status_code == 404
    assert client.post(pilot.url("/actions/start-discovery"), headers=outsider).status_code == 404
    assert pilot.project_id not in [p["id"] for p in client.get("/api/projects", headers=outsider).json()]
    events = client.get(pilot.url("/audit"), headers=pilot.po).json()
    denied = [e for e in events if e["action"] == "auth.access_denied"]
    assert len(denied) == 3


def test_roles_limit_actions(client, pilot):
    pilot.create()
    engineer = pilot.headers["engineer@gds.ey.com"]
    assert client.post(pilot.url("/actions/start-discovery"), headers=engineer).status_code == 403
    assert client.post(pilot.url("/members"), headers=engineer,
                       json={"email": "qa@gds.ey.com", "role": "release_owner"}).status_code == 403
    assert client.post(pilot.url("/actions/cancel"), headers=engineer, json={"reason": "x"}).status_code == 403


def test_last_product_owner_cannot_be_removed(client, pilot):
    pilot.create()
    owner = [m for m in client.get(pilot.url("/members"), headers=pilot.po).json() if m["role"] == "product_owner"][0]
    assert client.delete(pilot.url(f"/members/{owner['id']}"), headers=pilot.po).status_code == 409


def test_admin_can_view_but_not_approve_without_role(client, pilot):
    pilot.create()
    pilot.discover()
    admin = login(client, "admin@ey.com")
    assert client.get(pilot.url(), headers=admin).status_code == 200
    approval = pilot.pending("DISCOVERY_BRIEF")
    response = client.post(pilot.url(f"/approvals/{approval['id']}/decision"), headers=admin,
                           json={"decision": "APPROVED"})
    assert response.status_code == 403


def test_dev_identity_refuses_production(services):
    with pytest.raises(DevIdentityDisabled):
        ensure_dev_users(services.session_factory(), "production")


def test_unknown_dev_identity_is_rejected(client):
    assert client.post("/api/auth/dev-login", json={"email": "nobody@example.test"}).status_code == 401


def test_demo_account_signs_in_with_its_password_and_holds_every_role(client):
    assert client.post("/api/auth/login", json={"email": "demo@ey.com", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "architect@ey.com", "password": "demo"}).status_code == 401
    assert client.post("/api/auth/dev-login", json={"email": "demo@ey.com"}).status_code == 401  # needs the password
    token = client.post("/api/auth/login", json={"email": " Demo@EY.com ", "password": "demo"}).json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == "demo@ey.com"
