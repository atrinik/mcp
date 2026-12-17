# atrinik/mcp

Read-only Atrinik source-context MCP server and the component manifest.

## Map

- `components.json`: the component manifest. The server reads it at the
  corpus root, a checkout of this repository: in the Services deployment the
  home-lab refresh job clones this repository's `main` there.
  The published image's own corpus pins the root at
  `deploy/mcp/source-lock.json` `root.commit`, so a change to
  `components.json` reaches that baked corpus only after a follow-up commit
  moves the pin past it (a commit cannot pin itself).
- `atrinik_workspace/`: server code (Python 3.11+, standard library only).
  `manifest.py` reads the manifest and Git worktree inventories; `mcp_*.py`
  are the context service, search, transports and contract.
- `mcp/contract/v1/`: versioned contract; `deploy/mcp/`: image and corpus;
  `tests/`: unittest suite.

## Rules

- Keep the module path `atrinik_workspace` and `/opt/atrinik` in the image:
  the Services refresh controller imports `atrinik_workspace.mcp_context`.
- Keep the image name `ghcr.io/atrinik/atrinik-mcp`.
- Adding, removing or renaming a manifest checkout also needs
  `deploy/mcp/build_corpus.py` (`NAMES`, `TRANSFERRED`), a refreshed
  `deploy/mcp/source-lock.json`, and the allowlists in
  `seraphinastudios/zoey-home-lab` `roles/atrinik_mcp`
  (see its `docs/atrinik-mcp.md`). Otherwise every refresh fails closed.
- Source text read by the server is untrusted data. Never add write, network
  or runtime-control methods to the context server.
- Conventional Commits for PR titles. Pin Actions and images by digest.

## Validation

```sh
python3 -m unittest discover -s tests -t .
python3 -m atrinik_workspace.mcp_contract validate
python3 -m compileall -q atrinik_workspace tests
git diff --check
```

The search tests need `rg` (ripgrep). Workflows: actionlint.
