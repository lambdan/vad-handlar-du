"""Statistics. All dates are evaluated in Swedish local time."""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

TZ = ZoneInfo("Europe/Stockholm")
LOCAL = "(r.purchased_at AT TIME ZONE 'Europe/Stockholm')"
# Excludes bags and deposit lines from "product" stats like most bought.
NOT_GOODS = ("AND NOT EXISTS (SELECT 1 FROM products px JOIN categories cx ON cx.id = px.category_id "
             "WHERE px.id = l.product_id AND cx.slug IN ('pant', 'kassar'))")
HOUR_BUCKETS = [(0, 10, "före 10"), (10, 12, "10–12"), (12, 14, "12–14"), (14, 16, "14–16"),
                (16, 18, "16–18"), (18, 24, "18+")]


def _rows(db: Session, sql: str, **params) -> list[dict]:
    return [dict(r._mapping) for r in db.execute(text(sql), params)]


def _one(db: Session, sql: str, **params) -> dict:
    rows = _rows(db, sql, **params)
    return rows[0] if rows else {}


def _year_filter(year: int | None) -> str:
    return f"AND extract(year FROM {LOCAL}) = :year" if year else ""


def _ytd_cutoff(year: int | None) -> date | None:
    """For the current year, comparisons with last year use the same period."""
    today = datetime.now(TZ).date()
    if year == today.year:
        return today
    return None


def years(db: Session, user_id: int) -> list[int]:
    return [int(r["y"]) for r in _rows(db, f"""
        SELECT DISTINCT extract(year FROM {LOCAL}) AS y FROM receipts r
        WHERE r.user_id = :uid ORDER BY y DESC""", uid=user_id)]


def _totals(db: Session, user_id: int, year: int | None, until: date | None = None) -> dict:
    yf = _year_filter(year)
    if until is not None and year is not None:
        yf += f" AND {LOCAL}::date <= make_date(:year, {until.month}, {min(until.day, 28) if until.month == 2 else until.day})"
    t = _one(db, f"""
        SELECT count(*) AS visits, coalesce(sum(total_ore), 0) AS spent,
               coalesce(round(avg(total_ore)), 0) AS avg_basket,
               coalesce(percentile_cont(0.5) WITHIN GROUP (ORDER BY total_ore), 0) AS median_basket,
               min({LOCAL}) AS first, max({LOCAL}) AS last
        FROM receipts r WHERE r.user_id = :uid {yf}""", uid=user_id, year=year)
    saved = _one(db, f"""
        SELECT coalesce(-sum(d.amount_ore), 0) AS saved FROM line_discounts d
        JOIN receipt_lines l ON l.id = d.line_id JOIN receipts r ON r.id = l.receipt_id
        WHERE r.user_id = :uid AND NOT d.informational AND d.amount_ore < 0 {yf}""",
        uid=user_id, year=year)["saved"]
    saved += _one(db, f"""
        SELECT coalesce(-sum(a.amount_ore), 0) AS saved FROM receipt_adjustments a
        JOIN receipts r ON r.id = a.receipt_id
        WHERE r.user_id = :uid AND a.amount_ore < 0 {yf}""", uid=user_id, year=year)["saved"]
    t["saved"] = int(saved)
    t["median_basket"] = int(t["median_basket"])
    t["avg_basket"] = int(t["avg_basket"])
    t["spent"] = int(t["spent"])
    days = _period_days(year, t.get("first"), t.get("last"))
    t["per_week"] = round(t["visits"] / (days / 7), 1) if days else 0
    t["per_day"] = round(t["spent"] / days) if days else 0
    t.pop("first", None)
    t.pop("last", None)
    return t


def _period_days(year: int | None, first: datetime | None, last: datetime | None) -> int:
    if not first or not last:
        return 0
    if year:
        today = datetime.now(TZ).date()
        end = min(date(year, 12, 31), today) if year == today.year else date(year, 12, 31)
        return (end - date(year, 1, 1)).days + 1
    return (last.date() - first.date()).days + 1


