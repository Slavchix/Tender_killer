from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any

from tender_killer.database import connect_database
from tender_killer.market_state import extract_market_state
from tender_killer.tender_metadata import normalize_customer_inn


def build_customer_history_profile(
    database_path: str | Path,
    tender: dict[str, Any],
    *,
    limit: int = 25,
    similar_limit: int = 6,
) -> dict[str, Any]:
    with connect_database(database_path) as connection:
        return build_customer_history_profile_from_connection(
            connection,
            tender,
            limit=limit,
            similar_limit=similar_limit,
        )


def build_customer_history_profile_from_connection(
    connection: sqlite3.Connection,
    tender: dict[str, Any],
    *,
    limit: int = 25,
    similar_limit: int = 6,
) -> dict[str, Any]:
    identity = customer_history_identity(tender)
    if identity["basis"] == "missing":
        return {
            "version": 1,
            "status": "needs_customer_identity",
            "identity": identity,
            "total": 0,
            "loaded_count": 0,
            "recent": [],
            "similar": [],
            "summary": _empty_summary(),
            "signals": ["У заказчика не найден ИНН или название для поиска истории."],
        }

    total = customer_history_count_from_connection(connection, tender)
    rows = customer_history_rows_from_connection(connection, tender, limit=max(limit, similar_limit, 1))
    recent = rows[: max(1, int(limit))]
    similar = _similar_items(rows, tender, max(1, int(similar_limit)))
    summary = _summary(rows, tender)
    signals = _signals(summary, total)

    return {
        "version": 1,
        "status": "ready" if rows else "empty",
        "identity": identity,
        "total": total,
        "loaded_count": len(rows),
        "recent": recent,
        "similar": similar,
        "summary": summary,
        "signals": signals,
    }


def customer_history_rows(
    database_path: str | Path,
    tender: dict[str, Any],
    *,
    limit: int = 25,
) -> list[dict[str, Any]]:
    with connect_database(database_path) as connection:
        return customer_history_rows_from_connection(connection, tender, limit=limit)


def customer_history_count_from_connection(connection: sqlite3.Connection, tender: dict[str, Any]) -> int:
    identity = customer_history_identity(tender)
    if identity["basis"] == "missing":
        return 0
    if identity["basis"] == "customer_inn":
        where = "customer_inn = ?"
        params: list[Any] = [identity["value"]]
    else:
        where = "customer = ? COLLATE NOCASE"
        params = [identity["value"]]
    row = connection.execute(
        f"""
        SELECT COUNT(*)
        FROM tenders
        WHERE {where}
          AND NOT (source = ? AND external_id = ?)
        """,
        [*params, str(tender.get("source") or ""), str(tender.get("external_id") or "")],
    ).fetchone()
    return int(row[0]) if row else 0


def customer_history_rows_from_connection(
    connection: sqlite3.Connection,
    tender: dict[str, Any],
    *,
    limit: int = 25,
) -> list[dict[str, Any]]:
    identity = customer_history_identity(tender)
    if identity["basis"] == "missing":
        return []
    if identity["basis"] == "customer_inn":
        where = "customer_inn = ?"
        params: list[Any] = [identity["value"]]
    else:
        where = "customer = ? COLLATE NOCASE"
        params = [identity["value"]]

    current_source = str(tender.get("source") or "")
    current_external_id = str(tender.get("external_id") or "")
    rows = connection.execute(
        f"""
        SELECT source, external_id, url, title, customer, customer_inn, price, status,
               status_normalized, law, category, okpd2, published_at, deadline_at,
               raw_payload_json, updated_at
        FROM tenders
        WHERE {where}
          AND NOT (source = ? AND external_id = ?)
        ORDER BY updated_at DESC, external_id DESC
        LIMIT ?
        """,
        [*params, current_source, current_external_id, max(1, int(limit))],
    ).fetchall()
    return [_row_to_history_item(row) for row in rows]


def customer_history_identity(tender: dict[str, Any]) -> dict[str, Any]:
    raw_payload = _raw_payload(tender)
    customer_inn = _normalize_inn(tender.get("customer_inn")) or normalize_customer_inn(raw_payload)
    if customer_inn:
        return {"basis": "customer_inn", "value": customer_inn, "label": f"ИНН {customer_inn}"}
    customer = _text(tender.get("customer"))
    if customer:
        return {"basis": "customer_name", "value": customer, "label": "название заказчика"}
    return {"basis": "missing", "value": "", "label": "нет идентификатора"}


