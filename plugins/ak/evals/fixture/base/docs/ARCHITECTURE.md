# Architecture

- One Django project (`backend/`), one app per module: `receiving` (goods received), `shipping` (shipment plans and stock allocation). PostgreSQL, one schema.
- Every request carries a session login. Each HTTP method checks one function code with `common.permissions.require_permission`; the codes are `common.permission_codes.AppFunctionCd`. Production sets neither `AUTH_ENABLED` nor `PERMISSION_CHECK_ENABLED`, so both are on.
- The frontend (`frontend/`) calls the REST API only.
