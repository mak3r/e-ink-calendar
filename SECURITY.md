# Security — Secret & Credential Handling Conventions

**Read this before touching any authentication, OAuth, or config-loading code.**

This document formalizes the Security Considerations agreed in the approved
architecture plan. It is the source material `qa` pulls from when writing the
revoke/rotate procedure in `docs/runbook.md`.

---

## 1. Secrets live outside the repo checkout — always

Tokens, OAuth client secrets, and `config.yaml` are **never** stored in the
repository working tree, not even git-ignored. They live in a dedicated
per-user config directory:

```
~/.config/eink-calendar/
├── config.yaml            # runtime configuration
├── client_secret.json     # Google OAuth client secret (downloaded from Cloud Console)
└── token.json             # cached OAuth refresh/access token (created on first auth)
```

- Code MUST resolve these paths from `$XDG_CONFIG_HOME/eink-calendar/`
  (falling back to `~/.config/eink-calendar/`), never from a path inside the
  checkout or the current working directory.
- No `config.yaml`, `client_secret*.json`, `token.json`, or `credentials.json`
  may ever be added to the repo. `.gitignore` carries defense-in-depth patterns
  for these names (see `.gitignore` "Project-specific patterns"), but the
  primary rule is that they simply do not exist inside the checkout.
- Test fixtures use clearly fake placeholder values only (see `.gitleaks.toml`
  allowlist) and live under `test/`.

## 2. OAuth scope is `calendar.readonly` and is frozen

- The application requests exactly one scope:
  `https://www.googleapis.com/auth/calendar.readonly`.
- This scope MUST NOT be silently widened. Any change to the requested scope
  set is a security-reviewed change: open a `type/security` issue, get explicit
  human approval, and update this document before merging.
- A widened scope also forces every user through the Google consent screen
  again — treat scope as a stable public contract.

## 3. Authorizing Google account requirements

The Google account used to authorize the app (the account whose calendar is
read) MUST satisfy all of the following:

- **2-Factor Authentication is enabled.** No exceptions.
- **Not enrolled in the Advanced Protection Program (APP).** APP blocks most
  third-party OAuth access and will break token refresh. Check this *before*
  choosing which account to authorize; if the intended account is in APP,
  choose a different account or a dedicated one.
- Prefer a **dedicated account** (or at least one where calendar read exposure
  is acceptable) rather than a primary personal account.

## 4. OAuth consent screen: publishing status must be "In production"

- In Google Cloud Console, the OAuth consent screen MUST be set to publishing
  status **"In production"**.
- If it is left in **"Testing"**, Google expires refresh tokens after **7 days**,
  which silently breaks the calendar sync one week after every re-auth.
- "In production" for an unverified app used only by its owner is expected and
  acceptable here; the unverified-app warning on the consent screen is normal.

## 5. Systemd service runs as a dedicated non-privileged user

- The deployment systemd unit MUST run the service as a **dedicated,
  non-sudo system user** (e.g. `eink-calendar`), not `root` and not a human
  login user.
- That user owns `~/.config/eink-calendar/` (i.e. the service user's own home /
  config dir), and those files are mode `0600` (token/secret) or `0640`
  (config).
