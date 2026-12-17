# Atrinik source-context MCP server

A read-only [Model Context Protocol](https://modelcontextprotocol.io) server
for the public Atrinik source. It describes the component manifest, resolves
exact repository coordinates, lists worktrees, returns the `AGENTS.md` guidance
chain and runs bounded source searches. It never writes source, starts runtimes
or reaches the network at request time.

The published image is `ghcr.io/atrinik/atrinik-mcp`. Each image carries a
pinned public corpus and is tagged `sha-<commit>` of this repository.

## Layout

- `components.json`: the Atrinik component manifest (checkouts, components,
  cohorts and the `default` and `classic` stacks). The corpus root is a
  checkout of this repository, so this file is what the server reads.
- `atrinik_workspace/`: the server. The module path is kept from the retired
  `atrinik/atrinik` wrapper because deployments import it.
- `mcp/contract/v1/`: the versioned information-access contract.
- `deploy/mcp/`: image Dockerfiles, the corpus builder and its source lock,
  and the Compose/Caddy HTTPS example.
- `docs/`: operation ([MCP_CONTEXT.md](docs/MCP_CONTEXT.md),
  [MCP_HTTP.md](docs/MCP_HTTP.md), [MCP_SEARCH.md](docs/MCP_SEARCH.md)) and
  historical design records.

## Use

```sh
codex mcp add atrinik -- docker run --rm -i --read-only --network none \
  --cap-drop ALL --security-opt no-new-privileges \
  --pids-limit 128 --memory 256m --cpus 2 \
  ghcr.io/atrinik/atrinik-mcp@sha256:<digest> stdio
```

Pin a digest, not a tag. See [MCP_CONTEXT.md](docs/MCP_CONTEXT.md).

## History

This code moved here from `atrinik/atrinik` in December 2026, when the
`./atrinik` workspace CLI was retired. `git log` keeps the history of the moved
files; references such as `#351` in older commits and docs point at
`atrinik/atrinik`.

## License

MIT. See [LICENSE](LICENSE).
