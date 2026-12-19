import unittest
from unittest.mock import Mock, patch

import pandas as pd

import market_analysis


class MarketDataTests(unittest.TestCase):
    def setUp(self):
        market_analysis._stock_data_cache.clear()
        market_analysis._last_yfinance_request_at = 0.0
        self.addCleanup(market_analysis._stock_data_cache.clear)

    def test_reuses_recent_success_and_disables_download_threads(self):
        prices = pd.DataFrame(
            {
                "Open": [10.0, 11.0],
                "High": [12.0, 13.0],
                "Low": [9.0, 10.0],
                "Close": [11.0, 12.0],
            }
        )
        ticker = Mock()
        ticker.info = {"longName": "Example Company"}

        with (
            patch.object(market_analysis.yf, "download", return_value=prices) as download,
            patch.object(market_analysis.yf, "Ticker", return_value=ticker) as ticker_factory,
        ):
            first = market_analysis.get_stock_data("EXM", "1mo")
            second = market_analysis.get_stock_data("EXM", "1mo")

        self.assertEqual(first, second)
        download.assert_called_once_with(
            "EXM", period="1mo", progress=False, threads=False
        )
        ticker_factory.assert_called_once_with("EXM")

    def test_retries_explicit_rate_limit_with_backoff(self):
        prices = pd.DataFrame(
            {
                "Open": [10.0, 11.0],
                "High": [12.0, 13.0],
                "Low": [9.0, 10.0],
                "Close": [11.0, 12.0],
            }
        )
        ticker = Mock()
        ticker.info = {"longName": "Example Company"}

        with (
            patch.object(
                market_analysis.yf,
                "download",
                side_effect=[RuntimeError("Too Many Requests"), prices],
            ) as download,
            patch.object(market_analysis.yf, "Ticker", return_value=ticker),
            patch.object(market_analysis.time, "sleep") as sleep,
        ):
            result = market_analysis.get_stock_data("EXM", "1mo")

        self.assertEqual(result["company_name"], "Example Company")
        self.assertEqual(download.call_count, 2)
        sleep.assert_called_once_with(1)


if __name__ == "__main__":
    unittest.main()
