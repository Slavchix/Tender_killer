from __future__ import annotations

import json
import re
from typing import Any

PROCEDURE_FIELD_KEYS = {
    "proceduretype",
    "procedure_type",
    "purchasetype",
    "purchase_type",
    "purchasemethod",
    "purchase_method",
    "method",
    "methodname",
    "method_name",
    "type",
    "typename",
    "type_name",
    "auctiontype",
    "auction_type",
    "tendertype",
    "tender_type",
    "tradetype",
    "trade_type",
    "sourcetype",
    "law",
    "legalbasis",
    "legal_basis",
    "basis",
    "placingway",
    "placing_way",
    "determinationmethod",
    "determination_method",
}


def classify_procurement_procedure(
    tender: dict[str, Any],
    documents: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    tender = tender if isinstance(tender, dict) else {}
    raw_payload = _raw_payload(tender)
    evidence: list[dict[str, str]] = []
    warnings: list[str] = []

    source = _text(tender.get("source"))
    url = _text(tender.get("url")) or _text(raw_payload.get("url"))
    source_family = _source_family(tender, raw_payload)
    raw_fields = _raw_procedure_fields(raw_payload)
    raw_method = _first_field_value(raw_fields, ("method", "methodName", "method_name", "purchaseMethod", "purchase_method"))
    raw_procedure_type = _first_field_value(
        raw_fields,
        ("procedureType", "procedure_type", "purchaseType", "purchase_type", "type", "typeName", "tradeType"),
    )

    if source:
        _add_evidence(evidence, "source", "source", source, "Источник закупки.")
    if source_family:
        _add_evidence(evidence, "source", "source_family", source_family, "Нормализованный источник.")
    if url:
        _add_evidence(evidence, "url", "url", url, "URL площадки.")

    signal_texts = _signal_texts(tender, raw_payload, raw_fields, documents or [])
    all_text = _join_normalized(text for _, _, text in signal_texts)
    raw_text = _join_normalized(text for source_name, _, text in signal_texts if source_name in {"raw_payload", "source", "url"})
    document_text = _join_normalized(text for source_name, _, text in signal_texts if source_name == "document")
    basis_article = _basis_article(all_text)
    law_basis = _law_basis(tender, raw_payload, all_text)

    price = _number(tender.get("price") or raw_payload.get("price") or raw_payload.get("InitialPrice"))
    if price is not None and price <= 600000:
        warnings.append("price_small_weak_signal")
        _add_evidence(
            evidence,
            "price_weak_signal",
            "price",
            _stringify(price),
            "НМЦК не выше 600 000 ₽; это только слабый признак и не решает классификацию.",
        )

    def finish(
        *,
        legal_method: str,
        platform_mechanism: str,
        procedure_group: str,
        display_label: str,
        short_label: str,
        tone: str,
        confidence: float,
        reason: str,
        is_small_purchase: bool | None = None,
        is_formal_44fz_auction: bool | None = None,
        is_sole_supplier_like: bool | None = None,
        extra_evidence: tuple[str, str, Any] | None = None,
        extra_warnings: tuple[str, ...] = (),
    ) -> dict[str, Any]:
        if extra_evidence is not None:
            source_name, field, value = extra_evidence
            _add_evidence(evidence, source_name, field, value, reason)
        for warning in extra_warnings:
            if warning not in warnings:
                warnings.append(warning)
        return {
            "version": 1,
            "legal_method": legal_method,
            "platform_mechanism": platform_mechanism,
            "procedure_group": procedure_group,
            "is_small_purchase": is_small_purchase,
            "is_formal_44fz_auction": is_formal_44fz_auction,
            "is_sole_supplier_like": is_sole_supplier_like,
            "law_basis": law_basis,
            "basis_article": basis_article,
            "raw_method": raw_method,
            "raw_procedure_type": raw_procedure_type,
            "display_label": display_label,
            "short_label": short_label,
            "tone": tone,
            "confidence": round(max(0.0, min(1.0, confidence)), 2),
            "evidence": evidence,
            "warnings": warnings,
        }

    quotation_session_signal = _has_phrase(all_text, "котировочная сессия") or (
        source_family == "moscow" and (_has_raw_value(raw_payload, "auctionId") or str(raw_payload.get("tradeType") or "") == "1")
    )
    if source_family == "moscow" and quotation_session_signal:
        return finish(
            legal_method="small_purchase",
            platform_mechanism="mini_auction",
            procedure_group="small_purchase",
            is_small_purchase=True,
            is_formal_44fz_auction=False,
            is_sole_supplier_like=False,
            display_label="Котировочная сессия",
            short_label="Котировка",
            tone="blue",
            confidence=0.95,
            reason="Котировочная сессия на портале малых закупок; это не запрос котировок 44-ФЗ.",
            extra_evidence=_best_evidence(signal_texts, "котировочная сессия") or ("raw_payload", "auctionId/tradeType", "quotation_session"),
        )

    if _has_phrase(all_text, "электронный аукцион") or _has_phrase(all_text, "аукцион в электронной форме"):
        return finish(
            legal_method="auction_44fz",
            platform_mechanism="electronic_auction",
            procedure_group="competitive_44fz",
            is_small_purchase=False,
            is_formal_44fz_auction=True,
            is_sole_supplier_like=False,
            display_label="Аукцион 44-ФЗ",
            short_label="Аукцион",
            tone="warning",
            confidence=0.95,
            reason="Найдено явное указание на полноценный электронный аукцион.",
            extra_evidence=_best_evidence(signal_texts, "электронный аукцион", "аукцион в электронной форме"),
        )

    if _has_phrase(all_text, "открытый конкурс") or _has_phrase(all_text, "конкурс в электронной форме"):
        return finish(
            legal_method="contest_44fz",
            platform_mechanism="electronic_auction",
            procedure_group="competitive_44fz",
            is_small_purchase=False,
            is_formal_44fz_auction=False,
            is_sole_supplier_like=False,
            display_label="Конкурс 44-ФЗ",
            short_label="Конкурс",
            tone="purple",
            confidence=0.94,
            reason="Найдено явное указание на конкурсную процедуру.",
            extra_evidence=_best_evidence(signal_texts, "открытый конкурс", "конкурс в электронной форме"),
        )

    if _has_phrase(all_text, "запрос котировок в электронной форме"):
        return finish(
            legal_method="request_for_quotations_44fz",
            platform_mechanism="quote_request",
            procedure_group="competitive_44fz",
            is_small_purchase=False,
            is_formal_44fz_auction=False,
            is_sole_supplier_like=False,
            display_label="Запрос котировок 44-ФЗ",
            short_label="Запрос котировок",
            tone="warning",
            confidence=0.94,
            reason="Найдено точное указание на запрос котировок в электронной форме.",
            extra_evidence=_best_evidence(signal_texts, "запрос котировок в электронной форме"),
        )

    if _has_phrase(all_text, "закупка у единственного поставщика") or _has_phrase(all_text, "единственный поставщик"):
        return finish(
            legal_method="sole_supplier_44fz",
            platform_mechanism="direct_offer",
            procedure_group="sole_supplier",
            is_small_purchase=False,
            is_formal_44fz_auction=False,
            is_sole_supplier_like=True,
            display_label="Единственный поставщик",
            short_label="Ед. поставщик",
            tone="green",
            confidence=0.9,
            reason="Найдено явное указание на закупку у единственного поставщика.",
            extra_evidence=_best_evidence(signal_texts, "закупка у единственного поставщика", "единственный поставщик"),
        )

    if basis_article:
        portal_like = source_family in {"moscow", "mosreg"} or _has_phrase(all_text, "электронный магазин")
        return finish(
            legal_method="small_purchase" if portal_like else "sole_supplier_44fz",
            platform_mechanism="catalog_purchase" if portal_like else "direct_offer",
            procedure_group="small_purchase" if portal_like else "sole_supplier",
            is_small_purchase=True if portal_like else False,
            is_formal_44fz_auction=False,
            is_sole_supplier_like=True,
            display_label="Малая закупка" if portal_like else "Единственный поставщик",
            short_label="Малая" if portal_like else "Ед. поставщик",
            tone="green",
            confidence=0.88,
            reason="Найдено основание статьи 93 44-ФЗ.",
            extra_evidence=_best_evidence(signal_texts, "ст. 93", "ст.93", "статьи 93", "статья 93", "п. 4", "пункт 4"),
            extra_warnings=("check_article_93_basis",),
        )

    if _has_223fz(all_text) and not _has_44fz(all_text):
        return finish(
            legal_method="commercial_or_223fz",
            platform_mechanism="unknown",
            procedure_group="commercial_or_223fz",
            is_small_purchase=None,
            is_formal_44fz_auction=False,
            is_sole_supplier_like=None,
            display_label="223-ФЗ / коммерческая процедура",
            short_label="223-ФЗ",
            tone="neutral",
            confidence=0.8,
            reason="Найдено указание на 223-ФЗ, без надежного 44-ФЗ типа.",
            extra_evidence=_best_evidence(signal_texts, "223-фз", "223 фз"),
        )

    if _has_phrase(all_text, "запрос котировок") and not _has_phrase(all_text, "котировочная сессия"):
        return finish(
            legal_method="request_for_quotations_44fz",
            platform_mechanism="quote_request",
            procedure_group="competitive_44fz",
            is_small_purchase=False,
            is_formal_44fz_auction=False,
            is_sole_supplier_like=False,
            display_label="Запрос котировок 44-ФЗ",
            short_label="Запрос котировок",
            tone="warning",
            confidence=0.68,
            reason="Найдено указание на запрос котировок без признака котировочной сессии.",
            extra_evidence=_best_evidence(signal_texts, "запрос котировок"),
            extra_warnings=("medium_confidence_quote_request",),
        )

    moscow_small_signal = (
        source_family == "moscow"
        and (
            any(
                _has_phrase(all_text, phrase)
                for phrase in (
                    "оферта",
                    "потребность",
                    "мини-аукцион",
                    "портал поставщиков",
                    "малая закупка",
                    "закупка малого объема",
                    "электронный магазин",
                )
            )
            or _has_raw_value(raw_payload, "needId")
            or _has_raw_value(raw_payload, "tenderId")
        )
    )
    if moscow_small_signal:
        mechanism = "catalog_purchase" if _has_phrase(all_text, "электронный магазин") else "offer_selection"
        return finish(
            legal_method="small_purchase",
            platform_mechanism=mechanism,
            procedure_group="small_purchase",
            is_small_purchase=True,
            is_formal_44fz_auction=False,
            is_sole_supplier_like=_has_phrase(all_text, "ст. 93") or _has_phrase(all_text, "статья 93"),
            display_label="Малая закупка",
            short_label="Малая",
            tone="green",
            confidence=0.82,
            reason="Найден признак малой закупки на портале поставщиков.",
            extra_evidence=_best_evidence(signal_texts, "оферта", "потребность", "портал поставщиков", "малая закупка")
            or ("raw_payload", "needId/tenderId", "portal_small_purchase"),
        )

    if source_family == "mosreg":
        mechanism = "mini_auction" if str(raw_payload.get("tradeType") or raw_payload.get("TradeType") or "") == "1" else "offer_selection"
        return finish(
            legal_method="small_purchase",
            platform_mechanism=mechanism,
            procedure_group="small_purchase",
            is_small_purchase=True,
            is_formal_44fz_auction=False,
            is_sole_supplier_like=False,
            display_label="Малая закупка МО",
            short_label="Малая МО",
            tone="green",
            confidence=0.72 if raw_text else 0.62,
            reason="Источник market.mosreg.ru по умолчанию считается электронной малой закупкой МО, если нет сильного признака иной процедуры.",
            extra_evidence=("source", "source_family", source_family),
            extra_warnings=("source_default_mosreg",),
        )

    return finish(
        legal_method="unknown",
        platform_mechanism="unknown",
        procedure_group="unknown",
        is_small_purchase=None,
        is_formal_44fz_auction=None,
        is_sole_supplier_like=None,
        display_label="Тип не определен",
        short_label="Не определено",
        tone="neutral",
        confidence=0.15 if evidence else 0.05,
        reason="Надежных признаков способа закупки не найдено.",
        extra_warnings=("procedure_type_unknown",),
    )


def _raw_payload(tender: dict[str, Any]) -> dict[str, Any]:
    payload = tender.get("raw_payload")
    if isinstance(payload, dict):
        return payload
    payload_json = tender.get("raw_payload_json")
    if isinstance(payload_json, str):
        try:
            parsed = json.loads(payload_json)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _source_family(tender: dict[str, Any], raw_payload: dict[str, Any]) -> str | None:
    value = _normalize_text(tender.get("source_family"))
    if value:
        return value
    source = _normalize_text(tender.get("source"))
    url = _normalize_text(tender.get("url") or raw_payload.get("url") or raw_payload.get("href"))
    if source in {"moscow", "zakupki_mos", "moscow_supplier_portal"} or "zakupki.mos.ru" in url:
        return "moscow"
    if source in {"mosreg", "mosreg_market", "market_mosreg"} or "market.mosreg.ru" in url:
        return "mosreg"
    if "zakupki.gov.ru" in url:
        return "eis"
    return source or None


def _raw_procedure_fields(raw_payload: dict[str, Any]) -> list[tuple[str, Any]]:
    fields: list[tuple[str, Any]] = []
    for path, value in _flatten_payload(raw_payload):
        key = path.rsplit(".", 1)[-1]
        if _procedure_key(key):
            fields.append((path, value))
    return fields


def _flatten_payload(value: Any, prefix: str = "") -> list[tuple[str, Any]]:
    if isinstance(value, dict):
        fields: list[tuple[str, Any]] = []
        for key, item in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            fields.extend(_flatten_payload(item, path))
        return fields
    if isinstance(value, list):
        fields = []
        for index, item in enumerate(value[:20]):
            fields.extend(_flatten_payload(item, f"{prefix}[{index}]"))
        return fields
    if isinstance(value, (str, int, float, bool)) and prefix:
        return [(prefix, value)]
    return []


def _procedure_key(key: str) -> bool:
    normalized = re.sub(r"[^a-z0-9_]+", "", str(key).casefold())
    compact = normalized.replace("_", "")
    return normalized in PROCEDURE_FIELD_KEYS or compact in {item.replace("_", "") for item in PROCEDURE_FIELD_KEYS}


def _first_field_value(fields: list[tuple[str, Any]], preferred_keys: tuple[str, ...]) -> str | None:
    preferred = {key.casefold().replace("_", "") for key in preferred_keys}
    for field, value in fields:
        key = field.rsplit(".", 1)[-1].casefold().replace("_", "")
        if key in preferred and _text(value):
            return _text(value)
    for _, value in fields:
        if _text(value):
            return _text(value)
    return None


def _signal_texts(
    tender: dict[str, Any],
    raw_payload: dict[str, Any],
    raw_fields: list[tuple[str, Any]],
    documents: list[dict[str, Any]],
) -> list[tuple[str, str, str]]:
    signals: list[tuple[str, str, str]] = []
    for field in ("source", "source_family", "procedure_type", "law", "title", "status", "url"):
        value = tender.get(field)
        if _text(value):
            signals.append(("source" if field in {"source", "source_family"} else "raw_payload", field, str(value)))
    for field, value in raw_fields:
        if _text(value):
            signals.append(("raw_payload", field, str(value)))
    for field, value in _flatten_payload(raw_payload):
        if _text(value):
            signals.append(("raw_payload", field, str(value)))
    for index, document in enumerate(documents):
        if not isinstance(document, dict):
            continue
        for field in ("name", "document_type", "text_content", "text", "content", "fragment", "source_context"):
            value = document.get(field)
            if _text(value):
                signals.append(("document", f"documents[{index}].{field}", str(value)))
        raw = document.get("raw_payload")
        if isinstance(raw, dict):
            for field, value in _flatten_payload(raw, f"documents[{index}].raw_payload"):
                if _text(value):
                    signals.append(("document", field, str(value)))
    return signals


def _law_basis(tender: dict[str, Any], raw_payload: dict[str, Any], all_text: str) -> str | None:
    law = _text(tender.get("law")) or _text(raw_payload.get("law")) or _text(raw_payload.get("federalLawName"))
    if law:
        if "223" in re.sub(r"\D+", "", law):
            return "223-ФЗ"
        if "44" in re.sub(r"\D+", "", law):
            return "44-ФЗ"
    if _has_223fz(all_text):
        return "223-ФЗ"
    if _has_44fz(all_text):
        return "44-ФЗ"
    return None


def _basis_article(text: str) -> str | None:
    if not _has_article_93(text):
        return None
    if re.search(r"(п\.?\s*4|пункт\s*4).{0,50}(ч\.?\s*1|част[ьи]\s*1).{0,50}(ст\.?\s*93|стат[ьяеи]+\s*93)", text):
        return "44fz_article_93_part_1_point_4"
    if re.search(r"(п\.?\s*5|пункт\s*5).{0,50}(ч\.?\s*1|част[ьи]\s*1).{0,50}(ст\.?\s*93|стат[ьяеи]+\s*93)", text):
        return "44fz_article_93_part_1_point_5"
    if re.search(r"(ч\.?\s*12|част[ьи]\s*12).{0,50}(ст\.?\s*93|стат[ьяеи]+\s*93)", text):
        return "44fz_article_93_part_12"
    return "44fz_article_93"


def _has_article_93(text: str) -> bool:
    return bool(re.search(r"(ст\.?\s*93|стат[ьяеи]+\s*93)", text))


def _has_223fz(text: str) -> bool:
    return bool(re.search(r"223\s*[- ]?\s*фз", text))


def _has_44fz(text: str) -> bool:
    return bool(re.search(r"44\s*[- ]?\s*фз", text)) or _has_article_93(text)


def _best_evidence(signals: list[tuple[str, str, str]], *phrases: str) -> tuple[str, str, str] | None:
    normalized_phrases = [_normalize_text(phrase) for phrase in phrases]
    for source_name, field, value in signals:
        normalized_value = _normalize_text(value)
        if any(phrase and phrase in normalized_value for phrase in normalized_phrases):
            return source_name, field, _compact_value(value)
    return None


def _has_phrase(text: str, phrase: str) -> bool:
    return _normalize_text(phrase) in text


def _has_raw_value(raw_payload: dict[str, Any], key: str) -> bool:
    value = raw_payload.get(key)
    return value is not None and str(value).strip() not in {"", "None", "null"}


def _join_normalized(values: Any) -> str:
    return _normalize_text(" ".join(str(value) for value in values if _text(value)))


def _normalize_text(value: Any) -> str:
    text = str(value or "").casefold().replace("ё", "е")
    text = text.replace("№", " ")
    return re.sub(r"\s+", " ", text).strip()


def _text(value: Any) -> str | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    return text or None


def _number(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        number = float(str(value).replace(" ", "").replace(",", "."))
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _add_evidence(
    evidence: list[dict[str, str]],
    source: str,
    field: str,
    value: Any,
    reason: str,
) -> None:
    item = {
        "source": source,
        "field": str(field),
        "value": _compact_value(value),
        "reason": reason,
    }
    if item not in evidence:
        evidence.append(item)


def _compact_value(value: Any, limit: int = 220) -> str:
    text = _stringify(value)
    return text if len(text) <= limit else f"{text[:limit - 1]}…"


def _stringify(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)
