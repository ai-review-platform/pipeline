import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "report", Path(__file__).resolve().parents[1] / "actions/quality-report/report.py"
)
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.check = {"need": "lint", "job": "Lint", "step": "ESLint",
                      "label": "ESLint", "output": "eslint", "restore": "Restore ESLint result",
                      "artifact": "frontend-eslint-report"}
        self.job = {"name": "ci / Lint", "html_url": "https://example.test/job/1",
                    "conclusion": "success", "steps": [
                        {"name": "ESLint", "conclusion": "success",
                         "started_at": "2026-01-01T00:00:00Z",
                         "completed_at": "2026-01-01T00:00:02Z"},
                        {"name": "Restore ESLint result", "conclusion": "success",
                         "started_at": "2026-01-01T00:00:00Z",
                         "completed_at": "2026-01-01T00:00:01Z"}]}
        self.result = {"lint": {"result": "success", "outputs": {"eslint": "CACHED"}}}

    def render(self, jobs=None, artifacts=None):
        return report.render("CI", self.result, [self.check],
                             [self.job] if jobs is None else jobs,
                             [{"name": "frontend-eslint-report", "id": 42}]
                             if artifacts is None else artifacts, "https://example.test/run/1")

    def test_cached_with_links_and_timing(self):
        summary, ok = self.render()
        self.assertTrue(ok)
        self.assertIn("Cached: 1", summary)
        self.assertIn("| 2 s | 1 s |", summary)
        self.assertIn("[Report](https://example.test/run/1/artifacts/42)", summary)
        self.assertIn("[Logs](https://example.test/job/1)", summary)

    def test_failure_overrides_cached_output(self):
        self.job["steps"][0]["conclusion"] = "failure"
        self.result["lint"]["result"] = "failure"
        summary, ok = self.render()
        self.assertFalse(ok)
        self.assertIn("❌ Failed", summary)
        self.assertIn("Failed: 1", summary)

    def test_missing_metadata_does_not_invent_duration(self):
        summary, ok = self.render(jobs=[], artifacts=[])
        self.assertTrue(ok)
        self.assertIn("♻️ Cached | — | — | — | —", summary)

    def test_cancelled_job(self):
        self.job["conclusion"] = "cancelled"
        self.result["lint"]["result"] = "cancelled"
        summary, ok = self.render()
        self.assertFalse(ok)
        self.assertIn("Cancelled", summary)

    def test_unknown_output_is_not_passed(self):
        self.result["lint"]["outputs"] = {}
        summary, _ = self.render()
        self.assertIn("⚠️ Unknown", summary)

    def test_expired_artifact_has_no_link(self):
        summary, _ = self.render(artifacts=[
            {"name": "frontend-eslint-report", "id": 42, "expired": True}])
        self.assertNotIn("/artifacts/42", summary)


if __name__ == "__main__":
    unittest.main()
