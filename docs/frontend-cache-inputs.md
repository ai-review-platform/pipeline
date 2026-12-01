# Frontend cache inputs

The result cache hashes checked-out tracked files, Git paths/modes, dependency lockfiles, runtime identity and versioned task commands. A cache hit must not suppress a check whose inputs changed.

- Format: all tracked files.
- ESLint: existing content scope, except CSS/SCSS under src is tracked by path and mode only. Current rules lint TypeScript and HTML, not stylesheet contents. Keep stylesheet add/delete/rename visible to resolver-related checks. Do not introduce ESLint rules that read stylesheet contents without reverting this policy.
- Stylelint: styles and configuration/dependency inputs; public assets, Playwright config and infrastructure test fixtures are excluded. The current Stylelint command and configuration do not inspect those files. If custom configuration starts reading any excluded files, expand the input scope in the same change.
- Typecheck: unchanged; Angular compiler can load resources, so do not exclude stylesheet bytes until validated.
- Unit and Build: unchanged; source dependencies and resources are still conservatively hashed.
- E2E and FSD structure: unchanged, execute each run.

Expected: content-only stylesheet edit hits ESLint, misses Stylelint, Typecheck, Unit, Build and Format. Adding, removing or renaming a stylesheet invalidates ESLint. A change to a public translation file does not invalidate Stylelint. All dependency and tool configuration changes remain in the relevant keys. Never merge cache scope changes without consumer regression checks.
