# AgentKey Local

[简体中文](README.zh-CN.md) · [Security](SECURITY.md) · [Source and dependencies](PROVENANCE.md) · [MIT License](LICENSE)

Keep separate API credentials for each Windows project. Pick a saved alias in a desktop editor or launch a trusted program from an approved folder. The encrypted library lives in your Windows profile. No IDE, background service, browser extension or Python runtime dependency beyond the standard library is required.

**Security boundary.** The application helps prevent accidental credential mix-ups. It cannot protect a key from malicious code running as the same Windows user. Only run reviewed programs and scripts.

## Install

Use local Windows, Python 3.11+ with Tk and SQLite, and PowerShell. From a trusted checkout of this repository, create a dedicated environment. Choose an unused environment path and keep it outside projects. Building may fetch setuptools. The runtime needs no SDK.

~~~powershell
$source = (Get-Location).Path
$envDir = Join-Path $env:LOCALAPPDATA 'AgentKeyEnv'
python -I -m venv $envDir
$python = Join-Path $envDir 'Scripts\python.exe'
$ak = Join-Path $envDir 'Scripts\agentkey.exe'
& $python -I -m pip install --no-deps .
& $ak gui
~~~

For a window without a console, launch `agentkey-desktop.exe` from the same Scripts directory. The editor follows the Windows UI language for English and Chinese labels. Diagnostic messages are in English.

## Save a key

1. Choose **+ Folder**. Approve the intended project folder or primary Git checkout. Subdirectories and verified linked Git worktrees share the approval. Unregistered nested repositories, ambiguous matches and unrelated folders are rejected. Approving a project gives its reviewed programs access to a selected key when you run them.
2. Choose the service and protocol. Verify the base URL and an available model ID. The suggested models are editable. A gateway needs an explicit URL and model. For a private trust root, use **Browse** to select a trusted local public CA bundle in PEM format. Never select a private key.
3. Enter a short alias and paste the key into the masked field. **Save** stores it locally. The first alias is the default. **+ New alias** adds another. Select an alias to rename, replace, make default or delete it. Removing a default leaves no automatic fallback. Changing the service, URL, protocol or CA clears unsaved key input. A changed destination, protocol or CA requires re-entry.
4. Optional **Test request** asks for confirmation and can incur charges. The dialog shows the saved target, model and input. One short request runs in the background. Changing selection or closing the window cannot recall it. Check usage before retrying.

| CLI service | Base URL | Protocol and suffix | Selected child variables |
|---|---|---|---|
| `openai` | `https://api.openai.com/v1` | `responses` → `/responses` or `chat` → `/chat/completions` | `OPENAI_API_KEY`, `OPENAI_BASE_URL` |
| `gemini` | `https://generativelanguage.googleapis.com` | `generate` → `/v1beta/models/{model}:generateContent` | `GEMINI_API_KEY`, `GOOGLE_GEMINI_BASE_URL` |
| `deepseek` | `https://api.deepseek.com` | `chat` → `/chat/completions` | `DEEPSEEK_API_KEY`, `DEEPSEEK_BASE_URL` |
| `gateway` | Your OpenAI-compatible base, including any required version prefix | `responses` or `chat`, same suffixes as OpenAI | `GATEWAY_API_KEY`, `GATEWAY_BASE_URL` |

The built-in client uses Bearer authentication except for Gemini's `x-goog-api-key`. It accepts streamed Responses or completed Responses JSON, and uses non-streaming chat and Gemini requests. It checks TLS and hostnames, blocks redirects and never silently switches service. Only literal loopback IPs allow HTTP for testing.

## Run a program

Keep the PowerShell variables above, then change to the approved project directory. These examples assume a `gateway` alias named `main`. Substitute the service and alias you configured. Omit `--alias main` to use the default. The program must be a trusted local executable with a full path. Arguments after `--` are passed directly.

~~~powershell
& $ak where
& $ak list gateway
& $ak run gateway --alias main -- $python -I (Join-Path $source 'examples\selection.py')
~~~

The last command checks selection locally without printing the key or contacting a provider. To make **one potentially billable request** after checking its destination, model, budget and permissions, use the following separate command.

~~~powershell
& $ak run gateway --alias main -- $python -I (Join-Path $source 'examples\request.py') --send
~~~

Inside a program launched with `agentkey run`, call `from agentkey.client import complete` and `answer = complete(prompt, max_tokens=256)` with an authorized text prompt. The built-in client reads only the selected service. In addition to the table above, the program receives `AGENTKEY_SERVICE`, `AGENTKEY_PROTOCOL` and `AGENTKEY_MODEL`. A custom CA adds `AGENTKEY_CA_FILE` and `AGENTKEY_CA_SHA256`. Other clients must explicitly honor those settings, enforce TLS and disable redirects. The child and its descendants can access the selected key. See [security limits](SECURITY.md).

## Codex, Claude Code and Orca

The optional [portable skill](skills/agentkey-local/SKILL.md) contains instructions only. Install into the intended project from its root using either line below. The script refuses to overwrite an existing skill. Review the resulting project file before committing it.

~~~powershell
& (Join-Path $source 'tools\Install-Skill.ps1') -Client Codex -Project (Get-Location).Path
& (Join-Path $source 'tools\Install-Skill.ps1') -Client Claude -Project (Get-Location).Path
~~~

Restart the relevant session. In Codex use `$agentkey-local`, in Claude Code use `/agentkey-local`. Give the agent the trusted absolute launcher path, service and alias only. If the client has no project skill support, use the CLI instructions directly. In Orca, open a Windows terminal in the approved worktree, set `$ak` and `$python` to the trusted installation paths, check `& $ak where` and then run the same CLI commands. No extension or IDE authentication change is needed.

The automated tests cover local application behavior. Skill structure and file installation are separate from IDE discovery. Live agent sessions and authenticated provider calls are outside the offline test suite.

## Verify and remove

From the source checkout with the package installed, run the offline Windows tests. They create disposable libraries, synthetic values and loopback servers. Keep a desktop session available. Git is needed for the linked-worktree test.

~~~powershell
& $python -I -m unittest discover -s tests -v
~~~

To uninstall, close the editor and run `& $python -I -m pip uninstall agentkey-local`. Remove only the dedicated environment you created if no longer needed. Remove optional skill files under `.agents/skills/agentkey-local` or `.claude/skills/agentkey-local` if you installed them. Uninstalling leaves the encrypted library under `%LOCALAPPDATA%\AgentKey Local`. **Forget** removes a project and all its entries. To permanently discard the entire local library, remove that specific data directory after closing the application. Revoke tokens separately with the provider.
