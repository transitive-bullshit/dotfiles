# Codex Cloud

For a private environment with the MacBook’s `current` skill selection, add both repositories in environment setup. Paste this into the setup chat.

```text
Use transitive-bullshit/dotfiles and transitive-bullshit/skills in persistent
checkouts. Read both AGENTS.md files. Verify Git, Bash and Python 3.11+.
Check that skills HEAD matches dotfiles/agents/skills-revision and report
any mismatch before proceeding. Run these with the actual checkout paths.

dotfiles/scripts/cloud-bootstrap.sh --skills-repo /path/to/skills --dry-run
dotfiles/scripts/cloud-bootstrap.sh --skills-repo /path/to/skills
~/.local/bin/agent-env doctor

Verify ~/.codex/AGENTS.md and a relative resource under ~/.agents/skills.
Report both revisions, missing commands and any discovery limitations.
Keep credentials, archives and application state out of the snapshot.
```

The bootstrap installs the `cloud-current` profile. It links Codex instructions, skills and the CLI, preserving host settings. Only missing commands declared in skills.json produce skill-specific warnings. Provision those tools and authentication separately. For only core skills, use `scripts/cloud-setup.sh` instead.

Choose **Save for future chats** in setup. Start a fresh chat in the saved environment and check that Codex lists the skills, follows the instructions and can read a skill’s relative resources. Successful filesystem checks alone do not establish host discovery.

For updates, review both checkouts, rerun the bootstrap and republish. Existing tasks need their own install. [Cloud lifecycle](https://learn.chatgpt.com/docs/environments/cloud-environments#reuse-and-update-saved-state)
