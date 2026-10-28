# Backend Patterns

Extends: nothing. A project copies this file and fills it; agents read the project's copy.

> **Template.** Concrete patterns for this project's backend. Read before adding an
> endpoint, a service, or a test.
>
> **Audience:** an agent or developer about to write backend code. Principles live in
> `{{BACKEND_RULES_DOC}}` (the `ak` plugin's manual, or the project's own copy under
> `{{DOCS_DIR}}`) sections 1, 5, 6, 8, 9 and 10 (layout, view layer, pagination, export
> endpoints, response shape, queries). This file records what *this* codebase actually does;
> on a project-specific detail it wins.

{{fill: when and how this was written — extracted from the reference screen `{{REFERENCE_SCREEN}}` on
{{date}}, or written before the first screen and to be revised once patterns emerge. Fill every
section below from the reference screen's real code; a section with nothing project-specific to
say is `n/a`, not deleted}}

## 1. App And Module Layout

{{fill: the folder shape of one backend module — which files exist (views, services,
serializers, urls, tests) and what each owns. Name where shared code lives and where a new
module's URL prefix is registered}}

## 2. View, Service, Serializer Split

{{fill: one worked example from the reference screen. State what the view does (parse
input, call the service, shape the response), what the service does (the business rule and
the data access) and what the serializer does (shape and validate), and what crossing a
boundary looks like as a defect — a view building a queryset, a serializer deciding a
business rule}}

## 3. Errors And Response Shape

{{fill: the one response envelope and the one error shape this project returns, the
service-error type and the single handler that turns it into a response, and the outcome to
status mapping. Include a success body and an error body, copied from a real response}}

## 4. Pagination

{{fill: the pagination class in use, where it is declared, its parameter names and default
page size, and the response keys. Name the ordering rule a paged list must carry so pages do
not overlap}}

## 5. Query Keys And Filters

{{fill: naming of filter and query parameters (case, units, date format, range suffixes),
how an absent parameter differs from an empty one, and where the filter-to-queryset mapping
lives}}

## 6. Tests Layout And Fixtures

{{fill: where backend tests live, how a file is named per module, the shared fixtures and
factories (name and what each builds), how the test database is created, and the command
that runs one module's tests. Name how a parity case copied from reference data is kept
apart from a regression test}}

## 7. Report And Export Endpoints

{{fill: how a report or export endpoint is built here — the view, the builder that makes the
file, the content type and file name, how a large result is streamed, and how the file's
contents are parsed back in a test. n/a if the project has none yet}}
