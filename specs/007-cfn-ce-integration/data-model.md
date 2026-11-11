# Data Model

In-memory only; nothing persisted.

- **RegistrationRequest** (frozen dataclass): `name`, `version`, `ce_type` (always `DETECTIVE`, a constant, not a setting), `enforcing_url` (`host:grpc_port`), `enforcing_endpoint` (`ioc.ce.v1.CognitionEngine`), `health_url` (`http://host:port`), `health_endpoint` (`/health`), optional `notification_url`, `notification_endpoint`.
- **CeIdentity** (frozen dataclass): `ce_id`, `cfn_id` returned by CFN. Produced by `register_ce()` (201, or 409 → PATCH 200), passed to `create_app`, held in `app.state.ce_identity`; None until registration succeeds. Each instance is immutable; a successful background re-registration replaces the whole object. **Effective cognition store id** (read at each write): `ce_identity.ce_id` if set; else `settings.default_ce_id` when `cfn_url` is unset; else none (write skipped).
- **EvaluateRequest / EvaluateResponse / GetInfo***: generated from `ce.proto`, unchanged.
- **Decision** (setting): `allow` → `DECISION_ALLOW`, `deny` → `DECISION_DENY`; any other value fails validation.
- **Notification**: JSON object; used fields `event_type`, `mas_id`, `timestamp` (all optional strings; non-strings treated as not supplied).
