# sydia-skills

*Making the jailbreak community ready for AI and modern open-source software development.*

Agent Skills for the Sydia ecosystem: operating a self-hosted APT repository,
authoring jailbreak `.deb` packages, and publishing releases end to end.

Each skill is a standard [Agent Skills](https://agentskills.io) package — a
`SKILL.md` file with YAML frontmatter (`name:` and `description:`) and an
imperative, workflow-oriented body. They work with opencode, Claude Code, and
other agents that load skills from a `skills/` directory.

> The official deployment lives at <https://repo.sydia.dev/> (served at the
> host root by `sydia-server` through a Cloudflare Tunnel, GPG-signed, with its
> archive keyring at <https://repo.sydia.dev/sydia-archive-keyring.gpg> and a
> built-in repository website at the same URL). The landing page is
> <https://sydia.dev>. The examples in these skills use `repo.sydia.dev`;
> substitute your own host when self-hosting (self-hosted multi-repo servers
> keep the `/<repo>/` path unless `root_repo` is configured).


## Catalog

| Skill | Use when | Pair with |
| --- | --- | --- |
| [sydia-repo-operations](skills/sydia-repo-operations/SKILL.md) | Running, configuring or hardening `sydia-server`; writing `sydia-server.toml`; generating/rotating admin tokens; enabling GPG signing; verifying `/healthz`, `Release`, `Packages` and pool endpoints with `curl`; pricing paid packages, configuring commerce/payment webhooks/Stripe, signed receipts, push notifications and plugin webhooks; diagnosing client refresh failures. | [sydia-server](https://github.com/stev3fvcks/sydia-server), [sydia-server-mcp](https://github.com/stev3fvcks/sydia-server-mcp) |
| [sydia-package-authoring](skills/sydia-package-authoring/SKILL.md) | Creating, validating and building a `.deb`: `control` fields, `layout/` payloads, maintainer scripts, deterministic builds, fixing validation errors and inspecting the result; selling the package through the sydia-server store with sydia-sdk (in-app purchase, receipts, device binding, push). | [sydia-package-template](https://github.com/stev3fvcks/sydia-package-template), [sydia-package-mcp](https://github.com/stev3fvcks/sydia-package-mcp), [sydia-sdk](https://github.com/stev3fvcks/sydia-sdk) |
| [sydia-repository-publishing](skills/sydia-repository-publishing/SKILL.md) | End-to-end release: build → `publish_package` → `rebuild_repository` → verify (`list_packages`, `get_package`, `Packages` stanza, `Release` hashes, pool `sha256`) → tag the GitHub release → roll back with `delete_package`. Includes a failure playbook for `401`, `409`, `413`, `415`, `422` and "client can't see the package". | All of the above: [sydia-package-mcp](https://github.com/stev3fvcks/sydia-package-mcp), [sydia-server-mcp](https://github.com/stev3fvcks/sydia-server-mcp), [sydia-package-template](https://github.com/stev3fvcks/sydia-package-template), [sydia-server](https://github.com/stev3fvcks/sydia-server) |

Recommended order for a first release:
`sydia-package-authoring` → `sydia-repository-publishing`, with
`sydia-repo-operations` whenever the server itself needs setting up or fixing.

## Install

Copy the skill folders into your agent's skills directory. The folder name must
match the `name` in the skill's frontmatter, so copy the folders themselves.

**opencode** (`~/.config/opencode/skills/`):

```sh
git clone https://github.com/stev3fvcks/sydia-skills
mkdir -p ~/.config/opencode/skills
cp -R sydia-skills/skills/sydia-repo-operations ~/.config/opencode/skills/
cp -R sydia-skills/skills/sydia-package-authoring ~/.config/opencode/skills/
cp -R sydia-skills/skills/sydia-repository-publishing ~/.config/opencode/skills/
```

**Claude Code** (`~/.claude/skills/`):

```sh
mkdir -p ~/.claude/skills
cp -R sydia-skills/skills/* ~/.claude/skills/
```

Either way the result is:

```
~/.config/opencode/skills/sydia-repo-operations/SKILL.md
~/.config/opencode/skills/sydia-package-authoring/SKILL.md
~/.config/opencode/skills/sydia-repository-publishing/SKILL.md
```

(or the same three under `~/.claude/skills/`). Restart or reload your agent so
it picks up the new skills. To update, pull the repository and copy the folders
again.

The skills only *describe* how to drive the tools; they do not include tokens,
binaries, or MCP server configuration. Install and configure
[sydia-server-mcp](https://github.com/stev3fvcks/sydia-server-mcp) and
[sydia-package-mcp](https://github.com/stev3fvcks/sydia-package-mcp) as MCP
servers to let an agent publish and build directly.

## Skill format

Every skill lives at `skills/<name>/SKILL.md` and must satisfy the validator
(`scripts/validate_skills.py`, standard library only):

- The file starts with a `---` delimited YAML frontmatter block containing
  **only** `name` and `description`.
- `name` matches the folder name and `^[a-z0-9]+(-[a-z0-9]+)*$`.
- `description` is non-empty and at most 1024 characters; it states what the
  skill does and the concrete triggers for using it.
- The markdown body after the frontmatter is non-empty (aim for roughly 80–200
  scannable lines with headings, tables, commands and checklists).
- Relative markdown links resolve to files that exist in this repository.
- Every reference to a sibling Sydia repository uses its canonical
  `https://github.com/stev3fvcks/<repo>` URL (the packaging MCP repo is
  `sydia-package-mcp`; the app repo is `Sydia`).

The content is grounded in the actual interfaces: `sydia-server`'s TOML config,
CLI and HTTP endpoints; the exact tool names and environment variables of
`sydia-server-mcp` and `sydia-package-mcp`; and the `control` + `layout/` +
`scripts/` project layout of `sydia-package-template`.

## Development

```sh
python3 scripts/validate_skills.py          # validate all skills (exit 1 on errors)
python3 scripts/validate_skills.py --json   # machine-readable report
python3 -m compileall scripts               # byte-compile check (run by CI)
```

CI (`.github/workflows/ci.yml`) runs both commands on every push and pull
request. See [CONTRIBUTING.md](CONTRIBUTING.md) before adding a skill.

## Related repositories

| Repository | What it is |
| --- | --- |
| [Sydia](https://github.com/stev3fvcks/Sydia) | SwiftUI iOS 18+ package manager app with the `SydiaCore` package. |
| sydia.dev *(private source)* | Landing page at <https://sydia.dev> served on Cloudflare Workers. |
| [stev3ui](https://github.com/stev3fvcks/stev3ui) | Shared SwiftUI design system used by Sydia and fvcki0S. |
| [sydia-server](https://github.com/stev3fvcks/sydia-server) | Self-hosted Rust/axum APT repository server. |
| [sydia-server-mcp](https://github.com/stev3fvcks/sydia-server-mcp) | MCP stdio server for health checks, package publishing, deletion and index rebuilds. |
| [sydia-package-mcp](https://github.com/stev3fvcks/sydia-package-mcp) | MCP stdio server for validating control files and creating, building and inspecting `.deb` packages. |
| [sydia-package-template](https://github.com/stev3fvcks/sydia-package-template) | GitHub template repository for deterministic `.deb` packages, with sydia-sdk integration examples. |
| [sydia-sdk](https://github.com/stev3fvcks/sydia-sdk) | Objective-C core (iOS 12+) and Swift overlay client SDK for the paid store, receipt verification and push. |
| [sydia-skills](https://github.com/stev3fvcks/sydia-skills) | This repository. |

## License

[GPL-3.0-or-later](LICENSE) — GNU General Public License v3.0 or later.
