from __future__ import annotations


def _upload(client, *payloads):
    files = [("files", (f"{i}.pdf", p, "application/pdf")) for i, p in enumerate(payloads)]
    r = client.post("/api/import", files=files)
    assert r.status_code == 200, r.text
    return r.json()


def test_setup_login_logout(client):
    assert client.get("/api/auth/status").json()["needs_setup"] is True
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/setup", json={"username": "anna", "password": "kort"}).status_code == 400
    assert client.post("/api/auth/setup", json={"username": "anna", "password": "hemligt123"}).status_code == 200
    assert client.get("/api/auth/me").json()["username"] == "anna"
    assert client.post("/api/auth/setup", json={"username": "b", "password": "hemligt123"}).status_code == 403
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"username": "anna", "password": "fel"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "ANNA", "password": "hemligt123"}).status_code == 200


def test_csrf_header_required(logged_in):
    r = logged_in.post("/api/auth/logout", headers={"X-Requested-With": ""})
    assert r.status_code == 403


def test_only_one_account(logged_in):
    assert logged_in.post("/api/auth/setup", json={"username": "bert", "password": "hemligt123"}).status_code == 403
    assert logged_in.get("/api/users").status_code in (404, 405)


def test_import_flow(logged_in, fake_pdf):
    res = _upload(logged_in, fake_pdf("coop_v1.txt"), fake_pdf("ica_kivra.txt"), fake_pdf("coop_v1.txt"))
    assert [r["status"] for r in res] == ["ok", "ok", "duplicate"]
    receipts = logged_in.get("/api/receipts").json()
    assert len(receipts) == 2
    detail = logged_in.get(f"/api/receipts/{res[0]['receipt_id']}").json()
    assert detail["total_ore"] == 13040 and detail["computed_ore"] == 13040
    pant = [l for l in detail["lines"] if l["raw_name"].startswith("PANT")]
    assert pant and all(l["is_deposit"] for l in pant)
    files = logged_in.get("/api/import/files").json()
    assert files["counts"]["done"] == 2


def test_unknown_format_fails(logged_in, monkeypatch):
    from vhd.services import importer

    monkeypatch.setattr(importer, "pdf_to_text", lambda data: "Något helt annat\nTotal 10,00")
    res = _upload(logged_in, b"%PDF-1.4 x")
    assert res[0]["status"] == "failed"


def test_review_and_fix(logged_in, fake_pdf, monkeypatch):
    from vhd.services import importer

    from .conftest import fixture_text

    bad = fixture_text("coop_v3.txt").replace("118.06", "130.06")
    monkeypatch.setattr(importer, "pdf_to_text", lambda data: bad)
    res = _upload(logged_in, b"%PDF-1.4 y")
    assert res[0]["status"] == "review"
    rid = res[0]["receipt_id"]
    detail = logged_in.get(f"/api/receipts/{rid}").json()
    lines = [{"name": l["raw_name"], "amount": l["amount_ore"] / 100, "qty": l["qty"], "unit": l["unit"]}
             for l in detail["lines"]]
    lines.append({"name": "GLÖMD VARA", "amount": 12.0})
    fixed = logged_in.put(f"/api/receipts/{rid}/lines", json={"lines": lines}).json()
    assert fixed["status"] == "ok"
    assert logged_in.get("/api/stats/overview").json()["review_count"] == 0


def test_products_merge_split_and_categories(logged_in, fake_pdf):
    _upload(logged_in, fake_pdf("coop_v2.txt"), fake_pdf("coop_v3.txt"))
    items = logged_in.get("/api/products", params={"q": "mellanmj"}).json()["items"]
    assert len(items) == 2  # "MELLANMJÖ 1,5% LF" and "MELLANMJ. 1,5% LF"
    a, b = items
    assert a["category_slug"] == "mejeri"
    mejeri = next(c for c in logged_in.get("/api/categories").json() if c["slug"] == "mejeri")
    assert "mjölk" in mejeri["examples"] and len(mejeri["top"]) <= 3 and mejeri["top"]
    sugg = logged_in.get(f"/api/products/{a['id']}").json()["suggestions"]
    assert b["id"] in [s["id"] for s in sugg]
    assert logged_in.post(f"/api/products/{a['id']}/merge", json={"source_ids": [b["id"]]}).status_code == 200
    merged = logged_in.get(f"/api/products/{a['id']}").json()
    assert len(merged["aliases"]) == 2 and len(merged["purchases"]) == 2
    # Merges survive re-parsing.
    assert logged_in.post("/api/import/reparse").status_code == 200
    items = logged_in.get("/api/products", params={"q": "mellanmj"}).json()["items"]
    assert len(items) == 1 and items[0]["times"] == 2
    pid = items[0]["id"]
    alias = logged_in.get(f"/api/products/{pid}").json()["aliases"][1]
    assert logged_in.post(f"/api/products/aliases/{alias['id']}/split").status_code == 200
    assert len(logged_in.get("/api/products", params={"q": "mellanmj"}).json()["items"]) == 2
    assert logged_in.patch(f"/api/products/{pid}", json={"name": "Mellanmjölk", "category": "dryck"}).status_code == 200
    p = logged_in.get(f"/api/products/{pid}").json()
    assert p["name"] == "Mellanmjölk" and p["category"] == "dryck" and p["category_source"] == "user"


