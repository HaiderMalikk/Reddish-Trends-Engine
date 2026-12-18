import importlib.util
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from upstash_blob import BlobError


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
        first = {"last_updated": "2020-01-01 00:00:00", "response": {"value": 1}}
        second = {"last_updated": "2020-01-02 00:00:00", "response": {"value": 2}}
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

    def test_failed_write_propagates_error(self):
        self.bucket.put.side_effect = RuntimeError("write failed")
        with self.assertRaisesRegex(RuntimeError, "write failed"):
            self.module.save_cached_analysis({"new": True})

    def test_blob_write_uses_json_and_disables_cdn_caching(self):
        self.module.save_cached_analysis({"new": True})
        self.bucket.put.assert_called_once_with(
            "cached_analysis.json", '{"new": true}',
            content_type="application/json", cache="no-store",
        )

    def test_missing_token_cannot_load_or_save(self):
        with patch.dict(os.environ, {"UPSTASH_BLOB_TOKEN": "", "VERCEL": "1"}):
            self.assertIsNone(self.module.load_cached_analysis())
            response = self.module.app.test_client().post(
                "/api/home", json={"request": {"type": "getgeneralanalysis"}}
            )
            self.assertEqual(response.status_code, 503)
            with self.assertRaisesRegex(RuntimeError, "UPSTASH_BLOB_TOKEN"):
                self.module.save_cached_analysis({"new": True})

    def test_manual_redo_runs_analysis(self):
        result = {"response": {"value": 1}}
        with patch.object(self.module, "perform_general_analysis", return_value=result) as analysis:
            response = self.module.app.test_client().post(
                "/api/home", json={"request": {"type": "redogeneralanalysis"}}
            )
        self.assertEqual(response.json, result)
        analysis.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()