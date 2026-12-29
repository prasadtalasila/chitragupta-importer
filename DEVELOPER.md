# Developer guide

## Install and develop

The project is managed with [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run chitragupta-importer --version
```

Test, lint and build commands are in [PROJECT.md](PROJECT.md).

## Remote Control daemon

`scripts/rc-daemon.sh` keeps `claude remote-control` running in a detached
tmux session and restarts it when it exits (Claude Code gives up after
10 minutes of persistent errors).

```bash
# one-time: trust the workspace and accept the Remote Control consent
claude remote-control        # answer the prompts, then Ctrl-C

scripts/rc-daemon.sh start   # also: stop | restart | status | attach | log
```

Settings live in `scripts/rc-daemon.env.example`. To change them, copy it to
`scripts/rc-daemon.env` (gitignored) and edit the copy, or override one
setting per run: `RC_NAME=other scripts/rc-daemon.sh start`.
Needs `tmux`, `claude` and `python3` on `PATH`.

### Development container

`docker/` builds a container that runs the daemon above against a bind-mounted
checkout. The host's `~/.claude/plugins` and `~/.claude/skills` are mounted
read-only. The login is not shared: run `claude auth login` once inside the
container; it persists in a Docker volume. The image and repository hold no
token.

```bash
cd docker && cp .env.example .env   # set user, uid, gid; OpenAlex key if wanted
docker compose up -d --build
docker exec -it chitragupta-importer-claude tmux attach -t chitragupta-importer
```

The container runs `scripts/rc-daemon.sh` from the mounted checkout, so edits
to the script apply on `rc-daemon.sh restart`. A git worktree mounted as the
checkout lacks its main repository's `.git` directory inside the container.

For the `network` command, set `OPENALEX_API_KEY` in `docker/.env`; compose
passes it into the container. Run `docker compose up -d` after changing it,
which recreates the container and ends the sessions running in it.
