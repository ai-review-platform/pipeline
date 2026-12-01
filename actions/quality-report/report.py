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
    if step and step.get("conclusion") in ("failure", "cancelled", "skipped"):
        return step["conclusion"].upper()
    if output in ("CACHED", "PASSED", "BYPASS", "FAILED"):
        return output
    if output in ("success", "failure", "cancelled", "skipped"):
        return {"success": "PASSED", "failure": "FAILED",
                "cancelled": "CANCELLED", "skipped": "SKIPPED"}[output]
    if step and step.get("conclusion") == "success":
        return "PASSED" if not check.get("output") else "UNKNOWN"
    if job:
        return {"failure": "FAILED", "cancelled": "CANCELLED",
                "skipped": "SKIPPED"}.get(job.get("conclusion"), "UNKNOWN")
    return {"failure": "FAILED", "cancelled": "CANCELLED",
            "skipped": "SKIPPED"}.get(need.get("result"), "UNKNOWN")


def render(title, results, checks, jobs, artifacts, run_url):
    rows = []
    for check in checks:
        need = results.get(check["need"], {})
        candidates = [j for j in jobs if j["name"] == check["job"]
                      or j["name"].endswith(" / " + check["job"])]
        job = candidates[0] if len(candidates) == 1 else None
        steps = {s["name"]: s for s in (job or {}).get("steps", [])}
        step = steps.get(check["step"])
        status = status_for(check, need, job, step)
        if status == "failure".upper():
            status = "FAILED"
        log = f"[Logs]({job['html_url']})" if job else "—"
        name = check.get("artifact")
        artifact = next((a for a in artifacts if a["name"] == name and not a.get("expired")), None)
        report = f"[Report]({run_url}/artifacts/{artifact['id']})" if artifact else "—"
        rows.append((check["label"], status, duration(step),
                     duration(steps.get(check.get("restore"))), log, report))
    ok = bool(results) and all(n.get("result") == "success" for n in results.values())
    icons = {"PASSED": "✅ Passed", "CACHED": "♻️ Cached", "BYPASS": "✅ Bypass",
             "FAILED": "❌ Failed", "CANCELLED": "⚪ Cancelled",
             "SKIPPED": "⚠️ Skipped", "UNKNOWN": "⚠️ Unknown"}
    lines = [f"## {title}", "", f"**Quality Gate: {'PASSED' if ok else 'FAILED'}**", "",
             f"Executed: {sum(r[1] in ('PASSED', 'BYPASS', 'FAILED') for r in rows)} · "
             f"Cached: {sum(r[1] == 'CACHED' for r in rows)} · "
             f"Failed: {sum(r[1] == 'FAILED' for r in rows)}", "",
             "| Check | Result | Check / report step | Cache preparation | Logs | Artifact |",
             "| --- | --- | ---: | ---: | --- | --- |"]
    for label, status, elapsed, restore, log, artifact in rows:
        lines.append(f"| {label} | {icons[status]} | {elapsed} | {restore} | {log} | {artifact} |")
    lines += ["", "Times are actual step durations (including report handling for cached tasks); "
              "cache preparation includes hashing and restore. Shared setup is excluded.", ""]
    failed = [f"{k}: {v.get('result', 'unknown')}" for k, v in results.items()
              if v.get("result") != "success"]
    if failed:
        lines += ["**Unsuccessful jobs:** " + ", ".join(failed), ""]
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