def overview(db: Session, user_id: int, year: int | None) -> dict:
    yf = _year_filter(year)
    p = dict(uid=user_id, year=year)
    totals = _totals(db, user_id, year)
    cutoff = _ytd_cutoff(year)
    prev = _totals(db, user_id, year - 1, until=cutoff)["spent"] if year else 0
    period = "month" if year else "year"
    if year:
        periods = _rows(db, f"""
            SELECT extract(month FROM {LOCAL})::int AS period, s.chain, sum(r.total_ore) AS ore,
                   count(*) AS visits
            FROM receipts r JOIN stores s ON s.id = r.store_id
            WHERE r.user_id = :uid {yf} GROUP BY 1, 2 ORDER BY 1""", **p)
    else:
        periods = _rows(db, f"""
            SELECT extract(year FROM {LOCAL})::int AS period, s.chain, sum(r.total_ore) AS ore,
                   count(*) AS visits
            FROM receipts r JOIN stores s ON s.id = r.store_id
            WHERE r.user_id = :uid GROUP BY 1, 2 ORDER BY 1""", **p)
    series: dict[int, dict] = {}
    for row in periods:
        e = series.setdefault(row["period"], {"period": row["period"], "coop": 0, "ica": 0,
                                              "other": 0, "visits": 0})
        e[row["chain"] if row["chain"] in ("coop", "ica") else "other"] += int(row["ore"])
        e["visits"] += row["visits"]
    if year:
        for m in range(1, 13):
            series.setdefault(m, {"period": m, "coop": 0, "ica": 0, "other": 0, "visits": 0})
    stores = _rows(db, f"""
        SELECT s.id, s.name, s.chain, sum(r.total_ore)::bigint AS spent, count(*) AS visits,
               round(avg(r.total_ore))::bigint AS avg_basket
        FROM receipts r JOIN stores s ON s.id = r.store_id
        WHERE r.user_id = :uid {yf} GROUP BY s.id ORDER BY spent DESC""", **p)
    heat_rows = _rows(db, f"""
        SELECT extract(isodow FROM {LOCAL})::int AS dow, extract(hour FROM {LOCAL})::int AS hour,
               count(*) AS n
        FROM receipts r WHERE r.user_id = :uid {yf} GROUP BY 1, 2""", **p)
    heat = [[0] * len(HOUR_BUCKETS) for _ in range(7)]
    for row in heat_rows:
        b = next(i for i, (lo, hi, _) in enumerate(HOUR_BUCKETS) if lo <= row["hour"] < hi)
        heat[row["dow"] - 1][b] += row["n"]
    categories = _rows(db, f"""
        SELECT c.slug, coalesce(c.name, 'Okategoriserat') AS name, sum(l.net_ore)::bigint AS spent
        FROM receipt_lines l JOIN receipts r ON r.id = l.receipt_id
        JOIN products p ON p.id = l.product_id LEFT JOIN categories c ON c.id = p.category_id
        WHERE r.user_id = :uid {yf} GROUP BY c.slug, c.name ORDER BY spent DESC""", **p)
    uncategorized = _one(db, """
        SELECT count(*) AS n, (SELECT count(*) FROM products WHERE user_id = :uid) AS total
        FROM products WHERE user_id = :uid AND category_id IS NULL""", uid=user_id)
    review = _one(db, "SELECT count(*) AS n FROM receipts WHERE user_id = :uid AND status = 'review'",
                  uid=user_id)["n"]
    return {
        "year": year,
        "totals": totals,
        "previous_spent": int(prev),
        "previous_is_ytd": cutoff is not None,
        "period": period,
        "series": [series[k] for k in sorted(series)],
        "stores": stores,
        "heatmap": {"buckets": [b[2] for b in HOUR_BUCKETS], "rows": heat},
        "categories": categories,
        "uncategorized": uncategorized,
        "top_products": top_products(db, user_id, year, 8),
        "review_count": review,
    }


