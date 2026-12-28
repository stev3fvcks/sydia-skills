---
name: sydia-package-authoring
description: Author, validate, build, and sell deterministic Debian (.deb) packages for jailbroken iOS (Cydia, Sileo, Zebra) using sydia-package-template or the sydia-package-mcp tools. Use when creating a tweak or utility package, editing control metadata (Package, Version, Architecture iphoneos-arm64 vs iphoneos-arm, Depends, Provides, Conflicts, Depiction, Icon, Description folding), placing payload files under layout/, writing preinst, postinst, prerm or postrm scripts, running validate_control or build_package, fixing control validation errors, checking file modes and reproducibility, or selling a package and pushing updates through the sydia-server paid store with sydia-sdk.
---

# Sydia package authoring
A Sydia package project has one layout:

```
control                                  # metadata
layout/...                               # payload tree (rootfs-relative)
scripts/{preinst,postinst,prerm,postrm}  # optional maintainer scripts
```

Two interchangeable toolchains work on it:

- **[sydia-package-template](https://github.com/stev3fvcks/sydia-package-template)** — `scripts/validate.py`, `scripts/build.py`, `scripts/inspect_deb.py`, `Makefile`, tests. Python 3.11+ standard library only.
- **[sydia-package-mcp](https://github.com/stev3fvcks/sydia-package-mcp)** — MCP stdio tools confined to `SYDIA_PACKAGE_WORKSPACE`: `validate_control {control}`, `create_package {directory, control, files?}`, `build_package {directory, output?}`, `inspect_deb {path}`, `list_packages {directory?}`.

## Workflow checklist
- [ ] 1. Scaffold from the template or with `create_package`.
- [ ] 2. Edit `control` field by field (section 2).
- [ ] 3. Put payload files under `layout/` (section 3).
- [ ] 4. Optionally write maintainer scripts (section 4).
- [ ] 5. Validate until there are zero errors (section 6).
- [ ] 6. Build a deterministic `.deb`, then inspect it.
- [ ] 7. Publish with the `sydia-repository-publishing` skill.

## 1. Scaffold
```sh
git clone https://github.com/stev3fvcks/sydia-package-template com.yourname.tweak
cd com.yourname.tweak
rm -rf .git && git init -b main
# edit control, layout/, scripts/
make test && make build
```

With sydia-package-mcp, call `create_package {directory, control, files?}`
inside `SYDIA_PACKAGE_WORKSPACE` to write `control` and `layout/` in one step:
`directory` is workspace-relative and must be new or an empty directory, and
`files` optionally maps layout-relative paths (for example
`Library/Application Support/MyTweak/README.txt`) to UTF-8 text content.
Every path you pass to the MCP tools must stay inside the workspace root.

## 2. `control` — field by field
```text
Package: com.yourname.tweak
Name: My Tweak
Version: 1.0.0
Architecture: iphoneos-arm64
Priority: optional
Section: Tweaks
Maintainer: Your Name <you@example.com>
Author: Your Name <you@example.com>
Depends: firmware (>= 15.0), mobilesubstrate
Provides: com.yourname.tweak-virtual
Conflicts: com.other.samefeature
Replaces: com.other.samefeature
Homepage: https://github.com/yourname/my-tweak
Depiction: https://yourname.github.io/depiction/com.yourname.tweak
Icon: https://yourname.github.io/icons/com.yourname.tweak.png
Tag: purpose::extension, compatible::ios
Description: One-line synopsis of what the tweak does
 Longer description line one.
 .
 Paragraph two after a blank line encoded as " .".
```

| Field | What to write |
| --- | --- |
| `Package` | Reverse-DNS lowercase identifier, e.g. `com.yourname.tweak`. Must match `^[a-z0-9][a-z0-9+.-]+$` and be ≤128 chars. Changing it later makes a different package. |
| `Name` | Display name shown in Sileo/Cydia/Zebra. |
| `Version` | Debian version `[epoch:]upstream[-revision]`. `1.0.0`, `1:2.0.0-1`, `2.0~beta1` are valid; `~` sorts before the release (`2.0~beta1` < `2.0`). No spaces, underscore or trailing `-`. Bump for every published build. |
| `Architecture` | `iphoneos-arm64` = rootless (modern default), `iphoneos-arm` = legacy rootful, `all` = architecture-independent data. Anything else only warns but clients may ignore it. |
| `Priority` / `Section` | `optional` / `Tweaks` or `Utilities`, `Themes`, `Development`, … |
| `Maintainer` | `Your Name <you@example.com>`. Missing or no `<email>` gives a warning. |
| `Author` | Optional, same `Name <email>` shape. |
| `Depends` | Comma-separated dependencies with version constraints in parentheses, e.g. `firmware (>= 15.0), mobilesubstrate`. Alternatives are written with a vertical bar (example below the table). |
| `Pre-Depends`, `Conflicts`, `Replaces`, `Provides` | Optional. `Conflicts`/`Replaces` for packages you supersede; `Provides` for virtual names (do not list your own package name). |
| `Homepage`, `Depiction`, `SileoDepiction`, `Icon` | `http(s)` URLs only; non-http(s) values warn. |
| `Tag` | Comma-separated tags, e.g. `purpose::extension, compatible::ios`. |
| `Installed-Size` | Leave it out or set `0`. The builder replaces it with `ceil(payload_bytes / 1024)` KiB (or `0` when the payload is empty). Any non-integer value is an error. |
| `Description` | First line is a non-empty synopsis (keep ≤120 chars). Every continuation line starts with exactly **one space**; a blank line is written as ` .`. Raw blank lines in `control` are errors. |

Dependency alternatives (means "`foo` ≥ 1.0 **or** `bar`"):

```text
Depends: foo (>= 1.0) | bar
```

Only `Description` may continue onto following lines. An indented line after
any other field (for example under `Depends`) is rejected as newline injection.

## 3. `layout/` — the payload tree
`layout/` mirrors the package root. On rootless devices (`iphoneos-arm64`)
packages install under `/var/jb`, so `layout/Library/Application Support/Foo/x`
lands at `/var/jb/Library/Application Support/Foo/x`. On rootful devices
(`iphoneos-arm`) the same tree lands under `/`. Never prefix paths with
`var/jb` or a leading `/` yourself.

- Directories are stored `0755`; regular files `0644`, or `0755` when the
  executable bit is set on the source file (`chmod +x`).
- Symlinks are allowed only when **relative**, with **no `..`** in the target,
  and resolving inside `layout/`. Absolute symlinks fail the build.
- FIFOs, sockets and device nodes fail the build.
- Delete `.DS_Store` and editor junk before building; the builder warns but
  still packages whatever is in `layout/`.

## 4. Maintainer scripts (`scripts/`)
Only `preinst`, `postinst`, `prerm`, and `postrm` are packaged (as `./<name>`,
mode `0755`, inside `control.tar.gz`). Other files in `scripts/` are ignored.
**The build never executes them**; they run later as root on the device.

- [ ] Shebang `#!/bin/sh`, POSIX sh only, no bashisms (`sh -n scripts/postinst` must pass).
- [ ] `set -eu`; handle `$1` (`configure`, `remove`, `upgrade`, `abort-upgrade`, …).
- [ ] Idempotent, quiet, fast, and exits `0` on success.
- [ ] **No network access**, no secrets, no destructive commands.
- [ ] Only touch files the package owns; `prerm` must never fail an upgrade.
- [ ] Guard optional tools with `command -v tool >/dev/null 2>&1` and fall back with `|| true`.

```sh
#!/bin/sh
set -eu
if [ "$1" = "configure" ] && command -v uicache >/dev/null 2>&1; then
    uicache -a >/dev/null 2>&1 || true
fi
exit 0
```

Do not run maintainer scripts on your workstation to "test the build" — check
syntax with `sh -n` and test behavior only on a disposable jailbroken device.

## 5. Validate, build, inspect
With the template repo:

```sh
python3 scripts/validate.py control          # exit 0 = valid, 1 = errors
make test                                    # unit tests
make build                                   # -> dist/<Package>_<Version>_<Architecture>.deb
python3 scripts/build.py --json              # path, size, sha256, sha1, md5, installed_size, control
SOURCE_DATE_EPOCH=1700000000 make build      # pin tar mtimes for reproducibility
make inspect                                 # ar members, control file, payload entries
```

With sydia-package-mcp:

| Tool | Use |
| --- | --- |
| `validate_control {control}` | Check control text with the same rules before writing files. |
| `create_package {directory, control, files?}` | Scaffold a new project in a new or empty workspace directory; `files` maps layout-relative paths to UTF-8 text content. |
| `build_package {directory, output?}` | Build the `.deb` from `directory` (workspace-relative); `output` is optional and confined to the workspace. |
| `inspect_deb {path}` | Review ar members, control fields and payload entries of a built `.deb`. |
| `list_packages {directory?}` | List built `.deb` files directly inside `directory` (default `dist/`) with name, path, size and sha256. |

Both toolchains build deterministically: gzip-compressed tarballs, `uid`/`gid`
0, mtime 0 or `SOURCE_DATE_EPOCH`, and ar members in the order
`debian-binary`, `control.tar.gz`, `data.tar.gz`. Build twice and compare
`sha256` to confirm nothing nondeterministic slipped in.

## 6. Common validation errors and fixes
| Error or warning | Cause | Fix |
| --- | --- | --- |
| `missing required field 'Version'` | Required field absent | Add `Version: 1.0.0` (also required: `Package`, `Architecture`, `Description`). |
| `Package: '…' is invalid` | Uppercase, underscore, leading `-`/`.`, or single character | Use `com.yourname.tweak`. |
| `Version: '…' is not a valid Debian version` | Space, underscore, `!`, leading `-`, trailing `-` | Use `1.0.0` / `1:2.0.0-1` / `2.0~beta1`. |
| `field 'Depends' does not allow continuation lines` | Indented line after a single-line field | Keep the field on one line; only `Description` folds. |
| `blank lines are not allowed in control` | Raw empty line | In `Description` write ` .`; elsewhere delete the line. |
| `duplicate field 'X'` | Field defined twice | Keep one occurrence. |
| `forbidden control character U+000D` | CRLF line endings | Convert the file to LF. |
| `invalid field name` / `expected 'Field: value'` | Typo, space before `:`, or missing colon | Write `Field: value`. |
| `Installed-Size: '…' must be a non-negative integer` | Manual size text | Delete the field; the builder computes it. |
| `Architecture: '…' is invalid` | Uppercase or punctuation | Lowercase letters, digits, `-`: e.g. `iphoneos-arm64`. |
| `Description: synopsis … must not be empty` | Nothing after `Description:` | Put the synopsis on the `Description:` line. |
| `Architecture: '…' is not one of iphoneos-arm64, iphoneos-arm, all` (warning) | Typo or non-iOS arch | Use one of the three listed values. |
| `Maintainer: … has no <email>` (warning) | Missing or malformed maintainer | Write `Your Name <you@example.com>`. |
| `Description: synopsis is … characters` (warning) | Synopsis too long | Shorten to ≤120 characters. |
| `Depiction: … should be an http(s) URL` (warning) | Non-HTTP URL | Use `https://…`. |
| `symlink … '..' is not allowed` / `absolute symlink targets are not allowed` | Unsafe symlink | Point to a relative path inside `layout/` without `..`. |
| `unsupported entry under layout/` | FIFO, socket, or device file | Remove it. |

## Security rules
- **Never put secrets** (tokens, keys, certificates, private URLs) in
  `control`, `layout/`, or scripts — anyone who downloads the `.deb` can read them.
- Treat maintainer scripts as root code: review every line, keep them minimal
  and idempotent, and never call the network.
- Do not run maintainer scripts, `preinst` hooks, or anything from `layout/` as
  part of building or testing on your workstation.
- Declare dependencies you actually need, with exact package names.
- Keep the build offline and stdlib-only; do not add post-build shell steps
  that rewrite the `.deb` outside the builder.

## Selling a package and pushing updates
Pricing is **server-side only**. After publishing, mark the package paid with `PUT /api/v1/repos/{repo}/store/products/{name}` body `{"price_cents": N}` (admin bearer token, or the `sydia-server-mcp` equivalent); `DELETE` on the same path unprices it. Never put a price, payment secret, API key or plugin token in `control`, `layout/`, or scripts — anyone who downloads the `.deb` can read them. While paid, the package disappears from public `Packages*`/pool and is only fetched through the entitlement-gated `GET /store/v1/download/{repo}/{name}/{version}/{arch}`.

Integrate [sydia-sdk](https://github.com/stev3fvcks/sydia-sdk) in your app or tweak: `SydiaSDK` is an Objective-C core (Foundation only, iOS 12+) and `SydiaSDKSwift` the Swift overlay (iOS 13+ offline Ed25519 receipt verification). Full guide and runnable samples live in [sydia-package-template](https://github.com/stev3fvcks/sydia-package-template) (`docs/SydiaSDK.md`, `examples/SydiaSDKExample.swift`, `examples/SydiaSDKExample.m`); server reference is `docs/store-and-push.md` in [sydia-server](https://github.com/stev3fvcks/sydia-server).

1. **Account:** `POST /store/v1/accounts` once; save `account_token` and the recovery key in the Keychain. `POST /store/v1/accounts/recover` restores an account from the recovery key.
2. **Catalog:** fetch all products (`GET /store/v1/products`) or one repo (`GET /store/v1/repos/{repo}/products`); product metadata carries title, synopsis, version, architecture, section, sizeBytes, installedSizeKiB and sha256.
3. **Buy:** `POST /store/v1/orders` returns an order; if Stripe Checkout is configured it includes `checkout_url` — open it. The provider adapter calls the server webhook (`/store/v1/webhooks/payments` HMAC or `/store/v1/webhooks/stripe`). Never grant access from client-side payment success; refresh `GET /store/v1/me/entitlements` instead.
4. **Device binding:** register the device (`POST /store/v1/me/devices` / `registerDeviceWithID:name:`), persist its device token, and send `X-Sydia-Device-Token` with the account bearer on licensed downloads (`401`/`403 entitlement_required` when missing or not owned).
5. **Verify + restore:** `GET /store/v1/me/entitlements` lists purchases and signed receipts; verify offline with `SydiaSDKSwift.verifyReceipt` using `receipt_public_key` from `GET /store/v1/meta`.
6. **Push:** register a device/topic with `SydiaPushClient` and long-poll `/store/v1/push/messages`; send updates from the admin API or your plugin backend (`POST /store/v1/plugins/{name}/push` with the plugin push token, topic allow-list enforced). Outbound `order.paid`/`entitlement.granted` plugin webhooks are HMAC-signed with `X-Sydia-Signature`.

```swift
import SydiaSDKSwift

let store = SydiaStoreClient(baseURL: URL(string: "https://repo.sydia.dev")!)
store.createAccount { account, _ in
    guard let account else { return }
    Keychain.save(account.accountToken, for: "sydia.account") // also save recovery key
    store.updateAccountToken(account.accountToken)
}
store.fetchProductsForRepo("main") { products, _ in
    // product.priceCents is the server-side price; show product.formattedPrice
}
store.createOrder(forRepo: "main", product: "com.yourname.tweak") { order, _ in
    guard let order, let url = order.checkoutURL else { return }
    // open url in a web view; then fetchEntitlements and verifyReceipt
}
```

## Pre-publish checklist
- [ ] `Package`, `Version`, `Architecture` match the intended release; `Version` was bumped.
- [ ] Validation exits 0 with no unexpected warnings.
- [ ] Tests pass; two builds give the same `sha256`.
- [ ] Maintainer scripts pass `sh -n`, make no network calls, and are safe to re-run.
- [ ] `layout/` holds only intended files, with correct executable bits and no `.DS_Store`.
- [ ] Record the `.deb` path and `sha256` for publishing.

Next: use the `sydia-repository-publishing` skill. Related repos:
[sydia-package-mcp](https://github.com/stev3fvcks/sydia-package-mcp),
[sydia-server](https://github.com/stev3fvcks/sydia-server),
[sydia-package-template](https://github.com/stev3fvcks/sydia-package-template),
[sydia-sdk](https://github.com/stev3fvcks/sydia-sdk),
[Sydia](https://github.com/stev3fvcks/Sydia), and the
[repository README](../../README.md).
