import importlib.util
import json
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
        summary, ok = self.render()
        self.assertFalse(ok)
        self.assertIn("⚠️ Unknown", summary)

    def test_expired_artifact_has_no_link(self):
        summary, _ = self.render(artifacts=[
            {"name": "frontend-eslint-report", "id": 42, "expired": True}])
        self.assertNotIn("/artifacts/42", summary)

    def test_setup_failure_blocks_check(self):
        self.job["conclusion"] = "failure"
        self.job["steps"].insert(0, {"name": "Install Chromium", "conclusion": "failure"})
        self.job["steps"][1]["conclusion"] = "skipped"
        self.result["lint"] = {"result": "failure", "outputs": {}}
        summary, ok = self.render()
        self.assertFalse(ok)
        self.assertIn("❌ Failed", summary)
        self.assertIn("Blocked by Install Chromium; check not run", summary)
        self.assertIn("Executed: 0", summary)
        self.assertIn("Failed: 1", summary)

    def test_sibling_cache_survives_job_failure(self):
        self.job["conclusion"] = "failure"
        self.job["steps"].append({"name": "Stylelint", "conclusion": "failure"})
        self.result["lint"]["result"] = "failure"
        summary, ok = self.render()
        self.assertFalse(ok)
        self.assertIn("♻️ Cached", summary)
        self.assertIn("Cache HIT", summary)

    def test_partial_report(self):
        self.check["expected_reports"] = 2
        self.check.pop("output")
        self.result["lint"]["outputs"] = {"received_reports": "1"}
        summary, ok = self.render()
        self.assertFalse(ok)
        self.assertIn("⚠️ Partial", summary)
        self.assertIn("Only 1/2 shard reports available", summary)

    def test_complete_report(self):
        self.check["expected_reports"] = 2
        self.check.pop("output")
        self.result["lint"]["outputs"] = {"received_reports": "2"}
        summary, ok = self.render()
        self.assertTrue(ok)
        self.assertIn("2/2 shard reports available", summary)
        self.assertNotIn("⚠️ Partial", summary)

    def test_report_count_unknown(self):
        self.check["expected_reports"] = 2
        self.check.pop("output")
        summary, ok = self.render()
        self.assertFalse(ok)
        self.assertIn("Shard report completeness unavailable", summary)

    def test_ordinary_skip_remains_skipped(self):
        self.job["conclusion"] = "success"
        self.job["steps"][0]["conclusion"] = "skipped"
        summary, ok = self.render()
        self.assertFalse(ok)
        self.assertIn("⚠️ Skipped", summary)

    def test_disabled_check_ignores_stale_metadata_and_artifacts(self):
        self.check["enabled"] = False
        self.result = {"lint": {"result": "skipped"}, "unit": {"result": "success"}}
        summary, ok = self.render()
        self.assertTrue(ok)
        self.assertIn("Skipped: 1", summary)
        self.assertIn("Disabled by configuration", summary)
        self.assertNotIn("[Report]", summary)
        self.assertNotIn("[Logs]", summary)
        self.assertNotIn("Unsuccessful jobs", summary)

    def test_disabled_check_cannot_hide_a_failed_job(self):
        self.check["enabled"] = False
        self.result["lint"]["result"] = "failure"
        summary, ok = self.render()
        self.assertFalse(ok)
        self.assertIn("lint: failure", summary)

    def test_skipped_job_with_an_enabled_sibling_is_required(self):
        self.result["lint"]["result"] = "skipped"
        checks = [self.check, dict(self.check, enabled=False, label="Stylelint")]
        summary, ok = report.render("CI", self.result, checks, [], [], "")
        self.assertFalse(ok)
        self.assertIn("lint: skipped", summary)


class FrontendGateTests(unittest.TestCase):
    def setUp(self):
        workflow = Path(__file__).resolve().parents[1] / ".github/workflows/frontend.yml"
        # Exercise the report definitions passed by the real workflow.
        self.checks = workflow.read_text(encoding="utf-8").split("checks: |", 1)[1].strip()
        self.results = {
            "format": {"result": "success", "outputs": {"status": "PASSED"}},
            "lint": {"result": "success", "outputs": {
                "eslint": "PASSED", "stylelint": "PASSED", "structure": "success"}},
            "typecheck": {"result": "success", "outputs": {"status": "BYPASS"}},
            "unit": {"result": "success", "outputs": {"status": "CACHED"}},
            "build": {"result": "success", "outputs": {"status": "PASSED"}},
        }

    def render(self, enabled, results):
        definitions = self.checks.replace("${{ toJSON(inputs.enable-e2e) }}", json.dumps(enabled))
        checks, _ = json.JSONDecoder().raw_decode(definitions)
        return report.render("Frontend", results, checks, [], [], "")

    def test_disabled_shards_and_merge_need_no_results_or_artifacts(self):
        for with_skips in (False, True):
            with self.subTest(with_skips=with_skips):
                if with_skips:
                    self.results.update({"e2e": {"result": "skipped"}, "merge-reports": {"result": "skipped"}})
                summary, ok = self.render(False, self.results)
                self.assertTrue(ok)
                self.assertIn("Skipped: 3", summary)
                for label in ("E2E (1/2)", "E2E (2/2)", "Merge Playwright Reports"):
                    self.assertIn(f"| {label} | ⚠️ Skipped |", summary)
                self.assertIn("| Unit Tests + Coverage | ♻️ Cached |", summary)
                self.assertIn("| Typecheck | ✅ Bypass |", summary)
                self.assertNotIn("Unsuccessful jobs", summary)

    def test_required_jobs_must_succeed_in_both_modes(self):
        for enabled in (False, True):
            if enabled:
                self.results["e2e"] = {"result": "success"}
                self.results["merge-reports"] = {"result": "success", "outputs": {"received_reports": "2"}}
            self.assertTrue(self.render(enabled, self.results)[1])
            for name in self.results:
                for result in (None, "skipped", "failure", "cancelled"):
                    with self.subTest(enabled=enabled, name=name, result=result):
                        results = self.results.copy()
                        original = results.pop(name)
                        if result:
                            results[name] = dict(original, result=result)
                        summary, ok = self.render(enabled, results)
                        self.assertFalse(ok)
                        self.assertIn(f"{name}: {result or 'missing'}", summary)

    def test_enabled_e2e_requires_complete_reports_even_without_api_metadata(self):
        self.results["e2e"] = {"result": "success"}
        for count in ("", "0", "1"):
            with self.subTest(count=count):
                self.results["merge-reports"] = {"result": "success", "outputs": {"received_reports": count}}
                self.assertFalse(self.render(True, self.results)[1])


if __name__ == "__main__":
    unittest.main()