def _row_to_history_item(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    raw_payload_json = item.pop("raw_payload_json", None)
    item["raw_payload"] = _json_object(raw_payload_json)
    item["market_state"] = extract_market_state(item)
    item.pop("raw_payload", None)
    return item


def _summary(items: list[dict[str, Any]], tender: dict[str, Any]) -> dict[str, Any]:
    prices = [_number(item.get("price")) for item in items]
    prices = [price for price in prices if price is not None]
    status_counts = Counter(str(item.get("status_normalized") or "unknown") for item in items)
    market_state_counts = Counter(
        str(item.get("market_state", {}).get("status") or "unknown")
        for item in items
    )
    source_counts = Counter(str(item.get("source") or "unknown") for item in items)
    median_price = median(prices) if prices else None
    current_price = _number(tender.get("price"))
    delta_percent = None
    if current_price is not None and median_price and median_price > 0:
        delta_percent = round(((current_price - median_price) / median_price) * 100, 2)
    return {
        "total_price": round(sum(prices), 2) if prices else None,
        "average_price": round(sum(prices) / len(prices), 2) if prices else None,
        "median_price": round(median_price, 2) if median_price is not None else None,
        "min_price": round(min(prices), 2) if prices else None,
        "max_price": round(max(prices), 2) if prices else None,
        "current_to_median_delta_percent": delta_percent,
        "status_counts": dict(status_counts),
        "market_state_counts": dict(market_state_counts),
        "source_counts": dict(source_counts),
        "active_count": status_counts.get("active", 0),
        "completed_count": status_counts.get("completed", 0),
        "no_participants_count": market_state_counts.get("no_participants", 0),
        "has_current_offer_count": market_state_counts.get("has_current_offer", 0),
    }


def _signals(summary: dict[str, Any], total: int) -> list[str]:
    signals: list[str] = []
    if total:
        signals.append(f"В локальной базе найдено {total} закупок этого заказчика.")
    no_participants_count = int(summary.get("no_participants_count") or 0)
    if no_participants_count:
        signals.append(f"{no_participants_count} закупок проходили без видимых участников.")
    delta = summary.get("current_to_median_delta_percent")
    if isinstance(delta, (int, float)):
        if abs(delta) < 0.01:
            signals.append("Текущая НМЦК примерно равна медиане истории.")
        else:
            direction = "выше" if delta > 0 else "ниже"
            signals.append(f"Текущая НМЦК на {abs(delta):.1f}% {direction} медианы истории.")
    return signals


def _similar_items(items: list[dict[str, Any]], tender: dict[str, Any], limit: int) -> list[dict[str, Any]]:
    current_tokens = _tokens(tender.get("title"))
    current_okpd2 = _text(tender.get("okpd2"))
    current_category = _text(tender.get("category"))
    scored: list[tuple[float, dict[str, Any]]] = []
    for item in items:
        score = _title_similarity(current_tokens, _tokens(item.get("title")))
        if current_okpd2 and str(item.get("okpd2") or "").startswith(current_okpd2[:5]):
            score += 0.25
        if current_category and current_category.casefold() == str(item.get("category") or "").casefold():
            score += 0.15
        if score <= 0:
            continue
        scored.append((score, {**item, "similarity_score": round(min(score, 1.0), 3)}))
    scored.sort(key=lambda pair: (pair[0], str(pair[1].get("updated_at") or "")), reverse=True)
    return [item for _, item in scored[:limit]]


def _title_similarity(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    overlap = left & right
    if not overlap:
        return 0.0
    coverage = len(overlap) / len(left)
    jaccard = len(overlap) / len(left | right)
    return coverage * 0.7 + jaccard * 0.3


def _tokens(value: Any) -> set[str]:
    stop_words = {
        "для",
        "или",
        "при",
        "под",
        "над",
        "без",
        "поставка",
        "оказание",
        "услуг",
        "работ",
        "нужд",
        "закупка",
        "товаров",
        "товара",
    }
    tokens: set[str] = set()
    for token in re.findall(r"[0-9A-Za-zА-Яа-яЁё]+", str(value or "").casefold().replace("ё", "е")):
        if len(token) < 3 or token in stop_words:
            continue
        tokens.add(token)
        if len(token) >= 5:
            tokens.add(token[:4])
            tokens.add(token[:5])
    return tokens


def _empty_summary() -> dict[str, Any]:
    return {
        "total_price": None,
        "average_price": None,
        "median_price": None,
        "min_price": None,
        "max_price": None,
        "current_to_median_delta_percent": None,
        "status_counts": {},
        "market_state_counts": {},
        "source_counts": {},
        "active_count": 0,
        "completed_count": 0,
        "no_participants_count": 0,
        "has_current_offer_count": 0,
    }


def _normalize_inn(value: Any) -> str | None:
    digits = re.sub(r"\D+", "", str(value or ""))
    return digits if len(digits) in {10, 12} else None


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value in (None, ""):
        return None
    try:
        number = float(str(value).replace(" ", "").replace(",", "."))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _text(value: Any) -> str:
    return str(value or "").strip()


def _json_object(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not isinstance(value, str) or not value.strip():
        return {}
    try:
        data = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _raw_payload(tender: dict[str, Any]) -> dict[str, Any]:
    raw_payload = tender.get("raw_payload")
    if isinstance(raw_payload, dict):
        return raw_payload
    return _json_object(tender.get("raw_payload_json"))