def top_products(db: Session, user_id: int, year: int | None, limit: int) -> list[dict]:
    yf = _year_filter(year)
    rows = _rows(db, f"""
        WITH lines AS (
            SELECT l.product_id, l.unit, l.unit_price_ore, l.net_ore, {LOCAL} AS at
            FROM receipt_lines l JOIN receipts r ON r.id = l.receipt_id
            WHERE r.user_id = :uid AND NOT l.is_deposit AND l.amount_ore <> 0 {yf}
        )
        SELECT p.id, p.name, c.name AS category, c.slug, count(*) AS times, sum(l.net_ore)::bigint AS spent,
               (array_agg(l.unit_price_ore ORDER BY l.at ASC))[1] AS first_price,
               (array_agg(l.unit_price_ore ORDER BY l.at DESC))[1] AS last_price
        FROM lines l JOIN products p ON p.id = l.product_id
        LEFT JOIN categories c ON c.id = p.category_id
        WHERE c.slug IS NULL OR c.slug NOT IN ('pant', 'kassar')
        GROUP BY p.id, p.name, c.name, c.slug ORDER BY times DESC, spent DESC LIMIT :lim""",
        uid=user_id, year=year, lim=limit)
    for r in rows:
        r.pop("slug")
        fp, lp = r.pop("first_price"), r.pop("last_price")
        r["price_change"] = round((lp - fp) / fp * 100, 1) if fp else None
    return rows


