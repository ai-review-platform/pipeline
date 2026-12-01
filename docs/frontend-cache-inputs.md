# Frontend cache inputs

The result cache hashes tracked file contents, Git paths and modes, toolchain inputs, and versioned task commands. Only an exact match to a successful result can skip execution. Forced runs bypass reads and writes.

- Format hashes all tracked files.
- ESLint tracks stylesheet paths and modes. A stylesheet content edit keeps the result valid. Adding, renaming or deleting a stylesheet invalidates it.
- Stylelint hashes styles, configuration and dependency inputs. Public assets, Playwright config and infrastructure fixtures are excluded.
- Typecheck and Unit exclude E2E code, Playwright config and infrastructure scripts. They still hash unit tests, application code and styles.
- Build also excludes frontend unit test files. Keep production code independent of unit and E2E tests.
- E2E caches each Playwright shard separately, including its blob report. On a hit, the runner uploads the restored blob without starting Docker. A failed shard can upload a diagnostic blob and never writes a successful cache entry.
- FSD structure and infrastructure rules run on every pre-merge check.

A README-only change invalidates Format. An E2E-only change leaves Typecheck, Unit and Build keys intact. A unit spec change invalidates Typecheck, Unit and E2E while leaving the Build key intact. Source stylesheet changes invalidate Stylelint, Typecheck, Unit, Build and E2E.
