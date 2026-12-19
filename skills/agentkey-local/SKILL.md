---
name: agentkey-local
description: Use AgentKey Local on Windows to check project approval, list aliases, or run a trusted program with one saved API credential when requested.
---

Run from the intended project in Windows PowerShell. Resolve `agentkey.exe` from the trusted installation or use its approved absolute path. Do not use a project-local executable merely because it has the right name.

1. Run `agentkey where`. Stop if the folder is unapproved, ambiguous or unexpected. The user can approve the primary checkout in `agentkey gui`.
2. Use `agentkey list gateway`, replacing `gateway` with the requested service (`openai`, `gemini`, `deepseek`, or `gateway`). A star marks the default. Do not substitute another project, service or alias on failure.
3. Confirm that the task authorizes the requested program, data transfer and possible charges. Inspect what the program will do with the selected key. In an approved project with a trusted absolute Python path in `$python` and a reviewed script in `$script`, use `agentkey run gateway --alias main -- $python -I $script`. Omit `--alias main` to select the default. Follow the program's actual interpreter and arguments.
4. Report success or a sanitized failure. Do not dump the environment, query the credential database, ask for key material, or place secrets in prompts, files, CLI arguments or logs. Stop on a timeout until usage has been checked.

Registration and credential edits belong in the desktop manager. A saved credential or skill invocation alone does not authorize an API request.
