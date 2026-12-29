# Machine setup

Clone this repo and [skills](https://github.com/transitive-bullshit/skills) beside each other. Requires Git and Python 3.11+; install Python with Homebrew if missing. Use `--skills-repo` when the checkouts are elsewhere.

`agents/skills-revision` records the skills commit tested by CI. For a reproducible baseline, check out that revision; for everyday editing, use your normal skills branch and the compatible installer. When publishing coordinated changes, push that skills commit before dotfiles.

Install GitHub CLI (`brew install gh`) before linking the dotfiles. On each new machine, run `gh auth login --hostname github.com --git-protocol https --web` once and verify with `gh auth status`. Skip the login if the correct account is already active.

The linked `.gitconfig` routes GitHub and Gist SSH remotes and shortcuts through HTTPS. Git uses the active `gh` account, so agents with access to that login can push without a 1Password SSH prompt. Credentials stay on each machine.

1. Inspect existing checkouts and installed configuration. Preserve local work on every machine; compare it before adopting the Git versions.
2. Restore Vim's pinned submodules with `git submodule update --init --recursive`. Review `./bootstrap.sh --dry-run`, then run it to link shell/editor files. For conflicts, `--adopt` makes a private backup; it never deletes the original. Open a new shell afterward.
3. Use `./brew.sh` and `./npm.sh` only when those machine-wide package changes are wanted. `npm.sh` requires `NVM_DIR`. Birdclaw and xurl are optional Homebrew flags; archive data, authentication, and jobs are provisioned separately.
4. Run `scripts/agent-env apply --profile mac --dry-run`, then apply. For the existing full MacBook selection, use `--profile current --adopt`. `--adopt` archives conflicting files and the old skills.sh lock. Finish with `scripts/agent-env doctor`.

`agents/profiles.json` selects the agent clients, required commands, and a named skill profile. To add optional groups, define a skill profile extending `mac` plus the desired groups in the skills repo, then reference it here. `agents/integrations.json` lists capabilities requiring separate authentication or runtime provisioning. Install desired marketplace plugins through their hosts; their caches are not portable config.

The installer links `agent-env` into `~/.local/bin`; the shell setup adds that directory to PATH.

The `mac` and `current` profiles enable full CDP in Codex Browser Use. They add HTTP and HTTPS grants for `localhost`, `*.localhost` (including Portless), `127.0.0.1` and `[::1]` on any port to `~/.codex/browser/config.toml`. This covers every service on those hosts. Browser Use handles port globs in saved grants. The main Codex policy file rejects them.

Existing grants and denials stay local and denials still take precedence. `agent-env doctor` checks the CDP switch and the local entries. If you disabled CDP or removed a managed grant, review `agent-env apply --adopt --dry-run` before restoring it with `--adopt`. Cloud profiles skip browser settings and `export-config` never exports site permissions.

The Mac profiles also link the `reverse-engineer-anything` skill for Codex and Claude. Provision REA's optional MCP server and native engines separately on each machine.

Optional, for messages between Codex threads and Claude Code sessions on one Mac: `codex mcp add claude -- "$(command -v python3)" "$PWD/scripts/codex-claude" mcp`, copy `agents/codex/hooks.json` to `~/.codex/` (merge it if you have one; it assumes Homebrew Python and this checkout in `~/dev/modules`), restart Codex and trust the hooks. Without them, a message waits until the running turn ends. See `scripts/codex-claude` for its commands.

## Everyday use

Edit linked skills/instructions or `agents/preferences.json`, then commit and push normally. On another machine, run `scripts/agent-env pull`; it preflights both repos, fast-forwards clean branches, updates initialized submodules to their pins, applies the installed profile, and checks it. Agent-only setups do not initialize Vim submodules. Dirty/diverged checkouts require normal Git resolution first. It never commits, stashes, resets, or pushes.

`scripts/agent-env status` shows branches, uncommitted files, and changes waiting for `apply`. Like `git status`, it changes nothing, does not fetch, and exits 0 even when changes are pending; use `doctor` for a failing check.

Changes made through an app's settings UI can be reviewed with `scripts/agent-env export-config` and captured with `--write`. Only allowlisted portable fields are exported. `apply` preserves unrelated config and refuses to silently overwrite app-setting changes since its last receipt.

Portable values live in `agents/preferences.json`; `ALLOWED` in `scripts/agent_env.py` defines which fields may be captured and managed:

- Codex: `personality`, `tui.animations`, `tui.show_tooltips`, `tui.status_line`, `tui.status_line_use_colors`.
- Claude: `theme`, `tui`, `switchModelsOnFlag`, `crossSessionInbound`.

The full live files, `~/.codex/config.toml` and `~/.claude/settings.json`, stay local. Default models for Codex and Claude, and Codex `model_reasoning_effort` and `service_tier`, change often and are intentionally excluded from export, apply, and doctor. The cloud profile does not apply desktop preferences.

Installations are recorded under `~/.local/state/agent-env`. To undo an apply, use `scripts/agent-env restore --backup <id>`; later changes block restoration. Use `--target-home <temporary-directory> --skip-tools` for isolated file-layout checks.

Shell installation uses only `dotfiles.json`; new repository files do not become home-directory links automatically. `macos.sh` remains an optional, separately reviewed machine-wide customization.
