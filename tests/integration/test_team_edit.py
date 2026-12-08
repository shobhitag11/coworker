"""AI team emails, edit mode for names, rename propagation, the status bar feed and people editing."""

from __future__ import annotations

from .test_autonomous_build import USE_CASE


def test_agents_have_company_emails_and_can_be_edited(pilot, client):
    pilot.build(USE_CASE)
    team = client.get(pilot.url("/team"), headers=pilot.po).json()
    emails = [a["email"] for a in team]
    assert len(set(emails)) == len(emails)
    assert all(e.endswith(("@ey.com", "@gds.ey.com")) for e in emails)
    carlos = next(a for a in team if a["name"] == "Carlos Ruiz")
    assert carlos["email"] == "carlos.ruiz@gds.ey.com"  # engineers sit in the GDS domain

    # Bad edits are rejected: foreign domain, duplicate address, characters outside a person's name.
    url = pilot.url(f"/team/{carlos['key']}")
    assert client.patch(url, headers=pilot.po, json={"email": "carlos@gmail.com"}).status_code == 422
    other = next(a for a in team if a["key"] != carlos["key"])
    assert client.patch(url, headers=pilot.po, json={"email": other["email"]}).status_code == 409
    assert client.patch(url, headers=pilot.po, json={"name": "<script>"}).status_code == 422

    done = client.patch(url, headers=pilot.po, json={"name": "Carlos R. Ruiz", "role": "Lead Backend Engineer",
                                                      "email": "Carlos.Ruiz@ey.com"})
    assert done.status_code == 200, done.text
    assert done.json()["name"] == "Carlos R. Ruiz" and done.json()["email"] == "carlos.ruiz@ey.com"

    # The new name is the only one anywhere: team list, ticket assignee and the history copies.
    assert "Carlos Ruiz" not in {a["name"] for a in client.get(pilot.url("/team"), headers=pilot.po).json()}
    mine = [t for t in client.get(pilot.url("/tickets"), headers=pilot.po).json()
            if t["assignee"] and t["assignee"]["key"] == carlos["key"]]
    assert mine and all(t["assignee"]["name"] == "Carlos R. Ruiz" for t in mine)
    detail = client.get(pilot.url(f"/tickets/{mine[0]['key']}"), headers=pilot.po).json()
    names = {c["author_name"] for c in detail["comments"] if c["author_type"] == "agent"}
    names |= {e["actor_name"] for e in detail["events"] if e["actor_type"] == "agent"}
    assert "Carlos Ruiz" not in names



def test_status_bar_feed_and_people_editing(pilot, client):
    pilot.build(USE_CASE)
    now = client.get(pilot.url("/now"), headers=pilot.po).json()
    assert now["working"] == [] and now["active_agent_keys"] == [] and now["last_event"]  # finished build: nobody busy

    members = client.get(pilot.url("/members"), headers=pilot.po).json()
    member = next(m for m in members if m["role"] == "product_owner")
    changed = client.patch(pilot.url(f"/members/{member['id']}"), headers=pilot.po, json={"display_name": "Priya N. Owner"})
    assert changed.status_code == 200 and changed.json()["user"]["display_name"] == "Priya N. Owner"
    assert changed.json()["user"]["email"] == member["user"]["email"]  # a name edit leaves the email alone
    url = pilot.url(f"/members/{member['id']}")
    renamed = client.patch(url, headers=pilot.po, json={"email": " Priya.Owner@GDS.ey.com "})
    assert renamed.status_code == 200 and renamed.json()["user"]["email"] == "priya.owner@gds.ey.com"
    assert client.patch(url, headers=pilot.po, json={"email": "priya@gmail.com"}).status_code == 422
    other = next(m for m in members if m["user"]["id"] != member["user"]["id"] or m["id"] != member["id"])
    if other["user"]["id"] != member["user"]["id"]:
        assert client.patch(url, headers=pilot.po, json={"email": other["user"]["email"]}).status_code == 409
    assert client.patch(pilot.url(f"/members/{member['id']}"), headers=pilot.po,
                        json={"display_name": "x; drop table"}).status_code == 422
