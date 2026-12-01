# AI Review Platform Pipeline

Reusable workflows and composite actions for the AI Review Platform. Application lint rules, tests, and build configuration live with each application.

Frontend and backend CI call `.github/workflows/pre-merge.yml@v1.0.0`. The workflow runs project checks and infrastructure tests and exposes the `Pre-merge / Pre-merge Gate` check in each consumer. This repository exposes `Pipeline Quality Gate`.

Publish a new version by updating the version in the release job, validating the change through a PR, and allowing the successful main run to publish the version tag. Keep published tags fixed and update consumers in their own PRs.

See [frontend cache inputs](docs/frontend-cache-inputs.md) for the invalidation rules. Backend CI uses the same successful-result cache and quality report. Cache writes come from successful tasks on pushes to main. Manual runs can force execution.
