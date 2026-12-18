#!/usr/bin/env python3
"""Validate normalized incident intake and resolve a trusted, repeatable work plan."""

import argparse
import hashlib
import json
import sys
from pathlib import Path, PurePosixPath


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def read_object(path):
    with Path(path).open(encoding="utf-8") as file:
        value = json.load(file, object_pairs_hook=unique_object)
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return value


def require_object(value, name):
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be an object")
    return value


def string(mapping, field):
    value = mapping.get(field)
    if not isinstance(value, str) or not value.strip() or any(ord(char) < 32 for char in value):
        raise ValueError(f"{field} must be a non-empty single-line string")
    return value


def repository(mapping, label):
    target = require_object(mapping.get(label), label)
    return {"repository": string(target, "repository"), "base_ref": string(target, "base_ref")}


def prepare(event, config):
    source = string(event, "source")
    incident_id = string(event, "incident_id")
    service = string(event, "service")
    status = string(event, "status")
    if status not in ("open", "investigating", "resolved"):
        raise ValueError("status must be open, investigating, or resolved")
    if any(type(record.get("schema_version")) is not int or record["schema_version"] != 1 for record in (event, config)):
        raise ValueError("unsupported schema version")

    services = require_object(config.get("services"), "services")
    route = require_object(services.get(service), "configured service")
    sources = route.get("sources")
    if not isinstance(sources, list) or source not in sources:
        raise ValueError("source is not configured for this service")
    product = repository(route, "product")
    wiki = repository(route, "wiki")
    directory = string(route["wiki"], "directory")
    directory_path = PurePosixPath(directory)
    if (directory_path.is_absolute() or not directory_path.parts
            or any(part.casefold() in ("..", ".git") for part in directory_path.parts)
            or "\\" in directory or ":" in directory):
        raise ValueError("wiki directory must be a relative, nonempty in-repository path")
    publication = string(route, "publication")
    if publication not in ("local", "draft-pr"):
        raise ValueError("publication must be local or draft-pr")

    # Hash opaque identifiers so event-controlled strings never become paths or refs.
    identity = json.dumps([source, service, incident_id], ensure_ascii=True, separators=(",", ":"))
    key = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    branch = f"incident/{key}"
    return {
        "schema_version": 1,
        "incident_key": key,
        "incident": {"source": source, "incident_id": incident_id, "service": service, "status": status},
        "product": {**product, "branch": branch},
        "wiki": {**wiki, "branch": f"postmortem/{key}", "path": str(directory_path / f"{key}.md")},
        "publication": publication,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", required=True, help="normalized incident JSON from the authenticated caller")
    parser.add_argument("--config", required=True, help="trusted project-local routing JSON")
    args = parser.parse_args()
    try:
        plan = prepare(read_object(args.event), read_object(args.config))
    except (OSError, ValueError) as error:
        # Do not echo raw event data or config content into logs.
        if isinstance(error, OSError):
            print("incident intake: could not read input files", file=sys.stderr)
        elif isinstance(error, json.JSONDecodeError):
            print("incident intake: invalid JSON", file=sys.stderr)
        else:
            print(f"incident intake: {error}", file=sys.stderr)
        return 2
    print(json.dumps(plan, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
