"""Declared relationships, in the shape of `databases/declared-relationships.json`.

Both routes read the same DAO `Relations` collection - `extract_access.ps1` and
`ExportAccessObjects.bas` write identical `schema/relations.json` records - and both
must land the same bundle rows, because the data catalogue and the Phase 1 entity
diagram read only that file. One function, so the two adapters cannot drift apart.
"""
from __future__ import annotations

from typing import Any


# DAO's Relation.Attributes bit that switches referential integrity OFF
# (dbRelationDontEnforce). Both routes read the same number.
_DONT_ENFORCE = 2


def rows(database_id: str, relations: Any) -> list[dict[str, Any]]:
    """Expand a relations list (the shape of schema/relations.json) into bundle rows.

    One row per field pair, in the shape the data catalogue and the Phase 1 entity
    diagram read from `databases/declared-relationships.json`: `from` is the referencing
    column (the foreign side) and `to` the referenced one (DAO's `Table`). The managed
    route carries the list in `access-extraction.json` under `relations`; the import
    route reads the file.
    """
    found: list[dict[str, Any]] = []
    for relation in relations or []:
        if not isinstance(relation, dict):
            continue
        attributes = relation.get("attributes")
        enforced = not (int(attributes) & _DONT_ENFORCE) if isinstance(attributes, int) else True
        for pair in relation.get("fields") or []:
            if not isinstance(pair, dict):
                continue
            found.append({
                "database_id": database_id,
                "relation": relation.get("name", ""),
                "from": f"{relation.get('foreign_table', '')}.{pair.get('foreign_name', '')}",
                "to": f"{relation.get('table', '')}.{pair.get('name', '')}",
                "enforced": enforced,
                "attributes": attributes,
            })
    return found
