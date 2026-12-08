from __future__ import annotations

from tender_killer.procedure_classification_service import classify_procurement_procedure


def test_moscow_quotation_session_is_small_purchase_mini_auction():
    result = classify_procurement_procedure(
        {
            "source": "moscow_supplier_portal",
            "url": "https://zakupki.mos.ru/auction/10206191",
            "raw_payload": {"methodName": "Котировочная сессия"},
        }
    )

    assert result["legal_method"] == "small_purchase"
    assert result["platform_mechanism"] == "mini_auction"
    assert result["procedure_group"] == "small_purchase"
    assert result["is_small_purchase"] is True
    assert result["is_formal_44fz_auction"] is False
    assert result["display_label"] == "Котировочная сессия"
    assert result["legal_method"] != "request_for_quotations_44fz"


def test_moscow_supplier_portal_offer_is_offer_selection_small_purchase():
    result = classify_procurement_procedure(
        {
            "source": "moscow",
            "url": "https://zakupki.mos.ru/tender/123",
            "raw_payload": {"purchaseMethod": "Оферта поставщика"},
        }
    )

    assert result["legal_method"] == "small_purchase"
    assert result["platform_mechanism"] == "offer_selection"
    assert result["procedure_group"] == "small_purchase"
    assert result["is_formal_44fz_auction"] is False


def test_mosreg_market_defaults_to_small_purchase():
    result = classify_procurement_procedure(
        {
            "source": "mosreg_market",
            "url": "https://market.mosreg.ru/Trade/ViewTrade/3668200",
            "raw_payload": {},
        }
    )

    assert result["legal_method"] == "small_purchase"
    assert result["procedure_group"] == "small_purchase"
    assert "МО" in result["display_label"] or "Малая закупка" in result["display_label"]


def test_formal_electronic_auction_wins_over_small_price():
    result = classify_procurement_procedure(
        {
            "source": "eis",
            "price": 500000,
            "raw_payload": {"procedureType": "Электронный аукцион"},
        }
    )

    assert result["legal_method"] == "auction_44fz"
    assert result["platform_mechanism"] == "electronic_auction"
    assert result["procedure_group"] == "competitive_44fz"
    assert result["is_formal_44fz_auction"] is True


def test_contest_44fz_is_competitive_procedure():
    result = classify_procurement_procedure(
        {
            "source": "eis",
            "raw_payload": {"methodName": "Открытый конкурс в электронной форме"},
        }
    )

    assert result["legal_method"] == "contest_44fz"
    assert result["procedure_group"] == "competitive_44fz"
    assert result["display_label"] == "Конкурс 44-ФЗ"


def test_request_for_quotations_is_not_mini_auction():
    result = classify_procurement_procedure(
        {
            "source": "eis",
            "raw_payload": {"methodName": "Запрос котировок в электронной форме"},
        }
    )

    assert result["legal_method"] == "request_for_quotations_44fz"
    assert result["platform_mechanism"] == "quote_request"
    assert result["procedure_group"] == "competitive_44fz"
    assert result["platform_mechanism"] != "mini_auction"


def test_moscow_quotation_session_does_not_become_request_for_quotations():
    result = classify_procurement_procedure(
        {
            "source": "moscow",
            "raw_payload": {
                "methodName": "Котировочная сессия",
                "description": "Не является запросом котировок в электронной форме",
            },
        }
    )

    assert result["legal_method"] == "small_purchase"
    assert result["platform_mechanism"] == "mini_auction"


def test_article_93_document_marks_sole_supplier_like():
    result = classify_procurement_procedure(
        {"source": "eis", "raw_payload": {}},
        documents=[
            {
                "name": "contract.txt",
                "text_content": "Контракт заключен на основании п. 4 ч. 1 ст. 93 Федерального закона №44-ФЗ.",
            }
        ],
    )

    assert result["is_sole_supplier_like"] is True
    assert result["basis_article"] == "44fz_article_93_part_1_point_4"
    assert result["legal_method"] == "sole_supplier_44fz"


def test_223fz_is_not_forced_into_44fz_method():
    result = classify_procurement_procedure(
        {
            "source": "commercial",
            "raw_payload": {"law": "223-ФЗ", "procedureType": "Закупка у субъектов малого предпринимательства"},
        }
    )

    assert result["legal_method"] == "commercial_or_223fz"
    assert result["procedure_group"] == "commercial_or_223fz"


def test_small_price_is_only_weak_signal():
    result = classify_procurement_procedure({"source": "unknown", "price": 500000, "raw_payload": {}})

    assert result["legal_method"] == "unknown"
    assert "price_small_weak_signal" in result["warnings"]
    assert any(item["source"] == "price_weak_signal" for item in result["evidence"])


def test_unknown_procedure_does_not_crash():
    result = classify_procurement_procedure({})

    assert result["legal_method"] == "unknown"
    assert result["platform_mechanism"] == "unknown"
    assert result["procedure_group"] == "unknown"
    assert result["confidence"] <= 0.2