def test_stats(logged_in, fake_pdf):
    _upload(logged_in, fake_pdf("coop_v1.txt"), fake_pdf("coop_v2.txt"), fake_pdf("coop_v3.txt"),
            fake_pdf("ica_kivra.txt"))
    assert logged_in.get("/api/stats/years").json() == [2026, 2025, 2024, 2023]
    o = logged_in.get("/api/stats/overview", params={"year": 2025}).json()
    assert o["totals"]["spent"] == 6282 and o["totals"]["visits"] == 1
    assert o["totals"]["saved"] == 790 + 261 + 4000
    assert len(o["series"]) == 12
    all_time = logged_in.get("/api/stats/overview").json()
    assert [s["period"] for s in all_time["series"]] == [2023, 2024, 2025, 2026]
    recap = logged_in.get("/api/stats/recap/2024").json()
    assert recap["deposit"] == {"paid": 200, "returned": 1000, "return_trips": 1}
    assert recap["favorite_store"]["name"] == "Coop Testköping"
    assert logged_in.get("/api/stats/recap/2019").json()["empty"] is True


def test_delete_receipt_allows_reupload(logged_in, fake_pdf):
    res = _upload(logged_in, fake_pdf("coop_v3.txt"))
    assert logged_in.delete(f"/api/receipts/{res[0]['receipt_id']}").status_code == 200
    assert logged_in.get("/api/products").json()["total"] == 0
    assert _upload(logged_in, fake_pdf("coop_v3.txt"))[0]["status"] == "ok"



def _drop(folder, name, payload, age=60):
    import os
    import time

    p = folder / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(payload)
    t = time.time() - age
    os.utime(p, (t, t))
    return p


def test_watch_folder(logged_in, fake_pdf, tmp_path, monkeypatch):
    import dataclasses

    from vhd.api import receipts as receipts_api

    monkeypatch.setattr(receipts_api, "settings",
                        dataclasses.replace(receipts_api.settings, watch_dir=str(tmp_path)))
    _drop(tmp_path, "Coop/a.pdf", fake_pdf("coop_v1.txt"))
    _drop(tmp_path, "ICA/b.PDF", fake_pdf("ica_kivra.txt"))
    _drop(tmp_path, "kopia.pdf", fake_pdf("coop_v1.txt"))       # same content as a.pdf
    _drop(tmp_path, "nyss.pdf", fake_pdf("coop_v2.txt"), age=0)  # still being copied
    _drop(tmp_path, "anteckning.txt", b"hej")

    info = logged_in.get("/api/import/files").json()["watch"]
    assert info["exists"] and info["dir"] == str(tmp_path)
    assert logged_in.post("/api/import/scan").json()["counts"] == {"ok": 2}
    assert len(logged_in.get("/api/receipts").json()) == 2
    # Nothing new: no work. Deleting a receipt in the app doesn't bring it back.
    assert logged_in.post("/api/import/scan").json()["counts"] == {}
    rid = logged_in.get("/api/receipts").json()[0]["id"]
    assert logged_in.delete(f"/api/receipts/{rid}").status_code == 200
    assert logged_in.post("/api/import/scan").json()["counts"] == {}
    assert len(logged_in.get("/api/receipts").json()) == 1
    # Settled file is picked up later; a changed file is read again.
    _drop(tmp_path, "nyss.pdf", fake_pdf("coop_v2.txt"))
    _drop(tmp_path, "ICA/b.PDF", fake_pdf("coop_v3.txt"))
    assert logged_in.post("/api/import/scan").json()["counts"] == {"ok": 2}


