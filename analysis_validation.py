"""Validation for the shared general-analysis payload."""

import math


RESPONSE_FIELDS = ("Top_Stock", "Worst_Stock", "Rising_Stock")
STOCK_FIELDS = (
    "symbol",
    "company_name",
    "count",
    "sentiment",
    "post",
    "price",
    "high",
    "low",
    "change",
    "percentage_change",
    "rsi",
    "GPT_Analysis",
)
MARKET_FIELDS = ("price", "high", "low", "change", "percentage_change", "rsi")
GPT_FIELDS = (
    "overview",
    "market_sentiment",
    "technical_analysis",
    "fundamental_analysis",
    "prediction",
    "Confidence Score",
)


def _is_finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_analysis_data(analysis, allow_missing_market_data=False):
    """Raise ValueError for invalid data; optionally allow null market values for fallback."""
    if not isinstance(analysis, dict):
        raise ValueError("analysis must be an object")

    response = analysis.get("response")
    if not isinstance(response, dict):
        raise ValueError("analysis.response must be an object")

    missing_response_fields = [field for field in RESPONSE_FIELDS if field not in response]
    if missing_response_fields:
        raise ValueError(
            "analysis.response is missing fields: " + ", ".join(missing_response_fields)
        )

    if not isinstance(analysis.get("last_updated"), str) or not analysis["last_updated"]:
        raise ValueError("analysis.last_updated must be a non-empty string")

    for category in RESPONSE_FIELDS:
        stock = response[category]
        if stock is None or stock == "None":
            continue
        if not isinstance(stock, dict):
            raise ValueError(f"analysis.response.{category} must be a stock object or None")

        missing_stock_fields = [field for field in STOCK_FIELDS if field not in stock]
        if missing_stock_fields:
            raise ValueError(
                f"analysis.response.{category} is missing fields: "
                + ", ".join(missing_stock_fields)
            )

        if not isinstance(stock["symbol"], str) or not stock["symbol"]:
            raise ValueError(f"analysis.response.{category}.symbol must be a non-empty string")
        if not (
            isinstance(stock["company_name"], str)
            and stock["company_name"]
            or allow_missing_market_data and stock["company_name"] is None
        ):
            raise ValueError(
                f"analysis.response.{category}.company_name must be a non-empty string"
            )
        if not isinstance(stock["post"], dict):
            raise ValueError(f"analysis.response.{category}.post must be an object")
        if not _is_finite_number(stock["count"]) or not _is_finite_number(stock["sentiment"]):
            raise ValueError(f"analysis.response.{category} has invalid sentiment data")

        for field in MARKET_FIELDS:
            if allow_missing_market_data and stock[field] is None:
                continue
            if not _is_finite_number(stock[field]):
                raise ValueError(
                    f"analysis.response.{category}.{field} is missing or not numeric"
                )

        gpt_analysis = stock["GPT_Analysis"]
        if not isinstance(gpt_analysis, dict):
            raise ValueError(f"analysis.response.{category}.GPT_Analysis must be an object")
        missing_gpt_fields = [field for field in GPT_FIELDS if field not in gpt_analysis]
        if missing_gpt_fields:
            raise ValueError(
                f"analysis.response.{category}.GPT_Analysis is missing fields: "
                + ", ".join(missing_gpt_fields)
            )
        if any(
            not isinstance(gpt_analysis[field], str) or not gpt_analysis[field]
            for field in GPT_FIELDS[:-1]
        ):
            raise ValueError(f"analysis.response.{category}.GPT_Analysis has empty text fields")
        if not _is_finite_number(gpt_analysis["Confidence Score"]):
            raise ValueError(
                f"analysis.response.{category}.GPT_Analysis.Confidence Score must be numeric"
            )

    return analysis
