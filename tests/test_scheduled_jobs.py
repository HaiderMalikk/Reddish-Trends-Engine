import asyncio
import sys
import types
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import scheduled_jobs
from vercel.schedules import ScheduleMetadata, get_registered_schedules


class ScheduledAnalysisTests(unittest.TestCase):
    def test_schedule_runs_analysis(self):
        job = next(job for job in get_registered_schedules() if job.func is scheduled_jobs.refresh_analysis)
        self.assertEqual(str(job.cron), "0 0 * * *")
        self.assertEqual(job.timezone, "America/New_York")

        analysis = Mock()
        fake_main = types.ModuleType("main")
        fake_main.perform_general_analysis = analysis
        metadata = ScheduleMetadata(
            schedule_id="test-schedule",
            execution_id="test-execution",
            name="analysis.refresh_analysis",
            namespace="default",
            scheduled_at=datetime.now(timezone.utc),
            source="static",
            expression="0 0 * * *",
        )

        with patch.dict(sys.modules, {"main": fake_main}):
            asyncio.run(job.run(metadata))
        analysis.assert_called_once_with()

    def test_analysis_errors_are_not_suppressed(self):
        fake_main = types.ModuleType("main")
        fake_main.perform_general_analysis = Mock(side_effect=RuntimeError("analysis failed"))
        with patch.dict(sys.modules, {"main": fake_main}):
            with self.assertRaisesRegex(RuntimeError, "analysis failed"):
                scheduled_jobs.refresh_analysis()


if __name__ == "__main__":
    unittest.main()