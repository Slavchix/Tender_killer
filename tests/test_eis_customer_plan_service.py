from __future__ import annotations

from tender_killer.eis_customer_plan_service import build_eis_customer_plan_reference


def test_build_eis_customer_plan_reference_prepares_official_eis_links() -> None:
    reference = build_eis_customer_plan_reference(
        {
            "customer": "School",
            "customer_inn": "5047152960",
            "law": "44-ФЗ",
        },
        years=(2026, 2027),
    )

    assert reference["version"] == 1
    assert reference["status"] == "ready"
    assert reference["network_fetch_enabled"] is False
    assert reference["identity"] == {
        "customer_inn": "5047152960",
        "customer_name": "School",
        "law": "44-ФЗ",
    }
    assert reference["years"] == [2026, 2027]
    assert [link["id"] for link in reference["links"]] == [
        "eis_customer_plans_2026",
        "eis_customer_plans_2027",
    ]
    assert "orderplan/search/results.html" in reference["links"][0]["url"]
    assert "searchString=5047152960" in reference["links"][0]["url"]
    assert "actualPeriodRangeYearFrom=2026" in reference["links"][0]["url"]
    assert "fz44=on" in reference["links"][0]["url"]
    assert "fz223=on" in reference["links"][0]["url"]
    assert reference["coverage"] == {
        "customer_plan_search": True,
        "plan_positions_import": False,
    }


def test_build_eis_customer_plan_reference_requires_customer_inn() -> None:
    reference = build_eis_customer_plan_reference(
        {
            "customer": "School",
            "title": "Paper supply",
        },
        years=(2026,),
    )

    assert reference["status"] == "needs_customer_inn"
    assert reference["identity"]["customer_inn"] is None
    assert reference["links"] == []
    assert reference["coverage"]["customer_plan_search"] is False
