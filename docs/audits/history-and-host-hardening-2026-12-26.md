# Repository history sanitization & host hardening — 2026-12-26

> **Historical snapshot (2026-12-26).** This file records the security remediation
> performed at this date, not a current contract. Current guides:
> [`docs/README.md`](../README.md), [`docs/operations.md`](../operations.md).

## Incident

`docs/operations.md` was first added in old commit `cd141ce` with deployment-specific
details (the host checkout path containing the owner username and the Tailscale
address). Later commit `ab40257` replaced that file with generic placeholders, but
the pre-sanitization blobs remained reachable through Git history, so the GitHub
repository had been kept private.

## Remediation

- Rewrote the `main` history with `git-filter-repo --replace-text` (literal
  replacements for the host repo path, Tailscale host/URL, and username replaced by
  `<repo>`, `<base-url>`/`<bind-host>:<port>`, and `<owner>`). The resulting current
  tree was unchanged (`8cc774a66522dacc2bf67f21edaa42377632e2a8`).
- Deleted stale local refs (T3 checkpoint refs and old remote-tracking refs),
  expired reflogs, and ran `git gc --prune=now --aggressive`. Scanned all 84 rewritten
  commits and 1,712 reachable objects with the secret/host patterns: **0 matches**;
  `git fsck --full --unreachable --no-reflogs` clean.
- Closed the four Dependabot PRs and deleted their remote branches, force-pushed the
  rewritten `main` to GitHub, and verified `scripts/secret_scan.py --history` passes.
- Added a history scan to `scripts/secret_scan.py` (`--history`) and CI
  (`fetch-depth: 0` in the checks job) so host paths/CGNAT IPs/secrets cannot
  re-enter history silently.
- Because closed PR refs/caches kept old commits reachable on GitHub, the old
  private repository was deleted and recreated under the same name with the
  user-provided `delete_repo` authorization; only the rewritten `main` was pushed.
  GitHub returns `422 No commit found` for old SHA `cd141ce…`; old PR refs are gone.
  A fresh clone verifies 1,735 objects with **0 sensitive blob matches** and only
  `refs/heads/main` at the sanitized head.
- Old commit SHAs cited in dated historical notes refer to pre-rewrite history and
  are no longer resolvable; they are historical labels only.

## Host systemd user unit

The host unit (mode `600`, outside git) was hardened with:
`NoNewPrivileges=true`, `PrivateTmp=true`, `ProtectSystem=strict`,
`ProtectHome=read-only`, `ReadWritePaths=<repo>/data`, `RestrictNamespaces=yes`,
`RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`, `RestrictRealtime=yes`,
`RestrictSUIDSGID=yes`, `LockPersonality=yes`, `UMask=0077`, `MemoryMax=512M`.
`PrivateDevices=yes` and `ProtectKernelTunables/Modules/ControlGroups` caused
`status=218/CAPABILITIES` in this host's unprivileged user manager and are omitted;
documented in `docs/operations.md`. Service restarted active and `/healthz` returned
`{"status":"ok","version":"0.1.0","db":"ok"}`.

## Residual

- Follow-up same day: MIT License selected and added (`LICENSE`, README updated);
  repository made public after sanitized history recreation.
- Real external SMTP/webhook/TLS, live OpenCode, human usability/screen-reader/native
  Indonesian/browser-device matrix, and a real-data host backup/key-loss drill remain
  manual/external.
