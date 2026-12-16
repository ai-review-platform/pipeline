# AI Review Platform Pipeline

Reusable workflows and composite actions for the AI Review Platform. Application lint rules, tests, and build configuration live with each application.

## Назначение и границы

Этот репозиторий отвечает только за общую CI-инфраструктуру:

- reusable workflows для `frontend` и `backend`;
- composite actions для установки окружения, кэширования и quality reports;
- проверки самого pipeline.

Исходный код приложений, их линтеры, тесты и команды разработки остаются в
соответствующих репозиториях. Этот репозиторий не является хранилищем API,
бизнес-логики или документации приложений.

Frontend and backend CI call `.github/workflows/pre-merge.yml` at a published version tag. The workflow runs project checks and infrastructure tests and exposes the `Pre-merge / Pre-merge Gate` check in each consumer. This repository exposes `Pipeline Quality Gate`.

### Frontend E2E

Both `pre-merge.yml` and `frontend.yml` run Playwright by default. Starting with `v1.1.0`, set `enable-e2e: false` under `with` in the frontend workflow call to pause E2E. This skips both shards and report merging, including Docker, E2E cache access and artifact transfers. The summary shows three skipped checks. All other checks and the backend pipeline keep their existing requirements.

Once the suite is ready, remove `enable-e2e` or set it to `true`. Passing E2E requires successful shards and both shard reports. The `force` input only controls caching.

### Releases

Publish a new version by updating the version in the release job, validating the change through a PR, and allowing the successful main run to publish the version tag. Keep published tags fixed and update consumers in their own PRs.

See [frontend cache inputs](docs/frontend-cache-inputs.md) for the invalidation rules. Backend CI uses the same successful-result cache and quality report. Cache writes come from successful tasks on pushes to main. Manual runs can force execution.
