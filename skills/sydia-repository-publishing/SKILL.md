---
name: sydia-repository-publishing
description: Publish built iOS jailbreak .deb packages end to end with sydia-package-mcp, sydia-package-template and sydia-server-mcp. Use when releasing a package to a sydia-server repository, calling publish_package or rebuild_repository, verifying with list_packages, get_package and curl (Packages stanza, Release hashes, pool sha256), tagging a package repo so the sydia-package-template release workflow creates a GitHub Release with SHA256SUMS, or rolling back a bad version with delete_package after 401, 409, 413, 415 or 422 errors or when clients cannot see a package after refresh.
---

# Sydia repository publishing

One release = one immutable `.deb` uploaded to a `sydia-server` repository,
indexes rebuilt, every layer verified, then a version tag on the package repo.

`Scaffold -> Author -> Validate -> Build -> Publish -> Rebuild -> Verify -> Tag -> Roll back`

- Authoring and building: the `sydia-package-authoring` skill (`sydia-package-mcp`, `sydia-package-template`).
- Server setup and curl checks: the `sydia-repo-operations` skill (`sydia-server`).

## Pre-flight checklist
- [ ] Validation and tests pass; `control` has no unexpected warnings.
- [ ] `Version` is **new** — never republish an existing version (`409 already_exists`).
- [ ] `Architecture` matches both the target devices and the repository's `architectures`.
- [ ] `get_server_health` succeeds and `get_repository` shows `main` with the suite/component you will advertise (example: repo `main`, suite `stable`, component `main`).
- [ ] `SYDIA_ADMIN_TOKEN` (≥32 random chars) and `SYDIA_SERVER_URL` are set in the MCP environment — never in the repository.
- [ ] The `.deb` path is inside `SYDIA_MCP_ALLOWED_PATHS` (sydia-server-mcp) and inside `SYDIA_PACKAGE_WORKSPACE` (sydia-package-mcp).
- [ ] File size fits `SYDIA_MCP_MAX_UPLOAD_BYTES` and the server's `max_upload_bytes`.
- [ ] Local `sha256` recorded for the exact file you will upload.

## 1. Toolchain and MCP wiring
| Server | Environment variable | Meaning |
| --- | --- | --- |
| `sydia-server-mcp` | `SYDIA_SERVER_URL` | Base URL of sydia-server, e.g. `https://repo.sydia.dev`. |
| `sydia-server-mcp` | `SYDIA_ADMIN_TOKEN` | Admin bearer token (≥32 chars). |
| `sydia-server-mcp` | `SYDIA_MCP_ALLOWED_PATHS` | Colon-separated allowed roots for publishing local files. |
| `sydia-server-mcp` | `SYDIA_MCP_MAX_UPLOAD_BYTES` | Client-side upload cap; keep at or below the server's `max_upload_bytes`. |
| `sydia-server-mcp` | `SYDIA_MCP_TIMEOUT` | Request timeout. |
| `sydia-server-mcp` | `SYDIA_ALLOW_INSECURE_HTTP` | Optional (`1`) escape hatch for **non-loopback http**. Never recommended; leave unset. |
| `sydia-package-mcp` | `SYDIA_PACKAGE_WORKSPACE` | Root directory; all package paths are confined under it. |

```json
{
  "mcp": {
    "sydia-server": {"type": "local", "command": ["sydia-server-mcp"], "environment": {"SYDIA_SERVER_URL": "https://repo.sydia.dev", "SYDIA_ADMIN_TOKEN": "…", "SYDIA_MCP_ALLOWED_PATHS": "/abs/path/to/debs"}},
    "sydia-package": {"type": "local", "command": ["sydia-package-mcp"], "environment": {"SYDIA_PACKAGE_WORKSPACE": "/abs/path/to/workspace"}}
  }
}
```

If build output and publish root differ, build into a directory listed in `SYDIA_MCP_ALLOWED_PATHS` or add both to that list; restart the MCP client after changing its environment. `SYDIA_SERVER_URL` is the base URL for both API calls (`$SYDIA_SERVER_URL/api/v1/...`) and repository content (`$SYDIA_SERVER_URL/main/...`); if the server is proxied under a sub-path such as `https://host/main/`, include it in `SYDIA_SERVER_URL` and in every URL below.

sydia-server-mcp tools: `get_server_health`, `list_repositories`, `get_repository {repo}`, `list_packages {repo, query?}`, `get_package {repo, name, version, architecture}`, `publish_package {repo, path}`, `delete_package {repo, name, version, architecture}`, `rebuild_repository {repo}`.