def test_watch_folder_notifies(logged_in, fake_pdf, tmp_path, monkeypatch):
    from vhd.services import notify, watcher

    sent = []
    monkeypatch.setattr(notify, "send", lambda user, title, message: sent.append((title, message)))
    _drop(tmp_path, "a.pdf", fake_pdf("coop_v1.txt"))
    _drop(tmp_path, "b.pdf", fake_pdf("ica_kivra.txt"))
    watcher.scan_once(tmp_path)
    assert len(sent) == 1
    title, message = sent[0]
    assert title == "2 nya kvitton"
    assert message.count(" kr") == 2
    watcher.scan_once(tmp_path)
    assert len(sent) == 1  # nothing new, no notification


def test_notification_settings(logged_in, monkeypatch):
    from vhd.services import notify

    assert logged_in.get("/api/notifications").json() == {"token": "", "user": "", "enabled": False}
    assert logged_in.post("/api/notifications/test").status_code == 400
    r = logged_in.put("/api/notifications", json={"token": " abc ", "user": "def"}).json()
    assert r == {"token": "abc", "user": "def", "enabled": True}
    sent = []
    monkeypatch.setattr(notify.urllib.request, "urlopen",
                        lambda url, data, timeout: sent.append(data) or __import__("io").BytesIO())
    assert logged_in.post("/api/notifications/test").status_code == 200
    assert b"token=abc" in sent[0] and b"user=def" in sent[0]
    assert logged_in.put("/api/notifications", json={"token": "", "user": ""}).json()["enabled"] is False


def test_watch_folder_off(logged_in):
    assert logged_in.get("/api/import/files").json()["watch"] is None
    assert logged_in.post("/api/import/scan").status_code == 400


def test_category_crud_and_rules(logged_in, fake_pdf):
    _upload(logged_in, fake_pdf("coop_v2.txt"))
    milk = logged_in.get("/api/products", params={"q": "mellanmj"}).json()["items"][0]
    assert milk["category_slug"] == "mejeri" and milk["category_source"] == "rule"
    cats = logged_in.get("/api/categories").json()
    mejeri = next(c for c in cats if c["slug"] == "mejeri")
    assert "MJÖLK" in mejeri["patterns"] and mejeri["products"] >= 1
    assert next(c for c in cats if c["slug"] == "hem")["patterns"] == []

    assert logged_in.post("/api/categories", json={"name": "Mjölk", "patterns": "(bad"}).status_code == 400
    r = logged_in.post("/api/categories", json={"name": "Mjölk & fil", "patterns": "mellanmj\n", "rule_order": 1})
    assert r.status_code == 200, r.text
    new = r.json()
    assert new["slug"] == "mjolk-fil" and new["changed"] >= 1
    milk = logged_in.get(f"/api/products/{milk['id']}").json()
    assert milk["category"] == "mjolk-fil"

    # Hand-picked categories are never touched by rules.
    logged_in.patch(f"/api/products/{milk['id']}", json={"category": "dryck"})
    logged_in.patch(f"/api/categories/{new['id']}", json={"patterns": "mellanmj\nfil"})
    assert logged_in.get(f"/api/products/{milk['id']}").json()["category"] == "dryck"

    assert logged_in.delete(f"/api/categories/{new['id']}").status_code == 200
    pant = next(c for c in cats if c["slug"] == "pant")
    assert logged_in.delete(f"/api/categories/{pant['id']}").status_code == 400
    ids = [c["id"] for c in reversed(cats)]
    assert logged_in.put("/api/categories/order", json={"ids": ids}).status_code == 200
    assert logged_in.get("/api/categories").json()[0]["id"] == ids[0]
    logged_in.put("/api/categories/order", json={"ids": ids[::-1]})


def test_factory_reset(logged_in, fake_pdf):
    _upload(logged_in, fake_pdf("coop_v1.txt"))
    logged_in.post("/api/categories", json={"name": "Extra"})
    assert logged_in.post("/api/auth/factory-reset", json={"password": "fel"}).status_code == 400
    assert logged_in.post("/api/auth/factory-reset", json={"password": "hemligt123"}).status_code == 200
    assert logged_in.get("/api/auth/status").json()["needs_setup"] is True
    logged_in.post("/api/auth/setup", json={"username": "anna", "password": "hemligt123"})
    assert logged_in.get("/api/receipts").json() == []
    slugs = [c["slug"] for c in logged_in.get("/api/categories").json()]
    assert "extra" not in slugs and "mejeri" in slugs
