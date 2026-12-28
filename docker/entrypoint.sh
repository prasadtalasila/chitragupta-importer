#!/bin/bash
# Seed the one-time answers `claude remote-control` needs, start the
# rc-daemon from the mounted checkout, and keep the container alive.
set -euo pipefail

export RC_DIR="${RC_DIR:-/workspace}"

# The container keeps its own ~/.claude.json; login comes from the mounted
# ~/.claude/.credentials.json.
python3 - <<'PY'
import json, os
p = os.path.expanduser("~/.claude.json")
try:
    c = json.load(open(p))
except (OSError, ValueError):
    c = {}
c["hasCompletedOnboarding"] = True
c["remoteDialogSeen"] = True
c.setdefault("projects", {}).setdefault(os.environ["RC_DIR"], {})["hasTrustDialogAccepted"] = True
json.dump(c, open(p, "w"), indent=2)
PY

"${RC_DIR}/scripts/rc-daemon.sh" start || echo "entrypoint: rc-daemon not started; see the message above"
echo "entrypoint: attach with: docker exec -it $(hostname) tmux attach -t ${TMUX_SESSION}"

# tmux daemonises; without this PID 1 would exit and stop the container.
tail -f /dev/null
