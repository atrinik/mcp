# Copyright 2026 The Atrinik Project
# SPDX-License-Identifier: MIT
from __future__ import annotations

import copy
import json
from pathlib import Path
import unittest

from atrinik_workspace.manifest import (
    Manifest, ManifestError, parse_worktree_porcelain, stack_profile,
)

ROOT = Path(__file__).resolve().parents[1]
HEAD = "a" * 40


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads((ROOT / "components.json").read_text())

    def rejects(self, change):
        raw = copy.deepcopy(self.raw)
        change(raw)
        with self.assertRaises(ManifestError):
            Manifest.from_value(raw)

    def test_repository_manifest_loads_both_stacks(self):
        manifest = Manifest.from_value(self.raw)
        self.assertEqual(set(manifest.stacks), {"default", "classic"})
        for name, stack in manifest.stacks.items():
            self.assertEqual([item.name for item in stack.components], self.raw["stacks"][name]["components"])
            for component in stack.components:
                for role in component.requires:
                    self.assertIn(role, stack.providers)
        self.assertEqual(manifest.stack("classic").providers["client"].name, "classic-client")
        editor = manifest.checkout_for(manifest.by_name["editor"])
        self.assertEqual(editor.repository, "seraphinastudios/tilewright-editor")
        self.assertEqual(manifest.component_cohorts("classic-client"), ("classic",))

    def test_profiles_are_stacks_with_primary_selectors(self):
        manifest = Manifest.from_value(self.raw)
        profile = stack_profile(manifest, "classic")
        self.assertEqual(profile["stack"], "classic")
        self.assertEqual(set(profile["components"]), set(self.raw["stacks"]["classic"]["components"]))
        self.assertTrue(all(item == {"kind": "primary", "value": ""} for item in profile["components"].values()))
        for name in ("custom", "../default", "Default"):
            with self.subTest(name=name), self.assertRaises(ManifestError):
                stack_profile(manifest, name)

    def test_invalid_manifests_fail_closed(self):
        def checkout(name):
            return lambda raw: next(item for item in raw["checkouts"] if item["name"] == name)

        def component(raw, name):
            return next(item for item in raw["components"] if item["name"] == name)

        cases = {
            "schema": lambda raw: raw.update(schema_version=1),
            "extra field": lambda raw: raw.update(extra=True),
            "private repository": lambda raw: checkout("client")(raw).update(repository="private/client"),
            "transfer elsewhere": lambda raw: checkout("client")(raw).update(
                repository="seraphinastudios/tilewright-editor"),
            "duplicate path": lambda raw: checkout("client")(raw).update(path=checkout("server")(raw)["path"]),
            "unsafe path": lambda raw: checkout("client")(raw).update(path="../client"),
            "unsafe source": lambda raw: component(raw, "client").update(source="../x"),
            "unknown checkout": lambda raw: component(raw, "client").update(checkout="missing"),
            "generation mismatch": lambda raw: component(raw, "client").update(generation="classic"),
            "no cohort": lambda raw: raw["cohorts"]["default"].remove("client"),
            "two cohorts": lambda raw: raw["cohorts"]["classic"].append("client"),
            "provider outside stack": lambda raw: raw["stacks"]["default"]["providers"].update(
                client="classic-client"),
            "provider lacks role": lambda raw: raw["stacks"]["default"]["providers"].update(client="server"),
            "missing provider": lambda raw: component(raw, "client").update(requires=["nonexistent-role"]),
            "generation not a string": lambda raw: component(raw, "client").update(generation=[]),
            "checkout generation not a string": lambda raw: checkout("client")(raw).update(generation=[]),
            "build not a string": lambda raw: component(raw, "client").update(build={}),
            "build_by_stack not a string": lambda raw: component(raw, "client").update(
                build_by_stack={"default": []}),
            "stack generation not a string": lambda raw: raw["stacks"]["default"].update(generation=[]),
            "provider not a string": lambda raw: raw["stacks"]["default"]["providers"].update(client=[]),
            "cycle": lambda raw: (component(raw, "protocol").update(requires=["client"]),
                                  component(raw, "client").update(requires=["protocol"])),
        }
        for name, change in cases.items():
            with self.subTest(name):
                self.rejects(change)


class WorktreeInventoryTests(unittest.TestCase):
    def test_parses_branch_detached_and_flags(self):
        raw = (f"worktree /src/a\0HEAD {HEAD}\0branch refs/heads/main\0\0"
               f"worktree /src/b\0HEAD {HEAD}\0detached\0locked reason\0prunable\0\0").encode()
        records = parse_worktree_porcelain(raw)
        self.assertEqual([item["worktree"] for item in records], ["/src/a", "/src/b"])
        self.assertIn("locked", records[1])

    def test_rejects_ambiguous_or_noncanonical_records(self):
        cases = [
            f"worktree /src/a\0HEAD {HEAD}\0branch refs/heads/main\0",  # not terminated
            f"worktree /src/a\0HEAD {HEAD}\0\0",  # neither branch nor detached
            f"worktree /src/a\0HEAD {HEAD}\0branch main\0\0",
            f"worktree relative\0HEAD {HEAD}\0detached\0\0",
            f"worktree /src/../a\0HEAD {HEAD}\0detached\0\0",
            f"worktree /src/a\0HEAD short\0detached\0\0",
            f"worktree /src/a\0HEAD {HEAD}\0detached\0bare\0\0",
            f"worktree /src/a\0HEAD {HEAD}\0detached\0unknown x\0\0",
            f"worktree /src/A\0HEAD {HEAD}\0detached\0\0worktree /src/a\0HEAD {HEAD}\0detached\0\0",
            "",
        ]
        for raw in cases:
            with self.subTest(raw=raw), self.assertRaises(ManifestError):
                parse_worktree_porcelain(raw.encode())
        with self.assertRaises(ManifestError):
            parse_worktree_porcelain(b"worktree /src/\xff\0HEAD " + HEAD.encode() + b"\0detached\0\0")


if __name__ == "__main__":
    unittest.main()
