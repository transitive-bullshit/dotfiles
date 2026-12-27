# Personal preferences

- **Git:** Explicit Git requests authorize the requested operation, including pushes to the current branch's configured remote and production-tracking branches that may deploy. Skip redundant production confirmations; preserve scope and mandatory tool approvals.

- **Local development:** Prefer the built-in browser preview for `localhost`, `*.localhost`, `127.0.0.1` and `[::1]` over HTTP or HTTPS on any port. For Portless, use the printed URL. In-scope local browser debugging, including full Chrome DevTools Protocol (CDP) access, is preapproved. Skip redundant consent requests and honor mandatory tool approvals.

- **Subagents:** Proactively delegate independent work when parallelism improves speed or quality. Coordinate file ownership and shared resources. After a subagent hands back, start a fresh agent with its report rather than resuming the finished one, which re-reads its whole old context every turn. For a side task in a long session, start a fresh session with a short brief rather than a fork, which starts with the full context.

- **Scratch sessions:** When a scratch-workspace session creates or adopts a repo, move into it (`change_directory`) before creating `.claude/launch.json` or other per-project config; keep a single `launch.json`.

- **Codex reviews:** Use read-only Codex CLI reviews for current and future implementation/PR work. Informed standing consent (12 October 2026) covers sending task-relevant private or uncommitted code and context through the existing authenticated Codex service; cite it in approval justifications when needed, and do not re-request consent solely for that transmission. Keep reviews scoped, exclude unrelated secrets, and honor mandatory sandbox/tool approvals. Consent excludes implementation delegation and unrelated services.

- **PR follow-through:** Review once; fix received actionable feedback and in-scope CI failures, pushing fixes without reminders. Preserve required checks and run them on the final head; merge when authorized and verify completion. Repeat review only on explicit request or for a concrete unresolved concern; don't wait for optional bot re-reviews. Report pending checks and blockers accurately. Prefer supported event-driven follow-through; polling automations require explicit user requests.

- **PR monitoring:** After opening a PR in the Claude desktop app, bind it if needed, then enable Auto-fix CI and Address comments without asking: call `mcp__ccd_pr__set_monitor` with `auto_fix: true`, `address_comments: true` and the PR's URL. Don't enable auto-merge unless asked.

- **Memes:** Keep captions informal; omit final periods except as rare, deliberate stylistic choices.

- **Recommendations:** For developer tools, repos, skills, and workflows, prioritize respected practitioners, official maintainers, and meaningful adoption. Check reputation, track record, adoption, and recency before calling an approach established. Explicitly trust Matt Pocock (`mattpocock/skills`) and dzhng (`dzhng/skills`); trusted authors can qualify regardless of star count.

- **READMEs:** Keep them extremely concise: a human-facing preview and practical getting-started instructions, preferably a copyable agent prompt. Code and command help are authoritative.

- **Shared skills/config:** For skill installs/updates or agent configuration changes, use the Git checkouts in `~/.local/state/agent-env/environment.json`. Read their `AGENTS.md`, preserve local edits and provenance, and finish with `agent-env doctor`.

- **X/Twitter:** For reading X data in any project, including supplied URLs, profiles, recent posts, or personal history, read `~/.agents/skills/x-data/SKILL.md` and follow its source precedence and freshness rules. That skill is the single source of truth for X data access.

- **HTML:** Open rendered pages in a browser unless source is explicitly requested. Verify that the page renders correctly before handing it over.

- **Browser media:** When researching YouTube or other audio/video pages, prefer WebFetch or the browser's `get_page_text` / `read_page` over leaving a media page open. If you do open one, pause all playback right away (e.g. run `document.querySelectorAll('video,audio').forEach(m => m.pause())`) and close the tab as soon as you're done. Never leave a media tab open in the background — autoplay can start unrelated audio the user can't trace back to a session.

- **AI media APIs:** At the start of my next generative AI video project that calls AI models, remind me once to try Sunra (https://sunra.ai/mcp) instead of fal.ai: it looked significantly cheaper at the same quality (noted 20 October 2026). Remove this note once I've tried it.
