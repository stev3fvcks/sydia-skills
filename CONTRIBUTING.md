# Contributing

Thanks for improving the Sydia agent skills.

## Adding or changing a skill

1. Create `skills/<name>/SKILL.md` where `<name>` matches
   `^[a-z0-9]+(-[a-z0-9]+)*$`.
2. Start with frontmatter containing **only** `name` and `description`:

   ```yaml
   ---
   name: my-skill
   description: What it does. Use when … (specific triggers, at most 1024 characters).
   ---
   ```

3. Write the body for an agent that is about to act: short sections, concrete
   commands or tool calls, tables, checklists, security rules, failure modes.
   Keep it scannable (roughly 80–200 lines) and avoid filler.
4. **Do not invent interfaces.** Tool names, flags, environment variables,
   config keys, endpoints and status codes must match the sibling repositories:
   - [sydia-server](https://github.com/stev3fvcks/sydia-server)
   - [sydia-server-mcp](https://github.com/stev3fvcks/sydia-server-mcp)
   - [sydia-package-mcp](https://github.com/stev3fvcks/sydia-package-mcp)
   - [sydia-package-template](https://github.com/stev3fvcks/sydia-package-template)
   - [sydia-sdk](https://github.com/stev3fvcks/sydia-sdk)
   - [Sydia](https://github.com/stev3fvcks/Sydia)

   If you cannot verify a flag or field, leave it out or describe the behavior
   without inventing syntax.
5. Relative links must point at files that exist (for example
   `[repository README](../../README.md)`). Sibling-repository links must use
   their canonical `https://github.com/stev3fvcks/<repo>` URLs.
6. Never include real tokens, hostnames, private keys, or personal data — in
   examples use placeholders such as `https://repo.example.com` and `…`.
7. Add the skill to the catalog table in `README.md` and note the change in
   `CHANGELOG.md` under `Unreleased`.

## Before opening a pull request

```sh
python3 scripts/validate_skills.py          # must print OK and exit 0
python3 scripts/validate_skills.py --json
python3 -m compileall -q scripts            # must exit 0
```

CI runs the same checks on Python 3.12.

## Reporting problems

Open a GitHub issue describing the skill, the agent you use, and what went
wrong. For security problems (for example a leaked token in a skill or example),
do not open a public issue — report it privately through GitHub's security
advisory feature on the affected repository.

## License

By contributing you agree that your contributions are licensed under
`GPL-3.0-or-later`, the same license as this repository. See [LICENSE](LICENSE).
