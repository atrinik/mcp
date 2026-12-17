# Copyright 2026 The Atrinik Project
# SPDX-License-Identifier: MIT
"""Validate a repository's external skill-provider descriptor without loading it."""
from __future__ import annotations

import json
import re

DESCRIPTOR_PATH = ".agents/skill-provider.json"
_FIELDS = {"schema_version", "repository", "revision", "marketplace", "plugin", "path", "required_skills"}


def _unique(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate skill-provider field: " + key)
        value[key] = item
    return value


def parse_provider(raw: str | bytes) -> dict:
    """Validate provider metadata for any selected repository, without loading it."""
    if len(raw.encode("utf-8") if isinstance(raw, str) else raw) > 32_768:
        raise ValueError("skill provider descriptor exceeds its byte bound")
    value = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(value, dict) or set(value) != _FIELDS:
        raise ValueError("skill provider requires exactly the documented descriptor fields")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise ValueError("unsupported skill provider schema")
    repository = value["repository"]
    if (not isinstance(repository, str) or not re.fullmatch(
            r"https://github\.com/[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", repository)
            or repository.endswith(".git")):
        raise ValueError("skill provider requires a canonical GitHub repository URL")
    name_pattern = r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*"
    for field in ("marketplace", "plugin"):
        name = value[field]
        if not isinstance(name, str) or len(name) > 64 or not re.fullmatch(name_pattern, name):
            raise ValueError("invalid skill provider identity")
    path = value["path"]
    if (not isinstance(path, str) or len(path) > 512 or not 1 <= len(path.split("/")) <= 8
            or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", part) for part in path.split("/"))):
        raise ValueError("skill provider path must be a safe relative directory")
    if (not isinstance(value["revision"], str) or not re.fullmatch(r"[0-9a-f]{40}", value["revision"])
            or value["revision"] == "0" * 40):
        raise ValueError("skill provider revision must be a full lowercase 40-character commit")
    skills = value["required_skills"]
    if (not isinstance(skills, list) or not 1 <= len(skills) <= 50
            or any(not isinstance(name, str) or len(name) > 64 or not re.fullmatch(name_pattern, name)
                   for name in skills) or len(set(skills)) != len(skills)):
        raise ValueError("skill provider requires bounded unique valid skill names")
    return value
