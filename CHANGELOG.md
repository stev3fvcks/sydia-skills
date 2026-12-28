# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-12-29

### Added

- `sydia-repo-operations` skill: sydia-server configuration, token and TLS
  hardening, endpoint reference, curl verification, client source lines and
  checksum chain, refresh troubleshooting.
- `sydia-package-authoring` skill: `control` field guide, `layout/` payload
  rules, maintainer-script policy, deterministic builds with
  sydia-package-template or sydia-package-mcp, validation error fixes.
- `sydia-repository-publishing` skill: pre-flight checklist, MCP wiring for
  sydia-server-mcp and sydia-package-mcp, publish/rebuild/verify flow, curl
  fallback, release tagging, rollback with `delete_package`, failure playbook.
- `scripts/validate_skills.py`: standard-library validator for frontmatter
  (`name`, `description` only), folder/name matching, description length, body,
  relative links and canonical sibling GitHub URLs.
- GitHub Actions CI workflow running the validator and `compileall`.
- README with skill catalog, install instructions and repository links;
  CONTRIBUTING guide.

[Unreleased]: https://github.com/stev3fvcks/sydia-skills/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/stev3fvcks/sydia-skills/releases/tag/v1.0.0
