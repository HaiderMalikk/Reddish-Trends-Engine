import importlib.util
import json
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, call, patch

from upstash_blob import BlobError


def valid_analysis(timestamp="2020-01-01 00:00:00"):
    return {
        "last_updated": timestamp,
        "response": {
            "Top_Stock": "None",
            "Worst_Stock": "None",
            "Rising_Stock": "None",
        },
    }


def degraded_analysis():
    analysis = valid_analysis()
    analysis["response"]["Top_Stock"] = {
        "symbol": "$EXM",
        "company_name": None,
        "count": 2,
        "sentiment": 1.5,
        "post": {},
        "price": None,
        "high": None,
        "low": None,
        "change": None,
        "percentage_change": None,
        "rsi": None,
        "GPT_Analysis": {
            "overview": "Overview",
            "market_sentiment": "Sentiment",
            "technical_analysis": "Technical",
            "fundamental_analysis": "Fundamental",
            "prediction": "Prediction",
            "Confidence Score": 70,
        },
    }
    return analysis


def load_app():
    market = types.ModuleType("market_sentiment_analysis")
    market.run_general_analysis = Mock()
    market.run_specific_stock_analysis = Mock()
    processing = types.ModuleType("data_processing")
    processing.get_top_stock = Mock()
    processing.get_worst_stock = Mock()
    processing.get_rising_stock = Mock()
    gpt = types.ModuleType("gpt_processing")
    gpt.analyze_stock_data_with_gpt = Mock()
    spec = importlib.util.spec_from_file_location(
        "cache_test_main", Path(__file__).resolve().parents[1] / "main.py"
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {
        "market_sentiment_analysis": market,
        "data_processing": processing,
        "gpt_processing": gpt,
    }):
        spec.loader.exec_module(module)
    return module


class AnalysisCacheTests(unittest.TestCase):
    def setUp(self):
        self.module = load_app()
        self.module.app.testing = True
        self.bucket = MagicMock()
        manager = MagicMock()
        manager.__enter__.return_value = self.bucket
        self.bucket_patch = patch("upstash_blob.Bucket.from_env", return_value=manager)
        self.bucket_patch.start()
        self.addCleanup(self.bucket_patch.stop)
        self.environment = patch.dict(os.environ, {"UPSTASH_BLOB_TOKEN": "test"})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def test_requests_read_latest_blob_even_when_old(self):
        first = valid_analysis("2020-01-01 00:00:00")
        second = valid_analysis("2020-01-02 00:00:00")
        self.bucket.get.return_value.json.side_effect = [first, second]
        payload = {"request": {"type": "getgeneralanalysis"}}
        with patch.object(self.module, "perform_general_analysis") as analysis:
            client = self.module.app.test_client()
            self.assertEqual(client.post("/api/home", json=payload).json, first)
            self.assertEqual(client.post("/api/home", json=payload).json, second)
            analysis.assert_not_called()

    def test_missing_blob_returns_unavailable(self):
        self.bucket.get.side_effect = BlobError("not_found")
        with patch.object(self.module, "perform_general_analysis") as analysis:
            response = self.module.app.test_client().post(
                "/api/home", json={"request": {"type": "getgeneralanalysis"}}
            )
            self.assertEqual(response.status_code, 503)
            analysis.assert_not_called()

    def test_blob_failure_or_invalid_data_returns_unavailable(self):
        for result in (BlobError("forbidden"), {"unexpected": True}):
            with self.subTest(result=result):
                self.bucket.get.reset_mock(side_effect=True, return_value=True)
                if isinstance(result, Exception):
                    self.bucket.get.side_effect = result
                else:
                    self.bucket.get.return_value.json.return_value = result
                self.assertIsNone(self.module.load_cached_analysis())

    def test_invalid_latest_analysis_falls_back_to_last_good_blob(self):
        good = valid_analysis()
        self.bucket.get.side_effect = [
            Mock(json=Mock(return_value={"response": {}})),
            Mock(json=Mock(return_value=good)),
        ]
        self.assertEqual(self.module.load_cached_analysis(), good)
        self.assertEqual(
            [call.args[0] for call in self.bucket.get.call_args_list],
            ["cached_analysis.json", "last_good_analysis.json"],
        )

    def test_uses_structurally_complete_cache_as_marked_degraded_fallback(self):
        cached = degraded_analysis()
        self.bucket.get.side_effect = [
            Mock(json=Mock(return_value=cached)),
            BlobError("not_found"),
        ]
        result = self.module.load_cached_analysis()
        self.assertEqual(result["analysis_status"], "degraded_fallback")
        self.assertIsNone(result["response"]["Top_Stock"]["price"])
        self.assertNotIn("analysis_status", cached)

    def test_failed_write_propagates_error(self):
        self.bucket.put.side_effect = RuntimeError("write failed")
        with self.assertRaisesRegex(RuntimeError, "write failed"):
            self.module.save_cached_analysis(valid_analysis())

    def test_blob_write_uses_json_and_disables_cdn_caching(self):
        analysis = valid_analysis()
        self.module.save_cached_analysis(analysis)
        self.assertEqual(
            self.bucket.put.call_args_list,
            [
                call(
                    "last_good_analysis.json",
                    json.dumps(analysis),
                    content_type="application/json",
                    cache="no-store",
                ),
                call(
                    "cached_analysis.json",
                    json.dumps(analysis),
                    content_type="application/json",
                    cache="no-store",
                ),
            ],
        )

    def test_missing_token_cannot_load_or_save(self):
        with patch.dict(os.environ, {"UPSTASH_BLOB_TOKEN": "", "VERCEL": "1"}):
            self.assertIsNone(self.module.load_cached_analysis())
            response = self.module.app.test_client().post(
                "/api/home", json={"request": {"type": "getgeneralanalysis"}}
            )
            self.assertEqual(response.status_code, 503)
            with self.assertRaisesRegex(RuntimeError, "UPSTASH_BLOB_TOKEN"):
                self.module.save_cached_analysis(valid_analysis())

    def test_manual_redo_runs_analysis(self):
        result = {"response": {"value": 1}}
        with patch.object(self.module, "perform_general_analysis", return_value=result) as analysis:
            response = self.module.app.test_client().post(
                "/api/home", json={"request": {"type": "redogeneralanalysis"}}
            )
        self.assertEqual(response.json, result)
        analysis.assert_called_once_with()

    def test_invalid_fresh_analysis_returns_last_good_without_overwriting(self):
        previous = valid_analysis()
        with (
            patch.object(self.module, "_create_general_analysis", return_value={"response": {}}),
            patch.object(self.module, "load_cached_analysis", return_value=previous),
            patch.object(self.module, "save_cached_analysis") as save,
        ):
            result = self.module.perform_general_analysis()
        self.assertEqual(result, previous)
        save.assert_not_called()


if __name__ == "__main__":
    unittest.main()