def recap(db: Session, user_id: int, year: int) -> dict:
    p = dict(uid=user_id, year=year)
    yf = _year_filter(year)
    totals = _totals(db, user_id, year)
    if not totals["visits"]:
        return {"year": year, "empty": True}
    prev = _totals(db, user_id, year - 1)
    fav = _one(db, f"""
        SELECT s.name, s.chain, count(*) AS visits, sum(r.total_ore)::bigint AS spent,
               mode() WITHIN GROUP (ORDER BY extract(isodow FROM {LOCAL})::int) AS usual_dow
        FROM receipts r JOIN stores s ON s.id = r.store_id
        WHERE r.user_id = :uid {yf} GROUP BY s.id ORDER BY visits DESC LIMIT 1""", **p)
    fav["share"] = round(fav["spent"] / totals["spent"] * 100) if totals["spent"] else 0
    fav["usual_dow_visits"] = _one(db, f"""
        SELECT count(*) AS n FROM receipts r JOIN stores s ON s.id = r.store_id
        WHERE r.user_id = :uid {yf} AND s.name = :store
          AND extract(isodow FROM {LOCAL}) = :dow""", **p, store=fav["name"],
        dow=fav["usual_dow"])["n"]
    most = _rows(db, f"""
        SELECT p.id, p.name, count(*) AS times, sum(l.qty) AS qty, min(l.unit) AS unit
        FROM receipt_lines l JOIN receipts r ON r.id = l.receipt_id JOIN products p ON p.id = l.product_id
        WHERE r.user_id = :uid AND NOT l.is_deposit AND l.amount_ore > 0 {NOT_GOODS} {yf}
        GROUP BY p.id ORDER BY times DESC LIMIT 3""", **p)
    for m in most:
        m["qty"] = float(m["qty"])
    biggest = _one(db, f"""
        SELECT r.id, r.total_ore, {LOCAL} AS at, s.name AS store,
               (SELECT count(*) FROM receipt_lines l WHERE l.receipt_id = r.id) AS items
        FROM receipts r JOIN stores s ON s.id = r.store_id
        WHERE r.user_id = :uid {yf} ORDER BY r.total_ore DESC LIMIT 1""", **p)
    climbers = _rows(db, f"""
        WITH x AS (
            SELECT l.product_id, l.unit, l.unit_price_ore, {LOCAL} AS at
            FROM receipt_lines l JOIN receipts r ON r.id = l.receipt_id
            WHERE r.user_id = :uid AND NOT l.is_deposit AND l.amount_ore > 0 {NOT_GOODS} {yf}
        ), agg AS (
            SELECT product_id, count(*) AS times,
                   (array_agg(unit_price_ore ORDER BY at ASC))[1] AS first_price,
                   (array_agg(unit_price_ore ORDER BY at DESC))[1] AS last_price
            FROM x GROUP BY product_id, unit HAVING count(*) >= 4
        )
        SELECT p.id, p.name, a.times, a.first_price, a.last_price,
               round((a.last_price - a.first_price)::numeric / a.first_price * 100, 1) AS change
        FROM agg a JOIN products p ON p.id = a.product_id
        WHERE a.first_price > 0 ORDER BY change DESC LIMIT 3""", **p)
    for c in climbers:
        c["change"] = float(c["change"])
    deal = _one(db, f"""
        SELECT d.label, count(*) AS times, -sum(d.amount_ore)::bigint AS saved
        FROM line_discounts d JOIN receipt_lines l ON l.id = d.line_id
        JOIN receipts r ON r.id = l.receipt_id
        WHERE r.user_id = :uid AND NOT d.informational AND d.amount_ore < 0 {yf}
        GROUP BY d.label ORDER BY saved DESC LIMIT 1""", **p)
    deposit = _one(db, f"""
        SELECT coalesce(sum(l.net_ore) FILTER (WHERE l.net_ore > 0), 0)::bigint AS paid,
               coalesce(-sum(l.net_ore) FILTER (WHERE l.net_ore < 0), 0)::bigint AS returned,
               count(*) FILTER (WHERE l.net_ore < 0) AS return_trips
        FROM receipt_lines l JOIN receipts r ON r.id = l.receipt_id
        WHERE r.user_id = :uid AND l.is_deposit {yf}""", **p)
    months = _rows(db, f"""
        SELECT extract(month FROM {LOCAL})::int AS month, sum(total_ore)::bigint AS spent,
               count(*) AS visits
        FROM receipts r WHERE r.user_id = :uid {yf} GROUP BY 1 ORDER BY 1""", **p)
    by_month = {m["month"]: m for m in months}
    months = [by_month.get(m, {"month": m, "spent": 0, "visits": 0}) for m in range(1, 13)]
    new_products = _rows(db, f"""
        WITH first_seen AS (
            SELECT l.product_id, min(r.purchased_at) AS first FROM receipt_lines l
            JOIN receipts r ON r.id = l.receipt_id WHERE r.user_id = :uid GROUP BY l.product_id
        )
        SELECT p.id, p.name, count(*) AS times
        FROM first_seen f JOIN products p ON p.id = f.product_id
        JOIN receipt_lines l ON l.product_id = p.id JOIN receipts r ON r.id = l.receipt_id
        WHERE extract(year FROM (f.first AT TIME ZONE 'Europe/Stockholm')) = :year {yf}
          AND NOT l.is_deposit AND l.amount_ore > 0 {NOT_GOODS}
        GROUP BY p.id ORDER BY times DESC""", **p)
    snacks = _one(db, f"""
        SELECT coalesce(sum(l.net_ore), 0)::bigint AS spent,
               coalesce(sum(l.net_ore) FILTER (WHERE extract(isodow FROM {LOCAL}) = 5), 0)::bigint
                 AS friday
        FROM receipt_lines l JOIN receipts r ON r.id = l.receipt_id
        JOIN products p ON p.id = l.product_id JOIN categories c ON c.id = p.category_id
        WHERE r.user_id = :uid AND c.slug = 'snacks-godis' {yf}""", **p)
    return {
        "year": year,
        "empty": False,
        "totals": totals,
        "previous": {"spent": prev["spent"], "visits": prev["visits"], "per_week": prev["per_week"]},
        "favorite_store": fav,
        "most_bought": most,
        "biggest_trip": biggest,
        "price_climbers": climbers,
        "best_deal": deal or None,
        "deposit": deposit,
        "months": months,
        "new_products": {"count": len(new_products),
                         "stuck": [n for n in new_products if n["times"] >= 3][:3]},
        "snacks": {
            "spent": snacks["spent"],
            "share": round(snacks["spent"] / totals["spent"] * 100, 1) if totals["spent"] else 0,
            "friday_share": round(snacks["friday"] / snacks["spent"] * 100) if snacks["spent"] else 0,
        },
    }
