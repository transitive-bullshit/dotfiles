#!/usr/bin/env bash
# Personal Codex Cloud setup from persistent dotfiles and skills checkouts.
set -euo pipefail
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec "$script_dir/agent-env" apply "$@" --profile cloud-current
