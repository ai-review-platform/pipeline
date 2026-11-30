# AI Review Platform Pipeline

Centralized CI infrastructure for the AI Review Platform. Reusable workflows and composite actions live here; application-specific lint rules, test suites and build configuration remain in their respective repositories.

## Migration status

The existing frontend CI remains active until the reusable workflow has been validated. Backend CI and task-result caching will be introduced separately.

Consumers should pin reviewed pipeline revisions to immutable commit SHAs.
