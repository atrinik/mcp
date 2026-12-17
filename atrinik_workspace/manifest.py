# Copyright 2026 The Atrinik Project
# SPDX-License-Identifier: MIT
"""Self-contained reader for ``components.json`` and Git worktree inventories.

This replaces the retired ``./atrinik`` wrapper's model and workspace modules
for the MCP server. It only reads: it never creates workspace directories,
profiles or worktrees. Profiles are the manifest's stacks, and every component
of a stack is selected at its primary checkout.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path, PurePosixPath
import re
from typing import Any

MANIFEST_SCHEMA_VERSION = 3
NAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]*")
REPOSITORY_PATTERN = re.compile(r"atrinik/[a-z0-9][a-z0-9._-]*")
# Transferred with their GitHub repository IDs (editor 1327106902, renderer
# 1327106998). The exception is tied to each logical checkout and admits no
# other seraphinastudios repository.
TRANSFERRED_REPOSITORIES = {
    "editor": "seraphinastudios/tilewright-editor",
    "renderer": "seraphinastudios/tilewright-renderer",
}
STACK_GENERATIONS = {"default": "replacement", "classic": "classic"}
COHORT_NAMES = ("default", "classic")
GENERATIONS = {"replacement", "classic", "shared"}
BUILD_KINDS = {"classic-client", "classic-server", "classic-protocol", "classic-library",
               "classic-content", "assets", "worker", "none"}


class ManifestError(ValueError):
    """The manifest or a Git inventory cannot be read safely."""


def validate_name(value: Any, context: str) -> str:
    if not isinstance(value, str) or not NAME_PATTERN.fullmatch(value):
        raise ManifestError(f"{context} must use lowercase letters, digits, '.', '_' or '-'")
    return value


def _keys(value: Any, required: set[str], context: str, optional: frozenset[str] = frozenset()) -> dict:
    if not isinstance(value, dict) or not required <= set(value) or not set(value) <= required | optional:
        raise ManifestError(f"{context} has missing or unexpected fields")
    return value


def _names(value: Any, context: str, known=None) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ManifestError(f"{context} must be an array")
    names = tuple(validate_name(item, context) for item in value)
    if len(set(names)) != len(names) or (known is not None and not set(names) <= set(known)):
        raise ManifestError(f"{context} has duplicate or unknown names")
    return names


def _text(value: Any, context: str) -> str:
    if (not isinstance(value, str) or not value.strip() or value != value.strip()
            or any(ord(character) < 32 for character in value)):
        raise ManifestError(f"{context} is invalid")
    return value


def _branch(value: Any, context: str) -> str:
    value = _text(value, context)
    if (value.startswith("-") or any(character.isspace() for character in value) or ".." in value
            or "@{" in value or value.endswith(("/", ".", ".lock"))
            or any(character in value for character in "~^:?*[\\")):
        raise ManifestError(f"{context} is invalid")
    return value


def _source(value: Any, context: str) -> str:
    if not isinstance(value, str) or not value:
        raise ManifestError(f"{context} must be a safe checkout-relative directory")
    path = PurePosixPath(value)
    if (path.is_absolute() or value != path.as_posix() or ".." in path.parts
            or (value != "." and "." in path.parts)):
        raise ManifestError(f"{context} must be a safe checkout-relative directory")
    return value


@dataclass(frozen=True)
class Checkout:
    name: str
    repository: str
    branch: str
    path: str
    generation: str
    license: str


@dataclass(frozen=True)
class Component:
    name: str
    checkout_name: str
    source: str
    repository: str
    build: str
    build_by_stack: tuple[tuple[str, str], ...]
    generation: str
    provides: tuple[str, ...]
    requires: tuple[str, ...]
    license: str


@dataclass(frozen=True)
class Stack:
    name: str
    generation: str
    components: tuple[Component, ...]
    providers: dict[str, Component]


class Manifest:
    """A validated schema-3 component manifest."""

    def __init__(self, checkouts, components, cohorts, stacks):
        self.checkouts = checkouts
        self.by_checkout = {item.name: item for item in checkouts}
        self.components = components
        self.by_name = {item.name: item for item in components}
        self.cohorts = cohorts
        self.stacks = stacks

    @classmethod
    def from_value(cls, root: Any) -> "Manifest":
        root = _keys(root, {"schema_version", "cohorts", "stacks", "checkouts", "components"},
                     "component manifest")
        if type(root["schema_version"]) is not int or root["schema_version"] != MANIFEST_SCHEMA_VERSION:
            raise ManifestError("unsupported component manifest schema")
        checkouts = cls._checkouts(root["checkouts"])
        by_checkout = {item.name: item for item in checkouts}
        components = cls._components(root["components"], by_checkout)
        by_name = {item.name: item for item in components}
        cohorts = _keys(root["cohorts"], set(COHORT_NAMES), "cohorts")
        cohorts = {name: _names(cohorts[name], f"cohorts.{name}", by_checkout) for name in COHORT_NAMES}
        members = [name for names in cohorts.values() for name in names]
        if sorted(members) != sorted(by_checkout):
            raise ManifestError("every checkout must belong to exactly one cohort")
        stacks = _keys(root["stacks"], set(STACK_GENERATIONS), "stacks")
        stacks = {name: cls._stack(name, stacks[name], by_name) for name in STACK_GENERATIONS}
        return cls(checkouts, components, cohorts, stacks)

    @staticmethod
    def _checkouts(value: Any) -> list[Checkout]:
        if not isinstance(value, list) or not value:
            raise ManifestError("checkouts must be a non-empty array")
        rows: list[Checkout] = []
        for index, raw in enumerate(value):
            context = f"checkout {index}"
            raw = _keys(raw, {"name", "repository", "branch", "path", "generation", "license"}, context)
            name = validate_name(raw["name"], f"{context}.name")
            repository = raw["repository"]
            if not isinstance(repository, str) or not (
                    REPOSITORY_PATTERN.fullmatch(repository) or repository == TRANSFERRED_REPOSITORIES.get(name)):
                raise ManifestError(f"{context}.repository is not an approved GitHub repository")
            if not isinstance(raw["generation"], str) or raw["generation"] not in GENERATIONS:
                raise ManifestError(f"{context}.generation is invalid")
            rows.append(Checkout(name, repository, _branch(raw["branch"], f"{context}.branch"),
                                 validate_name(raw["path"], f"{context}.path"), raw["generation"],
                                 _text(raw["license"], f"{context}.license")))
        for field in ("name", "path"):
            if len({getattr(item, field) for item in rows}) != len(rows):
                raise ManifestError(f"duplicate checkout {field}")
        if len({(item.repository, item.branch) for item in rows}) != len(rows):
            raise ManifestError("duplicate checkout repository and branch")
        return rows

    @staticmethod
    def _components(value: Any, by_checkout: dict[str, Checkout]) -> list[Component]:
        if not isinstance(value, list) or not value:
            raise ManifestError("components must be a non-empty array")
        rows: list[Component] = []
        for index, raw in enumerate(value):
            context = f"component {index}"
            raw = _keys(raw, {"name", "checkout", "source", "build", "generation", "provides", "requires",
                              "license"}, context, frozenset({"build_by_stack", "source_includes"}))
            checkout = by_checkout.get(validate_name(raw["checkout"], f"{context}.checkout"))
            if checkout is None:
                raise ManifestError(f"{context}.checkout names an unknown checkout")
            if not isinstance(raw["generation"], str) or raw["generation"] != checkout.generation:
                raise ManifestError(f"{context}.generation does not match its checkout")
            includes = raw.get("source_includes", [])
            if not isinstance(includes, list):
                raise ManifestError(f"{context}.source_includes must be an array")
            for include in includes:
                _source(include, f"{context}.source_includes")
            build_by_stack = raw.get("build_by_stack", {})
            if (not isinstance(raw["build"], str) or raw["build"] not in BUILD_KINDS
                    or not isinstance(build_by_stack, dict)
                    or not set(build_by_stack) <= set(STACK_GENERATIONS)
                    or any(not isinstance(kind, str) or kind not in BUILD_KINDS
                           for kind in build_by_stack.values())):
                raise ManifestError(f"{context}.build is invalid")
            provides = _names(raw["provides"], f"{context}.provides")
            if not provides:
                raise ManifestError(f"{context}.provides must be non-empty")
            rows.append(Component(
                name=validate_name(raw["name"], f"{context}.name"), checkout_name=checkout.name,
                source=_source(raw["source"], f"{context}.source"), repository=checkout.repository,
                build=raw["build"], build_by_stack=tuple(sorted(build_by_stack.items())),
                generation=raw["generation"], provides=provides,
                requires=_names(raw["requires"], f"{context}.requires"),
                license=_text(raw["license"], f"{context}.license")))
        if len({item.name for item in rows}) != len(rows):
            raise ManifestError("duplicate component name")
        return rows

    @staticmethod
    def _stack(name: str, raw: Any, by_name: dict[str, Component]) -> Stack:
        context = f"stacks.{name}"
        raw = _keys(raw, {"generation", "components", "providers"}, context)
        if not isinstance(raw["generation"], str) or raw["generation"] != STACK_GENERATIONS[name]:
            raise ManifestError(f"{context}.generation must be {STACK_GENERATIONS[name]}")
        members = _names(raw["components"], f"{context}.components", by_name)
        if not isinstance(raw["providers"], dict):
            raise ManifestError(f"{context}.providers must be an object")
        providers: dict[str, Component] = {}
        for role, component in raw["providers"].items():
            validate_name(role, f"{context}.providers role")
            if not isinstance(component, str) or component not in members or role not in by_name[component].provides:
                raise ManifestError(f"{context}.providers.{role} must name a stack component providing it")
            providers[role] = by_name[component]
        for member in members:
            missing = sorted(set(by_name[member].requires) - set(providers))
            if missing:
                raise ManifestError(f"{context} has no provider for {member}'s roles: {', '.join(missing)}")
        _acyclic(members, by_name, providers, context)
        return Stack(name, raw["generation"], tuple(by_name[item] for item in members), providers)

    def stack(self, name: str) -> Stack:
        if name not in self.stacks:
            raise ManifestError(f"unknown stack: {name}")
        return self.stacks[name]

    def checkout_for(self, component: Component) -> Checkout:
        return self.by_checkout[component.checkout_name]

    def effective_build(self, stack: str, component: Component) -> str:
        return dict(component.build_by_stack).get(self.stack(stack).name, component.build)

    def component_cohorts(self, name: str) -> tuple[str, ...]:
        checkout = self.by_name[name].checkout_name
        return tuple(cohort for cohort, members in self.cohorts.items() if checkout in members)


def _acyclic(members, by_name, providers, context) -> None:
    state: dict[str, int] = {}

    def visit(name: str) -> None:
        if state.get(name) == 1:
            raise ManifestError(f"{context} contains a dependency cycle at {name}")
        if state.get(name) == 2:
            return
        state[name] = 1
        for role in by_name[name].requires:
            visit(providers[role].name)
        state[name] = 2

    for member in members:
        visit(member)


def stack_profile(manifest: Manifest, name: str) -> dict[str, Any]:
    """Each stack is a profile whose components all select their primary checkout."""
    validate_name(name, "profile name")
    stack = manifest.stack(name)
    return {"schema_version": 1, "name": name, "stack": stack.name,
            "components": {item.name: {"kind": "primary", "value": ""} for item in stack.components}}


@dataclass(frozen=True)
class Layout:
    """Fixed corpus layout: checkouts sit directly under the manifest root."""
    root: Path

    @property
    def repositories(self) -> Path:
        return self.root

    @property
    def workspace(self) -> Path:
        return self.root / "workspace"

    @property
    def topologies(self) -> Path:
        return self.workspace / "topologies"

    @property
    def state(self) -> Path:
        return self.workspace / "state"

    @property
    def scenarios(self) -> Path:
        return self.workspace / "scenarios"


_WORKTREE_KEYS = {"worktree", "HEAD", "branch", "bare", "detached", "locked", "prunable"}
_WORKTREE_FLAGS = {"bare", "detached", "locked", "prunable"}
_WORKTREE_LIMIT = 1024 * 1024
_WORKTREE_ENTRIES = 4096
_HEAD = re.compile(r"[0-9a-f]{40}")


def parse_worktree_porcelain(raw: bytes) -> list[dict[str, str]]:
    """Parse one complete ``git worktree list --porcelain -z`` inventory."""
    if len(raw) > _WORKTREE_LIMIT or not raw.endswith(b"\0\0"):
        raise ManifestError("worktree inventory is unbounded or not NUL-delimited")
    records: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for token in raw.split(b"\0"):
        if not token:
            if current:
                if (not {"worktree", "HEAD"} <= set(current) or ("branch" in current) == ("detached" in current)
                        or "bare" in current or not _HEAD.fullmatch(current["HEAD"])
                        or ("branch" in current and not current["branch"].startswith("refs/heads/"))):
                    raise ManifestError("worktree inventory record is incomplete")
                records.append(current)
                current = {}
            continue
        try:
            line = token.decode("utf-8")
        except UnicodeError as error:
            raise ManifestError("worktree inventory field is not UTF-8") from error
        key, separator, value = line.partition(" ")
        if (key not in _WORKTREE_KEYS or key in current
                or (not separator and key not in _WORKTREE_FLAGS)
                or (separator and key in {"bare", "detached"})
                or any(ord(character) < 32 or ord(character) == 127 for character in value)):
            raise ManifestError("worktree inventory field is malformed or ambiguous")
        current[key] = value
    if current or not records or len(records) > _WORKTREE_ENTRIES:
        raise ManifestError("worktree inventory is incomplete or oversized")
    seen: set[str] = set()
    for record in records:
        path = record["worktree"]
        folded = path.casefold()
        if (not os.path.isabs(path) or os.path.normpath(path) != path or path == "/"
                or folded in seen):
            raise ManifestError("worktree inventory path is not canonical or unique")
        seen.add(folded)
    return records
