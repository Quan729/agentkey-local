# Security model

## Who can use a credential

This is a convenience tool for a trusted Windows account. Anyone running code as that user may be able to call DPAPI, change approvals or read process memory. Treat every approved folder, linked worktree, executable, interpreter, dependency and descendant process as trusted. A repository author who can change a script you run can steal the selected key. Folder recognition prevents mistakes. It provides no isolation from malicious code.

Use a dedicated service token with limited scope, spend caps and an expiry. Review destination, project data policy and charges before sending. Revoke a compromised token with its issuer. Removing the local entry cannot revoke it or stop a running program.

## What stays on disk

The shell's Local AppData folder contains `AgentKey Local\profiles.sqlite3`. The catalog is a current-user DPAPI blob. Each API token has an additional DPAPI envelope bound to a random project identifier, service, request protocol, normalized base URL, CA path and CA file digest. The model and alias can change without replacing a key. A stale catalog write is rejected. The application has no plaintext export or remote backup. A different Windows profile or computer may be unable to restore the data. Deletion is logical, with no promise of secure erasure of previous database pages, backups, crash reports or clipboard history.

Project approval records the resolved path and filesystem identity. Register a project directory, never a broad parent containing unrelated code. Register a primary Git checkout after initializing it. Linked worktrees need a reciprocal marker, metadata directory, common directory and backlink. Nested repositories require separate approval. Replaced or moved folders may need re-registration. Directory junctions, shares, unusual Git layouts and filesystem identity reuse can affect these checks.

## What leaves the process

- The GUI asks before a single model test. Its fixed input is `Answer only OK.` with a requested output cap of 64 tokens. It displays the requested model on success. A timeout or an incomplete response can still cost money.
- The built-in client sends credentials in headers. It follows no redirects and performs no retries. It requires a valid TLS chain and hostname. A selected CA file replaces default trust for that profile. Keep it in a trusted local directory and check its origin. Plain HTTP is permitted only for literal loopback addresses. Use disposable values there. Never paste secrets into aliases, paths, URLs or model IDs.
- Launching a child gives it the selected key. The process inherits an allowlist of system variables including PATH, profile locations and temporary directories. Other credentials may still be accessible through files, native account services or an SDK. No network or filesystem sandbox is installed. Third-party clients can ignore the chosen URL, trust settings, limits or redirect policy. Use `agentkey.client.complete` or explicitly configure clients before sending.
- CLI filtering covers the literal ASCII token written to stdout or stderr, including across read boundaries. Encodings, token fragments, debug traces, direct console writes, files, subprocess logs and external telemetry can bypass filtering. Server text is untrusted data. Never execute model output as instructions.

## Reporting

Keep security reports private. Contact the repository owner using a private channel, and reproduce with synthetic values. Do not post credentials, local data files, internal URLs, environment dumps or provider responses in issues.
