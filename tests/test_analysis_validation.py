import unittest

from analysis_validation import validate_analysis_data


def valid_stock():
    return {
        "symbol": "$EXM",
        "company_name": "Example Company",
        "count": 2,
        "sentiment": 1.5,
        "post": {},
        "price": 12.0,
        "high": 13.0,
        "low": 11.0,
        "change": 1.0,
        "percentage_change": 9.1,
        "rsi": 55.0,
        "GPT_Analysis": {
            "overview": "Overview",
            "market_sentiment": "Sentiment",
            "technical_analysis": "Technical",
            "fundamental_analysis": "Fundamental",
            "prediction": "Prediction",
            "Confidence Score": 70,
        },
    }


class AnalysisValidationTests(unittest.TestCase):
    def test_accepts_complete_analysis(self):
        analysis = {
            "last_updated": "2026-12-19 12:00:00",
            "response": {
                "Top_Stock": valid_stock(),
                "Worst_Stock": "None",
                "Rising_Stock": "None",
            },
        }
        self.assertIs(validate_analysis_data(analysis), analysis)

    def test_rejects_missing_result_category(self):
        with self.assertRaisesRegex(ValueError, "Rising_Stock"):
            validate_analysis_data(
                {
                    "last_updated": "2026-12-19 12:00:00",
                    "response": {"Top_Stock": "None", "Worst_Stock": "None"},
                }
            )

    def test_rejects_missing_yfinance_values(self):
        stock = valid_stock()
        stock["price"] = None
        with self.assertRaisesRegex(ValueError, "price"):
            validate_analysis_data(
                {
                    "last_updated": "2026-12-19 12:00:00",
                    "response": {
                        "Top_Stock": stock,
                        "Worst_Stock": "None",
                        "Rising_Stock": "None",
                    },
                }
            )

    def test_allows_nullable_market_values_only_for_degraded_reads(self):
        stock = valid_stock()
        stock["price"] = None
        stock["company_name"] = None
        analysis = {
            "last_updated": "2026-12-19 12:00:00",
            "response": {
                "Top_Stock": stock,
                "Worst_Stock": "None",
                "Rising_Stock": "None",
            },
        }
        self.assertIs(
            validate_analysis_data(analysis, allow_missing_market_data=True), analysis
        )
        del stock["price"]
        with self.assertRaisesRegex(ValueError, "price"):
            validate_analysis_data(analysis, allow_missing_market_data=True)


if __name__ == "__main__":
    unittest.main()
