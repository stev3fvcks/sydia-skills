---
name: sydia-repo-operations
description: Operate, secure, and verify a self-hosted sydia-server APT repository for jailbroken iOS packages. Use when starting or configuring sydia-server, writing its TOML config with listen, data_dir, max_upload_bytes, admin_token_file and [[repos]], generating or rotating admin tokens, enabling GPG signing, checking /healthz, publishing or deleting packages with curl, verifying Release, Packages and pool endpoints, pricing paid packages and configuring the store/commerce, HMAC payment webhooks or Stripe, signed receipts, push notifications and plugin webhooks, diagnosing client refresh failures, or hardening TLS, bind address and upload limits.
---

# Sydia repository operations
[sydia-server](https://github.com/stev3fvcks/sydia-server) is a single Rust/axum
binary serving an APT repository: **public** read endpoints for clients and a
**Bearer-token protected** management API under `/api/v1/`. This skill covers
running it safely, configuring repositories, and proving with `curl` that the
endpoints work.

## Security rules (non-negotiable)
- [ ] **Generate tokens with ≥32 random characters** — never by hand:
  `openssl rand -hex 32` or `python3 -c "import secrets; print(secrets.token_hex(32))"`.
- [ ] **Never commit tokens** to git, packages, skills, issues, or shell history.
  Keep them in `admin_token_file` (mode `0600`, service-user owned) or the
  `SYDIA_ADMIN_TOKEN` environment variable. The server requires ≥32 chars and
  **fails closed** when the token is missing or too short.
- [ ] **Bind to loopback and terminate TLS at a reverse proxy** for anything
  reachable off the machine: `listen = "127.0.0.1:8080"` or
  `--listen 127.0.0.1:8080` (the flag overrides the config), behind
  Caddy/nginx/Traefik with a real certificate.
- [ ] **Never expose an unsigned server over plain HTTP to untrusted networks.**
  Clients of an unsigned server must add `[trusted=yes]`, which switches off
  index authentication entirely. Prefer `[signing] key_id` (GPG) so clients pin
  your key with `signed-by=`.
- [ ] **Keep `data_dir` outside web roots** and outside shared or world-writable
  directories; it is server state, not static content. Back it up before
  upgrades or bulk deletions.
- [ ] **Cap uploads** with `max_upload_bytes` (larger publishes get `413`) and
  keep the reverse proxy's body limit at least as large.
- [ ] **Rotate immediately on any leak:** replace the token file or env value,
  restart the server, and confirm the old token now gets `401`.

## Configuration (`sydia-server.toml`)
```toml
listen = "127.0.0.1:8080"
data_dir = "/var/lib/sydia-server"
max_upload_bytes = 33554432
admin_token_file = "/etc/sydia/admin.token"
[[repos]]
name = "main"
origin = "Example Repo"
label = "Example Repo"
description = "Packages for jailbroken iOS devices"
suites = ["stable"]
components = ["main"]
architectures = ["iphoneos-arm64", "iphoneos-arm"]
[signing]
key_id = "REPLACE_WITH_GPG_KEY_ID"
```

| Key | Purpose |
| --- | --- |
| `listen` | TCP address the server binds. Keep it loopback; the reverse proxy owns TLS. |
| `data_dir` | Server state directory. Dedicated path, service-user owned, backed up, never in a web root. |
| `max_upload_bytes` | Upper bound for uploads; larger publish requests fail with `413`. |
| `admin_token_file` | File containing the admin bearer token (≥32 chars); used when `SYDIA_ADMIN_TOKEN` is unset. |
| `SYDIA_ADMIN_TOKEN` | Environment variable with the admin bearer token (≥32 chars); checked before `admin_token_file`. Fails closed if unset or weak. |
| `[[repos]] name` | Repository identifier used as the `/{repo}/…` URL segment and in `/api/v1/repos/{repo}`. |
| `origin`, `label`, `description` | Repository identity metadata. |
| `suites`, `components` | Suites served under `/{repo}/dists/{suite}/` (e.g. `stable`) and components inside them (e.g. `main`). |
| `architectures` | Device architectures the repository accepts for publishing, e.g. `iphoneos-arm64`, `iphoneos-arm` (`all` is always accepted). |
| `[signing] key_id` | Optional GPG key ID; when set, the server signs indexes so clients can verify them. |

Run it (create the token file once with `install -d -m 0700 /etc/sydia && (umask 077; openssl rand -hex 32 > /etc/sydia/admin.token)`):

```sh
sydia-server --config sydia-server.toml
sydia-server --config sydia-server.toml --listen 127.0.0.1:8080   # override bind address
```

Confirm value types and defaults against the sample config shipped with your
server release before deploying.

## Endpoints
All paths are relative to the server base URL (`SYDIA_SERVER_URL`). If a
reverse proxy mounts the server under a sub-path such as `https://host/main/`,
include that sub-path in the base URL and prefix every request with it.

### Public and APT content
| Method | Path | Serves |
| --- | --- | --- |
| `GET` | `/healthz` | Health check. |
| `GET` | `/{repo}/dists/{suite}/InRelease` | Clearsigned `Release` (when signing is configured). |
| `GET` | `/{repo}/dists/{suite}/Release` | Unsigned `Release` index with checksums of the index files. |
| `GET` | `/{repo}/dists/{suite}/Release.gpg` | Detached signature over `Release` (when signing is configured). |
| `GET` | `/{repo}/dists/{suite}/{component}/binary-{arch}/Packages` | Uncompressed package index. |
| `GET` | `/{repo}/dists/{suite}/{component}/binary-{arch}/Packages.gz` | Gzip package index. |
| `GET` | `/{repo}/dists/{suite}/{component}/binary-{arch}/Packages.xz` | Xz package index. |
| `GET` | `/{repo}/pool/...deb` | Package payloads referenced by `Filename:` in `Packages`. |

### Management API (`Authorization: Bearer <token>`)
| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/repos` | List repositories. |
| `GET` | `/api/v1/repos/{repo}` | One repository. |
| `GET` | `/api/v1/repos/{repo}/packages` | List packages; optional `?q=` search. |
| `GET` | `/api/v1/repos/{repo}/packages/{name}/{version}/{arch}` | One package. |
| `PUT` | `/api/v1/repos/{repo}/packages` | Publish a raw `.deb` body. |
| `DELETE` | `/api/v1/repos/{repo}/packages/{name}/{version}/{arch}` | Remove a package. |
| `POST` | `/api/v1/repos/{repo}/rebuild` | Rebuild repository indexes. |

`PUT /api/v1/repos/{repo}/packages` requires
`Content-Type: application/vnd.debian.binary-package`; `X-Sydia-SHA256` is an
optional integrity header. Responses: `201 {"package": ...}`, `400
invalid_package`, `401` unauthorized, `409 already_exists`, `413` too large,
`415` wrong content type, `422` with `checksum_mismatch` or
`unsupported_architecture`. URL-encode version strings containing `:` as `%3A`
in path parameters.

## Paid packages, store and push (production)
[sydia-server](https://github.com/stev3fvcks/sydia-server) 0.4 adds a paid-package store and in-house push service configured via `[commerce]` and `[[plugins]]`; full reference: `docs/store-and-push.md` in the sydia-server repository. State lives in `<data_dir>/.sydia/commerce/` (`state.json`, `receipt.key`, both `0600`) — back it up and keep it out of web roots.

| Area | Endpoints (`/store/v1` public, `/api/v1` admin bearer) |
| --- | --- |
| Catalog | Admin `GET/PUT/DELETE /api/v1/repos/{repo}/store/products/{name}`; public `GET /store/v1/meta`, `/store/v1/products`, `/store/v1/repos/{repo}/products` |
| Accounts | `POST /store/v1/accounts` (returns `account_token` and recovery key once); `POST /store/v1/accounts/recover`; `GET /store/v1/me/entitlements` |
| Devices | `POST/GET /store/v1/me/devices`, `DELETE /store/v1/me/devices/{device_id}`; licensed downloads send account bearer and `X-Sydia-Device-Token` when device binding applies |
| Orders/pay | `POST/GET /store/v1/orders`, `GET /store/v1/orders/{id}`, `POST /store/v1/webhooks/payments` (HMAC), `POST /store/v1/webhooks/stripe` (Stripe adapter) |
| Download | `GET /store/v1/download/{repo}/{name}/{version}/{arch}` — entitlement-gated; never serve paid `.deb`s from the public pool |
| Push | `POST /store/v1/push/devices`, `PUT /store/v1/push/devices/topics`, `DELETE /store/v1/push/devices`, `GET /store/v1/push/messages?after=<seq>&wait=<0..20>`; admin `POST /api/v1/repos/{repo}/push/notifications` |
| Plugins | `POST /store/v1/plugins/{name}/push` (plugin `push_token` bearer + topic allow-list); outbound `order.paid`/`entitlement.granted` webhooks HMAC-signed |

- **Price a package (server-side only):**
  ```sh
  curl -fsS -X PUT -H "$AUTH" -H "Content-Type: application/json" \
    -d '{"price_cents": 299}' \
    "$SYDIA_SERVER_URL/api/v1/repos/main/store/products/com.example.sydiatemplate"
  ```
  `DELETE` on the same path removes the price. Never put prices or payment
  secrets in `control`, the package, or the repository.
- **Anti-theft:** pricing writes `<repo>/.sydia/paid.json` and rebuilds indexes:
  the package leaves `Packages`, `Packages.gz` and `Packages.xz` (root and named
  paths) and its public pool `.deb` answers `404`; unpricing restores it. Only
  licensed downloads work while it is paid.
- **Payments:** `[commerce] enabled = true` requires `payment_webhook_secret` (≥32 chars, or `_file`); keep `allow_simulated_payments = false` in production. Providers call `POST /store/v1/webhooks/payments` with `X-Sydia-Signature: sha256=<hex(HMAC-SHA256(secret, raw_body))>` and `{"order_id","provider_txn_id","amount_cents"}`; the server checks the amount and marks the order paid idempotently. Stripe Checkout puts `checkout_url` on orders and completes them via `/store/v1/webhooks/stripe`; see the server's `docs/store-and-push.md` for Stripe keys and redirect URL settings.
- **Receipts:** each entitlement carries an Ed25519-signed `receipt`;
  `GET /store/v1/meta` publishes `receipt_public_key` for offline verification.
  Back up `receipt.key` — losing it breaks offline checks of old receipts.
- **Push:** devices register with topics to get `device_id`, `push_token` and
  `topics`, then long-poll `/store/v1/push/messages` as bearer with
  `after=<last seq>` and `wait=20`. Admin send:
  ```sh
  curl -fsS -X POST -H "$AUTH" -H "Content-Type: application/json" \
    -d '{"topic":"dev.sydia.welcome","title":"Update","body":"Version 1.0.1 is out"}' \
    "$SYDIA_SERVER_URL/api/v1/repos/main/push/notifications"
  ```
- **Plugins:** `[[plugins]]` with `url`/`secret`/`events` sends HMAC-signed
  outbound webhooks; `push_token` + `topics` allow your backend to call
  `POST /store/v1/plugins/{name}/push` with topic restrictions enforced.
- **Safety checks around pricing:** (1) Before: `[commerce]` enabled, webhook secret set, `allow_simulated_payments = false`, package published publicly. (2) After `PUT`: `GET $SYDIA_SERVER_URL/store/v1/products` and `/store/v1/repos/main/products` list the product with the expected `price_cents`; `/store/v1/meta` shows `enabled: true` and a `receipt_public_key`. (3) After `PUT`: public `Packages.gz` has no stanza (`gzip -dc … | grep -c '^Package: com.example.sydiatemplate$'` → `0`) and the old pool URL returns `404`. (4) Roll back with `DELETE`; confirm the stanza returns to `Packages.gz` and the pool URL returns `200`.

## Verify with curl
```sh
export SYDIA_SERVER_URL="https://repo.sydia.dev"
export SYDIA_ADMIN_TOKEN="$(cat /etc/sydia/admin.token)"   # or read from your secret store
AUTH="Authorization: Bearer $SYDIA_ADMIN_TOKEN"
```

1. **Health** (no auth): `curl -fsS "$SYDIA_SERVER_URL/healthz"`.
2. **Authenticated repository list — and confirm it is JSON, not HTML.** An HTML
   body with status 200 almost always means a proxy, captive portal, or wrong
   host answered instead of sydia-server:

   ```sh
   curl -fsS -H "$AUTH" "$SYDIA_SERVER_URL/api/v1/repos"
   curl -sS -o /dev/null -D - -H "$AUTH" "$SYDIA_SERVER_URL/api/v1/repos" | grep -i '^content-type:'
   # expect: content-type: application/json
   ```

3. **Publish with an explicit SHA-256** (`422 checksum_mismatch` if header and
   body disagree), then rebuild indexes:

   ```sh
   DEB="dist/com.example.sydiatemplate_1.0.0_iphoneos-arm64.deb"
   SHA="$(shasum -a 256 "$DEB" | awk '{print $1}')"   # Linux: sha256sum "$DEB" | awk '{print $1}'
   curl -sS -o /tmp/sydia-put.json -w '%{http_code}\n' -X PUT \
     -H "$AUTH" -H "Content-Type: application/vnd.debian.binary-package" \
     -H "X-Sydia-SHA256: $SHA" --data-binary @"$DEB" \
     "$SYDIA_SERVER_URL/api/v1/repos/main/packages"     # 201 -> {"package": ...}
   cat /tmp/sydia-put.json
   curl -fsS -X POST -H "$AUTH" "$SYDIA_SERVER_URL/api/v1/repos/main/rebuild"
   ```

4. **Fetch the indexes** (`main` repository, `stable` suite, `main` component)
   and confirm the stanza shows the expected `Version`, `Architecture`,
   `Filename`, `Size` and `SHA256`:

   ```sh
   curl -fsS "$SYDIA_SERVER_URL/main/dists/stable/Release" | sed -n '1,40p'
   curl -fsS "$SYDIA_SERVER_URL/main/dists/stable/main/binary-iphoneos-arm64/Packages.gz" \
     | gzip -dc | grep -A12 '^Package: com.example.sydiatemplate$'
   ```

5. **Download from the pool and re-check the hash.** Take `Filename:` from the
   stanza (relative to the repository base):

   ```sh
   curl -fsS -o /tmp/pool.deb "$SYDIA_SERVER_URL/main/$FILENAME"
   shasum -a 256 /tmp/pool.deb "$DEB"    # hashes must match
   ```

6. **Delete one package** when rolling back, then rebuild again:
   `curl -fsS -X DELETE -H "$AUTH" "$SYDIA_SERVER_URL/api/v1/repos/main/packages/com.example.sydiatemplate/1.0.0/iphoneos-arm64"`.

## Client sources and how verification works
```
deb [trusted=yes] https://repo.sydia.dev/ stable main
deb [signed-by=/etc/apt/keyrings/sydia.gpg] https://repo.sydia.dev/ stable main
```

- The official instance is served at the host root (`https://repo.sydia.dev/`),
  then come the suite (`stable`) and component (`main`). Self-hosted multi-repo
  servers keep the repository segment (`https://host/<repo>/`); setting
  `root_repo = "main"` in the config serves one repository at the root.
- For the signed form, fetch the keyring first:
  `curl -fsSL https://repo.sydia.dev/sydia-archive-keyring.gpg -o /etc/apt/keyrings/sydia.gpg`.
- **Unsigned server:** clients need `[trusted=yes]`. That disables index
  signature checks, so anybody who can tamper with the response can serve
  packages. Acceptable only over HTTPS to a server you control; never on plain
  HTTP.
- **Signed server:** configure `[signing] key_id`, publish the public key on the
  device keyring, reference it with `signed-by=`, and remove `trusted=yes`.
- **Checksum chain:** APT fetches `InRelease` (or `Release` + `Release.gpg`),
  verifies its signature when signed, then checks each downloaded index
  (`Packages`, `Packages.gz`, `Packages.xz`) against the sizes and hashes listed
  in `Release`. Each `.deb` is then verified against the `Size`, `SHA256` (and
  other hashes) in its `Packages` stanza before installation. `Release` hashes
  protect downloads only if the `Release` file itself is authentic — that is
  what signing adds.

## Troubleshooting client refresh failures
| Symptom | Check |
| --- | --- |
| `Release` returns 404 | Repository name, suite, and base path: `GET $SYDIA_SERVER_URL/main/dists/stable/Release`. |
| `Release` 200 but `Packages.gz` 404 | Component or architecture: path must be `{component}/binary-{arch}`, and `{arch}` must be in the repo's `architectures`. |
| Client says it "does not have a Release file", browser shows a login page or HTML | Wrong `SYDIA_SERVER_URL`/sub-path, or a proxy is intercepting. Confirm `content-type: application/json` on the API. |
| Package is in `list_packages` but not in `Packages` | Wrong architecture for the device, or indexes not rebuilt: `POST /api/v1/repos/main/rebuild`. |
| Signature error on device | Signed server but key missing/mismatched → install the key and add `signed-by=`. Unsigned server with `signed-by=` → remove it (use `[trusted=yes]` over HTTPS only). |
| Client still sees old package list | Client cached the index; refresh again after confirming `Release` and `Packages.gz` changed on the server. Bump `Version` for every release. |
| Management API returns `401` | Token missing, edited, or shorter than 32 chars (server fails closed); re-copy it from `admin_token_file` or env. |
| Publish returns `413` / `422 unsupported_architecture` | Package exceeds `max_upload_bytes`; or add the package's architecture to the repo's `architectures` in the TOML and restart. |
| Package vanished from `Packages` / pool returns `404` | It is priced as paid: expected anti-theft behavior. Check `GET /api/v1/repos/main/store/products`; `DELETE` the price to restore. |
| Paid download returns `401`/`403 entitlement_required` | Missing/invalid account token, no entitlement, or missing/wrong `X-Sydia-Device-Token` when device binding is required. |
| Order stuck pending after payment | Provider webhook failed signature/amount checks or Stripe webhook URL/secret is wrong; inspect `GET /api/v1/repos/main/store/orders` and server logs. |

## Related repositories
[sydia-server-mcp](https://github.com/stev3fvcks/sydia-server-mcp) ·
[sydia-package-mcp](https://github.com/stev3fvcks/sydia-package-mcp) ·
[sydia-package-template](https://github.com/stev3fvcks/sydia-package-template) ·
[sydia-sdk](https://github.com/stev3fvcks/sydia-sdk) ·
[Sydia](https://github.com/stev3fvcks/Sydia) ·
[repository README](../../README.md)
