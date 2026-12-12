from datetime import datetime
from typing import Any


def serialize_document(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return a JSON-safe shallow copy of a MongoDB document without mutating the input."""
    if doc is None:
        return None
    result = dict(doc)
    if "_id" in result:
        result["_id"] = str(result["_id"])
    for key, val in list(result.items()):
        if isinstance(val, datetime):
            result[key] = val.isoformat()
    return result


def serialize_list(data: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Serialize a list of MongoDB documents safely."""
    return [item for d in data if (item := serialize_document(d)) is not None]
