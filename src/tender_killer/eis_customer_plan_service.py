from __future__ import annotations

import json
import re
from datetime import date
from typing import Any
from urllib.parse import urlencode

from tender_killer.tender_metadata import normalize_customer_inn
from tender_killer.tender_metadata import normalize_law

EIS_ORDERPLAN_SEARCH_URL = "https://zakupki.gov.ru/epz/orderplan/search/results.html"


def build_eis_customer_plan_reference(
    tender: dict[str, Any],
    *,
    years: tuple[int, ...] | None = None,
) -> dict[str, Any]:
    raw_payload = _raw_payload(tender)
    customer_inn = _official_inn(tender.get("customer_inn")) or normalize_customer_inn(raw_payload)
    customer_name = _text(tender.get("customer"))
    law = _text(tender.get("law")) or normalize_law(raw_payload)
    plan_years = years or _default_years()
    links = _links(customer_inn=customer_inn, years=plan_years)

    return {
        "version": 1,
        "source": "eis",
        "status": "ready" if customer_inn else "needs_customer_inn",
        "network_fetch_enabled": False,
        "identity": {
            "customer_inn": customer_inn,
            "customer_name": customer_name,
            "law": law,
        },
        "years": list(plan_years),
        "links": links,
        "coverage": {
            "customer_plan_search": bool(customer_inn),
            "plan_positions_import": False,
        },
        "note": "Официальный поиск ЕИС по ИНН заказчика. Автоматический импорт планов пока выключен.",
    }


def _links(*, customer_inn: str | None, years: tuple[int, ...]) -> list[dict[str, Any]]:
    if not customer_inn:
        return []
    return [
        {
            "id": f"eis_customer_plans_{year}",
            "kind": "customer_purchase_plans",
            "label": f"Планы {year}",
            "year": year,
            "url": _orderplan_url(customer_inn=customer_inn, year=year),
            "manual": True,
        }
        for year in years
    ]


def _orderplan_url(*, customer_inn: str, year: int) -> str:
    return f"{EIS_ORDERPLAN_SEARCH_URL}?{urlencode(_orderplan_params(customer_inn=customer_inn, year=year))}"


def _orderplan_params(*, customer_inn: str, year: int) -> dict[str, str]:
    return {
        "searchString": customer_inn,
        "morphology": "on",
        "search-filter": "Дате размещения",
        "structuredCheckBox": "on",
        "structured": "true",
        "notStructured": "false",
        "fz44": "on",
        "fz223": "on",
        "actualPeriodRangeYearFrom": str(year),
        "sortBy": "BY_MODIFY_DATE",
        "pageNumber": "1",
        "sortDirection": "false",
        "recordsPerPage": "_10",
        "showLotsInfoHidden": "false",
        "searchType": "false",
    }


def _default_years() -> tuple[int, int]:
    current_year = date.today().year
    return current_year, current_year + 1


def _official_inn(value: Any) -> str | None:
    digits = re.sub(r"\D+", "", str(value or ""))
    return digits if len(digits) in {10, 12} else None


def _text(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _raw_payload(tender: dict[str, Any]) -> dict[str, Any]:
    raw_payload = tender.get("raw_payload")
    if isinstance(raw_payload, dict):
        return raw_payload
    raw_payload_json = tender.get("raw_payload_json")
    if isinstance(raw_payload_json, str) and raw_payload_json.strip():
        try:
            data = json.loads(raw_payload_json)
        except json.JSONDecodeError:
            return {}
        return data if isinstance(data, dict) else {}
    return {}
