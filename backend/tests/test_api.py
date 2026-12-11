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
    assert client.get("/api/auth/me").json()["is_admin"] is True
    assert client.post("/api/auth/setup", json={"username": "b", "password": "hemligt123"}).status_code == 403
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"username": "anna", "password": "fel"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "ANNA", "password": "hemligt123"}).status_code == 200


def test_csrf_header_required(logged_in):
    r = logged_in.post("/api/auth/logout", headers={"X-Requested-With": ""})
    assert r.status_code == 403


def test_users_are_isolated(logged_in, fake_pdf):
    _upload(logged_in, fake_pdf("coop_v2.txt"))
    assert logged_in.post("/api/users", json={"username": "bert", "password": "hemligt123"}).status_code == 200
    logged_in.post("/api/auth/logout")
    logged_in.post("/api/auth/login", json={"username": "bert", "password": "hemligt123"})
    assert logged_in.get("/api/receipts").json() == []
    assert logged_in.get("/api/users").status_code == 403
    # Same file for another user is fine.
    assert _upload(logged_in, fake_pdf("coop_v2.txt"))[0]["status"] == "ok"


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


def test_unknown_format_without_ai_fails(logged_in, monkeypatch):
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


def test_unknown_format_goes_through_ai_worker(logged_in, monkeypatch):
    """Unknown layout -> queued -> worker parses with the (mocked) LLM -> checked against total."""
    from datetime import datetime
    from decimal import Decimal
    from zoneinfo import ZoneInfo

    from vhd.parsing.model import Line, ParsedReceipt
    from vhd.services import ai, importer, worker

    monkeypatch.setattr(importer, "pdf_to_text", lambda data: "Lidl Testby\nOkänt format\nSUMMA 45,00")
    monkeypatch.setattr(ai, "available", lambda: True)
    seen = {}

    def fake_llm(text, url, model):
        seen["text"] = text
        r = ParsedReceipt("llm", "other", "Lidl Testby", "L-1",
                          datetime(2026, 5, 1, 12, 0, tzinfo=ZoneInfo("Europe/Stockholm")), Decimal("45.00"))
        r.lines = [Line("BRÖD", Decimal("25.00")), Line("MJÖLK", Decimal("20.00"))]
        r.reconcile()
        return r

    monkeypatch.setattr(importer, "parse_llm", fake_llm)
    res = _upload(logged_in, b"%PDF-1.4 z")
    assert res[0]["status"] == "queued"
    assert worker.run_once() is True
    assert "Okänt format" in seen["text"]
    files = logged_in.get("/api/import/files").json()["files"]
    assert files[0]["status"] == "done" and files[0]["receipt_status"] == "ok"
    detail = logged_in.get(f"/api/receipts/{files[0]['receipt_id']}").json()
    assert detail["format"] == "llm" and detail["format_label"] == "Tolkat av AI"