## 2. Scaffold, author, build
1. `create_package {directory, control, files?}` (sydia-package-mcp: `directory` is a new or empty workspace-relative directory, `files` maps layout-relative paths to UTF-8 text) — or clone and edit [sydia-package-template](https://github.com/stev3fvcks/sydia-package-template).
2. `validate_control {control}` — fix every reported error first.
3. `build_package {directory, output?}` — deterministic `.deb`; note path, size, `sha256`. Or from the template:

   ```sh
   make test && make build
   python3 scripts/build.py --json
   shasum -a 256 dist/com.example.sydiatemplate_1.0.0_iphoneos-arm64.deb
   ```

4. `inspect_deb {path}` (or `make inspect`) — confirm control fields, scripts, payload entries and modes.

## 3. Confirm server and repository
```text
get_server_health {}
list_repositories {}
get_repository {"repo": "main"}
```
- A `401` here means the token or base URL is wrong — fix that before anything else.
- The repository must exist in sydia-server's config and list the suite, component and architecture you will publish; a missing architecture surfaces later as `422 unsupported_architecture`.

## 4. Publish
Preferred path — sydia-server-mcp. The file must live under `SYDIA_MCP_ALLOWED_PATHS`; the tool sends it as a raw `.deb` (`Content-Type: application/vnd.debian.binary-package`). Success is HTTP `201` with `{"package": ...}`.

```text
publish_package {"repo": "main", "path": "/abs/path/to/dist/com.example.sydiatemplate_1.0.0_iphoneos-arm64.deb"}
```

- `409 already_exists` means that name/version/architecture triple exists: bump `Version`, rebuild, publish again.
- MCP path error means the file is outside the allowed roots: move/build it under one, or extend the env var and restart the MCP client.

curl fallback:
```sh
export SYDIA_SERVER_URL="https://repo.sydia.dev"
export SYDIA_ADMIN_TOKEN="$(cat /path/to/admin.token)"
DEB="/abs/path/to/dist/com.example.sydiatemplate_1.0.0_iphoneos-arm64.deb"
SHA="$(shasum -a 256 "$DEB" | awk '{print $1}')"   # Linux: sha256sum "$DEB" | awk '{print $1}'
curl -sS -o /tmp/sydia-put.json -w 'HTTP %{http_code}\n' -X PUT \
  -H "Authorization: Bearer $SYDIA_ADMIN_TOKEN" \
  -H "Content-Type: application/vnd.debian.binary-package" \
  -H "X-Sydia-SHA256: $SHA" \
  --data-binary @"$DEB" \
  "$SYDIA_SERVER_URL/api/v1/repos/main/packages"
cat /tmp/sydia-put.json
```
`PUT /api/v1/repos/{repo}/packages` returns `201 {"package": ...}`, `400 invalid_package`, `401`, `409 already_exists`, `413`, `415`, or `422` with `checksum_mismatch` / `unsupported_architecture`.

## 5. Rebuild indexes
```text
rebuild_repository {"repo": "main"}
```
curl: `curl -fsS -X POST -H "Authorization: Bearer $SYDIA_ADMIN_TOKEN" "$SYDIA_SERVER_URL/api/v1/repos/main/rebuild"`. Run it even if your server rebuilds on publish — it is harmless and guarantees `Release` and `Packages` describe the current package set.

## 6. Verify every layer (do not skip)
1. **Read back through MCP** — the record must match your build's name, version, architecture and sizes:
   ```text
   list_packages {"repo": "main", "query": "com.example.sydiatemplate"}
   get_package {"repo": "main", "name": "com.example.sydiatemplate", "version": "1.0.0", "architecture": "iphoneos-arm64"}
   ```
2. **`Packages` contains the stanza** (`main` repo, `stable` suite, `main` component, `iphoneos-arm64` devices). Check `Version`, `Architecture`, `Filename`, `Size`, `SHA256`:
   ```sh
   BASE="$SYDIA_SERVER_URL/main"
   curl -fsS "$BASE/dists/stable/main/binary-iphoneos-arm64/Packages.gz" -o /tmp/Packages.gz
   gzip -dc /tmp/Packages.gz | grep -A12 '^Package: com.example.sydiatemplate$'
   ```
3. **`Release` hashes match the index** you just downloaded — the local SHA-256 and byte size must equal the line for `main/binary-iphoneos-arm64/Packages.gz` under `SHA256:` in `Release`:
   ```sh
   curl -fsS "$BASE/dists/stable/Release" -o /tmp/Release
   grep -F 'main/binary-iphoneos-arm64/Packages.gz' /tmp/Release
   shasum -a 256 /tmp/Packages.gz; wc -c < /tmp/Packages.gz
   ```
4. **Pool download matches your local file** (both hashes must be identical):
   ```sh
   FILENAME="$(gzip -dc /tmp/Packages.gz | awk '/^Package: com\.example\.sydiatemplate$/{f=1} f && /^Filename: /{print $2; exit}')"
   curl -fsS "$BASE/$FILENAME" -o /tmp/pool.deb
   shasum -a 256 /tmp/pool.deb "$DEB"
   ```
5. **Client source line and refresh.** The official instance is served at the host root (`https://repo.sydia.dev/`), then suite `stable` and component `main` (self-hosted multi-repo servers without `root_repo` use `https://host/<repo>/`):
   ```sh
   curl -fsSL https://repo.sydia.dev/sydia-archive-keyring.gpg -o /etc/apt/keyrings/sydia.gpg
   ```
   ```text
   deb [trusted=yes] https://repo.sydia.dev/ stable main
   deb [signed-by=/etc/apt/keyrings/sydia.gpg] https://repo.sydia.dev/ stable main
   ```
   `[trusted=yes]` is required for an **unsigned** server and disables index verification — use it only over HTTPS. For a GPG-signed server (`[signing] key_id`) pin the key with `signed-by=` instead. Refresh sources on the device and confirm the new version appears.

## 7. Tag the package repository release
[sydia-package-template](https://github.com/stev3fvcks/sydia-package-template) ships `.github/workflows/release.yml`: on a pushed `v*` tag it runs the tests, builds the `.deb`, writes `dist/SHA256SUMS`, and creates a GitHub Release with the `.deb` and `SHA256SUMS` via `gh release create` (`GITHUB_TOKEN`, `contents: write`).

```sh
git tag -a v1.0.0 -m "Release 1.0.0"
git push origin v1.0.0
```
- Tag the commit whose `control` `Version` matches the tag (`v<Version>`); the workflow does not enforce this — check it yourself.
- Confirm the release lists both the `.deb` and `SHA256SUMS`, and that its `.deb` hash equals the `.deb` you published (build determinism).

## 8. Roll back or delete a version
```text
delete_package {"repo": "main", "name": "com.example.sydiatemplate", "version": "1.0.0", "architecture": "iphoneos-arm64"}
rebuild_repository {"repo": "main"}
```
curl: `DELETE $SYDIA_SERVER_URL/api/v1/repos/main/packages/{name}/{version}/{arch}` with the bearer header, then `POST .../rebuild`.
- Verify with `get_package` (now 404) and confirm the stanza is gone from `Packages`.
- Publish the fix as a **higher `Version`**; never reuse a deleted version for different bytes, because clients may have cached the old index. Delete only packages you published in this task unless the operator names one explicitly.

## Failure playbook
| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `401` on every call | Token missing, wrong, shorter than 32 chars (server fails closed), or a proxy strips `Authorization` | Re-copy `SYDIA_ADMIN_TOKEN`; confirm with `get_server_health` and a direct curl; restart the MCP client after env changes. |
| `400 invalid_package` | Body is not a valid `.deb`, or the upload was interrupted | Rebuild with `build_package` or `make build`; check with `inspect_deb`; upload the exact file. |
| `409 already_exists` | Same name, version and architecture already published | Bump `Version`, rebuild, publish. Delete first only to replace an unpublished mistake. |
| `413` (or MCP refuses size) | File exceeds `SYDIA_MCP_MAX_UPLOAD_BYTES`, the server's `max_upload_bytes`, or a proxy limit | Shrink the payload, or raise the limits deliberately in every layer. |
| `415` | `Content-Type` is not `application/vnd.debian.binary-package` | Use the exact header in curl; sydia-server-mcp sets it for you. |
| `422 checksum_mismatch` | `X-Sydia-SHA256` differs from the uploaded body | Recompute the hash from the exact bytes you upload; never edit the file between hashing and upload. |
| `422 unsupported_architecture` | Architecture not listed in the repository's `architectures` | Add it to `[[repos]] architectures` in the server config and restart, or rebuild for a supported architecture. |
| Connection refused or TLS error | Server down, wrong `SYDIA_SERVER_URL`, untrusted certificate | `get_server_health`, then `curl -fsS "$SYDIA_SERVER_URL/healthz"`; fix URL/certificate. Do not set `SYDIA_ALLOW_INSECURE_HTTP=1` for remote hosts. |
| Client cannot see the package after refresh | Architecture mismatch (`iphoneos-arm64` vs `iphoneos-arm`), wrong repo/suite/component path, stale client index, unsigned index without `[trusted=yes]`, missing signing key, or no rebuild | Confirm the stanza is under `/main/dists/stable/main/binary-<device-arch>/Packages.gz`; rebuild; refresh again after the client cache expires; for unsigned servers add `[trusted=yes]` over HTTPS only, otherwise sign the repo and use `signed-by=`; check the source line uses `/main/`, `stable`, `main`. |

## Security checklist
- Keep `SYDIA_ADMIN_TOKEN` in the MCP environment or a secret store — never in git, a package, a skill, or logs. Rotate immediately if it leaks.
- Use HTTPS (`SYDIA_SERVER_URL` starts with `https://`) or loopback only; never enable `SYDIA_ALLOW_INSECURE_HTTP=1` against a remote server.
- Publish only `.deb` files you built and inspected; everything uploaded can be installed on users' devices.
- Prefer a GPG-signed repository (`[signing] key_id` on sydia-server) over `[trusted=yes]` on clients.
- Treat `delete_package` as destructive: rebuild and verify afterwards.

## Related repositories
[sydia-server-mcp](https://github.com/stev3fvcks/sydia-server-mcp) · [sydia-package-mcp](https://github.com/stev3fvcks/sydia-package-mcp) · [sydia-package-template](https://github.com/stev3fvcks/sydia-package-template) · [sydia-server](https://github.com/stev3fvcks/sydia-server) · [Sydia](https://github.com/stev3fvcks/Sydia) · [repository README](../../README.md)
