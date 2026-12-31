# PROJECT_CONFIG

## Values

| Key | Value |
|---|---|
| `PROJECT_NAME` | `Warehouse replacement (invented)` |
| `SUBSYSTEM_CODE` | `A99` |
| `DOCS_DIR` | `docs` |
| `KIT_VERSION` | `2.40.0` |
| `SCREEN_NAME_LANG` | `ja` |
| `LEGACY_VARIANT` | `mdb` |
| `LEGACY_FE_FILE` | `A99.mdb` |
| `LEGACY_DATA_FILE` | `A99.mdb` |
| `LEGACY_DB_ENGINE` | `jet` |
| `LEGACY_DB_SCRIPT` | `n/a (the tables are listed in docs/table-mapping.md)` |
| `SOURCE_ENCODING` | `utf-8 (already converted from cp932)` |
| `EVIDENCE_CODE_DIR` | `legacy` |
| `EVIDENCE_UI_DIR` | `n/a (no screenshot was supplied)` |
| `EVIDENCE_OUTPUT_DIR` | `docs/screens/<screen_key>/evidence/parity/legacy` |
| `EVIDENCE_INTERVIEW_DIR` | `n/a (none recorded)` |
| `EVIDENCE_DOCUMENT_DIR` | `n/a (none supplied)` |
| `AK_RUN_DIR` | `extraction` |
| `BACKEND_ROOT` | `backend` |
| `API_PREFIX` | `/api/v1/a99/` |
| `TABLE_MAP_DOC` | `docs/table-mapping.md` |
| `LINT_CMD` | `docker compose exec -T backend flake8 --max-line-length 120 --exclude migrations .` |
| `TEST_CMD` | `docker compose exec -T backend pytest` |
| `MIGRATIONS_POLICY` | `owned` |
| `RESPONSE_CLASS` | `common.response.ApiResponse` |
| `PAGINATION_CLASS` | `common.pagination.CursorPagination` |
| `MODEL_BASE_CLASS` | `n/a (no shared base class)` |
| `PERMISSION_DECORATOR` | `common.permissions.require_permission` |
| `PERMISSION_CODE_ENUM` | `common.permission_codes.AppFunctionCd` |
| `FRONTEND_ROOT` | `frontend/src` |
| `FE_ROUTE_BASE` | `/a99` |
| `FE_PAGE_DIR` | `frontend/src/pages` |
| `FE_API_DIR` | `frontend/src/api` |
| `FE_TYPES_DIR` | `frontend/src/types` |
| `FE_STATE_LIB` | `Zustand` |
| `FE_QUERY_LIB` | `TanStack Query` |
| `FE_FORM_LIB` | `react-hook-form + Zod` |
| `FE_STYLE_LIB` | `Tailwind CSS` |
| `PACKAGE_MANAGER` | `pnpm` |
| `FE_LINT_CMD` | `docker compose exec -T frontend pnpm run lint` |
| `FE_UNIT_TEST_CMD` | `n/a (no unit suite)` |
| `FE_E2E_TEST_CMD` | `docker compose exec -T frontend pnpm run test:e2e` |
| `I18N_LIB` | `i18next` |
| `FE_PATTERN_DOCS` | `n/a (no screen has a frontend yet)` |
| `UI_DESIGN_DOC` | `n/a (not written yet; use the legacy layout)` |
| `FE_REFERENCE_SCREEN` | `n/a (no screen has a frontend yet)` |
| `SCHEMA_OWNED` | `public` |
| `SCHEMAS_READONLY` | `n/a (one schema)` |
| `USE_TZ` | `false` |
| `TIMEZONE` | `Asia/Tokyo` |
| `PK_STRATEGY` | `auto-increment id; the business code is a separate unique field` |
| `CODE_FIELD_SUFFIX` | `_cd (a slip number ends in _no)` |
| `BOOL_FIELD_SUFFIX` | `_flg` |
| `TIME_FIELD_SUFFIX` | `_time` |
| `MAX_LINE_LENGTH` | `120` |
| `VERBOSE_NAME_LANG` | `ja` |
| `HELP_TEXT_LANG` | `ja` |
| `FILE_ENCODING_OUT` | `UTF-8` |
| `EXCEL_FORMAT` | `.xlsx` |
| `EXCEL_LIB` | `openpyxl` |
| `PDF_LIB` | `n/a (no PDF output)` |
| `PRESERVED_FORMATS` | `.csv, .txt` |
| `FILE_SHARE_ACCESS` | `n/a (no file share)` |
| `API_COLLECTION_DIR` | `n/a (Known_Issues row 1)` |
| `SCREEN_KEY_CASE` | `snake_case` |
| `REFERENCE_DB_POLICY` | `read-only probes only; mutate the test database exclusively` |
| `MODEL_OWNERSHIP` | `each module defines its own models` |
| `INTEGRATION_MODULE` | `n/a (no other subsystem)` |
| `MISSING_MODEL_ESCALATION` | `the planner adds the model to the contract; no approval needed` |
| `BACKEND_RULES_DOC` | `BACKEND_CODING.md` |
| `FRONTEND_RULES_DOC` | `FRONTEND_CODING.md` |
| `CONVENTIONS_DOC` | `CONVENTIONS.md` |
| `ARCHITECTURE_DOC` | `docs/ARCHITECTURE.md` |
| `COMPOSE_FILE` | `docker-compose.yml` |
| `BACKEND_SERVICE` | `backend` |
| `FRONTEND_SERVICE` | `frontend` |
| `DEV_DB` | `local-container` |
| `HEALTH_PATH` | `health/` |

### Modules

| module | url prefix (after `API_PREFIX`) | owns |
|---|---|---|
| `receiving` | `receiving/` | goods received |
| `shipping` | `shipping/` | shipment plans, stock allocation |

## 14. Standing Permissions

| Action | Granted | By | Date | Limits |
|---|---|---|---|---|
| Capture from the legacy runtime | yes | Example Owner | 2026-05-01 | reference copy only |
| Start, restart and stop the development stack | yes | Example Owner | 2026-05-01 | containers of `COMPOSE_FILE` |
