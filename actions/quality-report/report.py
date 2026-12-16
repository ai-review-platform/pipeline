"""Render a single CI report from declared checks and GitHub Actions metadata."""
import json
import os
from datetime import datetime
from urllib.request import Request, urlopen
from urllib.error import URLError


def api_pages(base, resource, field, token):
    page = 1
    items = []
    while True:
        sep = "&" if "?" in resource else "?"
        req = Request(
            f"{base}/{resource}{sep}per_page=100&page={page}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
        )
        with urlopen(req, timeout=15) as response:
            batch = json.load(response)[field]
        items.extend(batch)
        if len(batch) < 100:
            return items
        page += 1


def duration(step):
    if not step or step.get("conclusion") == "skipped":
        return "—"
    if not step.get("started_at") or not step.get("completed_at"):
        return "—"
    start = datetime.fromisoformat(step["started_at"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(step["completed_at"].replace("Z", "+00:00"))
    return f"{max(0, int((end - start).total_seconds()))} s"


def status_for(check, need, job, step):
    output = need.get("outputs", {}).get(check.get("output", ""), "")
    if job and job.get("conclusion") == "cancelled":
        return "CANCELLED"
    conclusion = (step or {}).get("conclusion")
    if conclusion == "failure":
        return "FAILED"
    if conclusion == "cancelled":
        return "CANCELLED"
    if conclusion in ("skipped", "success") and (job or {}).get("conclusion") == "success":
        hit = next((s for s in job.get("steps", []) if s["name"] == check.get("hit_step")), None)
        if hit and hit.get("conclusion") == "success":
            return "CACHED"
    if conclusion == "skipped":
        # A check blocked by a failed setup is not a successful skip.
        return "FAILED" if job and job.get("conclusion") == "failure" else "SKIPPED"
    if output in ("CACHED", "PASSED", "BYPASS", "FAILED"):
        return output
    if output in ("success", "failure", "cancelled", "skipped"):
        return {"success": "PASSED", "failure": "FAILED",
                "cancelled": "CANCELLED", "skipped": "SKIPPED"}[output]
    if conclusion == "success":
        return "PASSED" if not check.get("output") else "UNKNOWN"
    if job:
        return {"failure": "FAILED", "cancelled": "CANCELLED",
                "skipped": "SKIPPED"}.get(job.get("conclusion"), "UNKNOWN")
    return {"failure": "FAILED", "cancelled": "CANCELLED",
            "skipped": "SKIPPED"}.get(need.get("result"), "UNKNOWN")


def reason_for(check, status, job, step):
    if status == "CACHED":
        return "Cache HIT"
    if status == "BYPASS":
        return "Forced execution"
    if status == "FAILED":
        if step and step.get("conclusion") == "failure":
            return f"{step['name']} failed"
        failed = [s["name"] for s in (job or {}).get("steps", [])
                  if s.get("conclusion") == "failure"]
        if failed:
            return f"Blocked by {', '.join(failed)}; check not run"
        return "Job failed; see logs"
    if status == "CANCELLED":
        return "Execution cancelled"
    if status == "SKIPPED":
        return "Check not run"
    if status == "UNKNOWN":
        return "Check metadata unavailable"
    return "—"


def md_cell(value):
    return str(value).replace("|", "&#124;").replace("\n", " ").replace("\r", " ")


def render(title, results, checks, jobs, artifacts, run_url):
    # A matrix has one needs result even when several checks describe it.
    required = {c["need"] for c in checks if c.get("enabled") is not False}
    disabled = {c["need"] for c in checks} - required
    failed = {name: need.get("result", "unknown") for name, need in results.items()
              if need.get("result") != "success"
              and not (name in disabled and need.get("result") == "skipped")}
    for name in sorted(required - results.keys()):
        failed[name] = "missing"
    rows = []
    for check in checks:
        if check.get("enabled") is False:
            rows.append((check["label"], "SKIPPED", "—", "—", "—", "—",
                         "Disabled by configuration", False))
            continue
        need = results.get(check["need"], {})
        candidates = [j for j in jobs if j["name"] == check["job"]
                      or j["name"].endswith(" / " + check["job"])]
        job = candidates[0] if len(candidates) == 1 else None
        steps = {s["name"]: s for s in (job or {}).get("steps", [])}
        step = steps.get(check["step"])
        status = status_for(check, need, job, step)
        reason = reason_for(check, status, job, step)
        # REST metadata is best effort. Declared job outputs are mandatory.
        if status in ("FAILED", "CANCELLED", "SKIPPED") or ("output" in check and status == "UNKNOWN"):
            failed.setdefault(check["need"], f"{check['label']} {status.lower()}")
        if "expected_reports" in check:
            received = need.get("outputs", {}).get("received_reports") or ""
            expected = check["expected_reports"]
            if received != str(expected):
                failed.setdefault(check["need"],
                                  f"expected {expected} shard reports, received {received or 'unknown'}")
            if received.isdigit():
                count = int(received)
                if count < expected and status == "PASSED":
                    status = "PARTIAL"
                    reason = f"Only {count}/{expected} shard reports available"
                elif count < expected:
                    reason += f"; only {count}/{expected} shard reports available"
                elif status == "PASSED":
                    reason = f"{count}/{expected} shard reports available"
            elif status == "PASSED":
                status = "UNKNOWN"
                reason = "Shard report completeness unavailable"
        log = f"[Logs]({job['html_url']})" if job else "—"
        name = check.get("artifact")
        artifact = next((a for a in artifacts if a["name"] == name and not a.get("expired")), None)
        report = f"[Report]({run_url}/artifacts/{artifact['id']})" if artifact else "—"
        rows.append((check["label"], status, duration(step),
                     duration(steps.get(check.get("restore"))), log, report, reason,
                     bool(step and step.get("conclusion") in ("success", "failure"))))
    ok = bool(results) and not failed
    icons = {"PASSED": "✅ Passed", "CACHED": "♻️ Cached", "BYPASS": "✅ Bypass",
             "FAILED": "❌ Failed", "CANCELLED": "⚪ Cancelled",
             "SKIPPED": "⚠️ Skipped", "UNKNOWN": "⚠️ Unknown",
             "PARTIAL": "⚠️ Partial"}
    lines = [f"## {title}", "", f"**Quality Gate: {'PASSED' if ok else 'FAILED'}**", "",
             f"Executed: {sum(r[7] and r[1] != 'CACHED' for r in rows)} · "
             f"Cached: {sum(r[1] == 'CACHED' for r in rows)} · "
             f"Failed: {sum(r[1] == 'FAILED' for r in rows)} · "
             f"Partial: {sum(r[1] == 'PARTIAL' for r in rows)} · "
             f"Skipped: {sum(r[1] == 'SKIPPED' for r in rows)}", "",
             "| Check | Result | Check / report step | Cache preparation | Logs | Artifact | Reason |",
             "| --- | --- | ---: | ---: | --- | --- | --- |"]
    for label, status, elapsed, restore, log, artifact, reason, _ in rows:
        lines.append(f"| {label} | {icons[status]} | {elapsed} | {restore} | {log} | {artifact} | {md_cell(reason)} |")
    lines += ["", "Times are actual step durations (including report handling for cached tasks); "
              "cache preparation includes hashing and restore. Shared setup is excluded.", ""]
    if failed:
        lines += ["**Unsuccessful jobs:** " + ", ".join(f"{k}: {v}" for k, v in failed.items()), ""]
    return "\n".join(lines), ok


def main():
    results = json.loads(os.environ["REPORT_RESULTS"])
    checks = json.loads(os.environ["REPORT_CHECKS"])
    repo = os.environ["GITHUB_REPOSITORY"]
    run = os.environ["GITHUB_RUN_ID"]
    attempt = os.environ["GITHUB_RUN_ATTEMPT"]
    base = f"{os.environ['GITHUB_API_URL']}/repos/{repo}/actions/runs/{run}"
    token = os.environ["REPORT_TOKEN"]
    run_url = f"{os.environ['GITHUB_SERVER_URL']}/{repo}/actions/runs/{run}"
    warnings = []
    try:
        # Latest jobs include successful jobs retained from previous attempts.
        jobs = api_pages(base, "jobs?filter=latest", "jobs", token)
    except (URLError, TimeoutError, ValueError, KeyError) as error:
        jobs = []
        warnings.append(f"Job metadata unavailable ({type(error).__name__}).")
    try:
        artifacts = api_pages(base, "artifacts", "artifacts", token)
    except (URLError, TimeoutError, ValueError, KeyError) as error:
        artifacts = []
        warnings.append(f"Artifact metadata unavailable ({type(error).__name__}).")
    summary, ok = render(os.environ["REPORT_TITLE"], results, checks, jobs, artifacts, run_url)
    summary += f"\n[Workflow run]({run_url}) · Attempt {attempt}\n"
    if warnings:
        summary += "\n" + " ".join(warnings) + "\n"
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as file:
        file.write(summary)
    print(summary)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