- `data/last_render.png` is a picture of the family's calendar and is personal
  data. Its confidentiality is **defence-in-depth**, not umask-only:
  - `display.base.archive_image()` MUST create it mode `0600` explicitly
    (open with `O_CREAT` at `0600`, or `os.chmod` after save), regardless of
    the process umask — the same guarantee `local_files.write_private_text()`
    gives the cache and token files. It MUST NOT rely on `UMask=0077` alone,
    since the render also runs outside systemd (dev loop, `render_once.py`,
    cron, a future non-systemd deploy).
  - `archive_image()` MUST constrain the target to the configured data dir and
    reject/adjust a path that resolves elsewhere.
  - The archive code path is owned by `developer`; this states the requirement
    it must meet (tracked in #93).
- The unit MUST still set `UMask=0077` as the backstop for any other file the
  service writes outside `write_private_text()` / `archive_image()`.
- The unit applies systemd sandboxing: `NoNewPrivileges=true`,
  `ProtectSystem=strict`, `ProtectHome=read-only` with `ReadWritePaths=` scoped
  to the checkout's `data/` and the service user's config dir, `PrivateTmp=true`,
  `ProtectKernelTunables=true`, `ProtectKernelModules=true`,
  `ProtectControlGroups=true`, `RestrictRealtime=true`, `RestrictSUIDSGID=true`,
  `LockPersonality=true`.
- Device access (SPI/GPIO) is left at the default policy until hardware
  bring-up; tightening to `DevicePolicy=closed` + explicit `DeviceAllow=` for
  the Inky panel's `/dev` nodes is tracked for the bring-up phase and must be
  verified against real hardware.
- Final unit content is owned by `gitops-manager`; this section states the
  security requirements it must meet, and is kept in sync with
  `systemd/eink-calendar.service` as that file changes.

## 6. Dependency pinning & supply-chain integrity

The device is designed to run unattended indefinitely, so a dependency it
installs today it may still be installing — unreviewed — a year from now. Loose
version ranges mean every venv rebuild or `scripts/deploy.sh code` run resolves
whatever PyPI / piwheels serve at that moment (this already caused #60, where
`Pillow>=10.0` resolved to 12.3.0 and broke all rendering).

Requirements the deploy path MUST meet:

- **A fully pinned, hash-locked deploy manifest.** `requirements.lock` is
  generated from `requirements-base.txt` + `requirements-pi.txt` with
  `pip-compile --generate-hashes` (or `uv pip compile --generate-hashes`).
  Every entry is `==`-pinned and carries `--hash=` lines, including transitive
  dependencies.
- **Installs use `--require-hashes`.** Both `scripts/deploy.sh` and
  `docs/runbook.md` §5 install the Pi runtime from `requirements.lock` with
  `pip install --require-hashes -r requirements.lock`, never from the loose
  `requirements-*.txt` files.
- **Loose ranges stay out of the runtime.** `requirements-base.txt` /
  `requirements-pi.txt` remain the human-edited inputs; `requirements-dev.txt`
  may keep ranges since it never reaches the device.
- **Deliberate refresh cadence.** The lock is regenerated and reviewed on a
  schedule, not incidentally. The `Dependency Audit` workflow
  (`.github/workflows/dependency-audit.yml`) runs `pip-audit` weekly and on
  every dependency change, and enforces the hash-lock policy above once
  `requirements.lock` exists. A failing audit on a schedule, manual or push
  run opens (or comments on) a `persona/security` + `type/security` issue
  titled "Dependency Audit is failing", so a red weekly run cannot go
  unnoticed (#232). No `--ignore-vuln` exceptions are allowed without a
  `type/security` issue recording the review.
- **Keep the audit schedule alive.** GitHub disables scheduled workflows after
  60 days without repository activity, and a disabled workflow reports
  nothing. From day 45 the weekly run opens a warning issue; respond by
  pushing any commit, or, if it is already disabled, run
  `gh workflow enable dependency-audit.yml` and check
  `gh workflow list --all`.
- Final lock content, `scripts/deploy.sh`, and `requirements-*.txt` are owned by
  `gitops-manager`; `docs/runbook.md` §5 by `qa`. This section states the
  security requirements those must meet.

---

## 7. External PR Guard (`pull_request_target`)

`.github/workflows/external-pr-guard.yml` runs on every PR
(`opened`/`reopened`/`synchronize`). It calls `repos.checkCollaborator` for the
PR author: collaborators are left alone; anyone else gets a comment, and the PR
is closed and its conversation locked. This repository accepts contributions
from the maintainer only.

**Dependency on a repo Actions policy.** The guard uses the
`pull_request_target` trigger, which runs with a write-scoped `GITHUB_TOKEN`
even for PRs from untrusted forks. Since **2026-12-02** GitHub blocks
`pull_request_target` in public repositories by default. This repo has an
Actions event policy that allows `pull_request_target` for
**`.github/workflows/external-pr-guard.yml` only**. No other workflow may use
the trigger. Without that policy every run ends in `startup_failure` and the
guard protects nothing (this happened 2026-12-13 to 2026-12-16; see #241/#242).
References: [changelog](https://blog.github.com/changelog/2026-12-02-github-actions-will-block-pull-request-target-by-default-in-affected-public-repo/),
[policy how-to](https://docs.github.com/actions/how-tos/administer/control-workflow-execution),
[secure use](https://gh.io/securely-using-pull_request_target).

**How to check it is still allowed:**

- `gh run list --workflow external-pr-guard.yml --limit 10` shows `success`
  for recent PRs. Any `startup_failure` means the policy is missing or was
  narrowed.
- Repo **Settings → Actions → Policy insights** shows no blocked
  `pull_request_target` runs for this workflow.

**Rules for this workflow (do not relax without a `type/security` review):**

- It MUST NEVER check out, build, install, or run PR code: no
  `actions/checkout` of the PR head and no artifacts from the PR.
- It MUST NEVER interpolate `${{ github.event.* }}` or other PR-controlled text
  (titles, bodies, branch names, logins) into `script:` or `run:`. Read PR data
  from `context.payload` inside the script only.
- `permissions:` stays least-privilege: `pull-requests: write` only. That
  covers comment, close, and lock on a PR. `checkCollaborator` needs only the
  Metadata read access that `GITHUB_TOKEN` always has.
- Third-party actions are pinned to a full commit SHA with a version comment
  (currently `actions/github-script@ed59741… # v8.0.0`).
- The collaborator check fails closed: only a `404` marks the author as
  external. Any other error fails the job without closing the PR, so a token
  or API problem can never close a maintainer's PR.

---

## Revoke / rotate (summary — full procedure lives in `docs/runbook.md`)

- **Revoke:** remove the app's access at
  <https://myaccount.google.com/permissions> for the authorizing account, then
  delete `~/.config/eink-calendar/token.json`.
- **Rotate client secret:** create a new client secret in Google Cloud Console,
  replace `~/.config/eink-calendar/client_secret.json`, delete
  `token.json`, restart the service, and complete the auth flow again.
- **Rotate token only:** delete `~/.config/eink-calendar/token.json` and
  re-run the auth flow; the client secret is unchanged.

---

## Reporting a vulnerability

This is a single-owner hobby deployment. Report security concerns by opening a
GitHub issue labeled `type/security` + `persona/security`.
