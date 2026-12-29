# Development container: Claude Code (remote-control, supervised by
# scripts/rc-daemon.sh) plus uv, working on a bind-mounted checkout.
# The checkout and the host's plugins and skills are mounted at run time
# by docker-compose.yml; nothing is copied into the image, so it holds no
# token. The login lives in a volume, made by `claude auth login` inside.
FROM node:26.6.0

ENV DEBIAN_FRONTEND=noninteractive

# The account the container runs as. No defaults: set them in docker/.env
# to your `id -un`, `id -u` and `id -g` so files written into the mounted
# checkout belong to you. Avoid uid 1000, which the base image's `node`
# account already holds.
ARG CG_USER
ARG CG_UID
ARG CG_GID
RUN : "${CG_USER:?set CHITRAGUPTA_USER in docker/.env}" && \
    : "${CG_UID:?set CHITRAGUPTA_UID in docker/.env}" && \
    : "${CG_GID:?set CHITRAGUPTA_GID in docker/.env}"

RUN apt-get update && apt-get install -y --no-install-recommends \
        tmux git openssh-client sudo \
        python3-pip python3-venv python-is-python3 \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd -g "${CG_GID}" "${CG_USER}" && \
    useradd -u "${CG_UID}" -g "${CG_GID}" -m -s /bin/bash "${CG_USER}" && \
    echo "${CG_USER} ALL=(ALL) NOPASSWD:ALL" > "/etc/sudoers.d/${CG_USER}" && \
    chmod 0440 "/etc/sudoers.d/${CG_USER}" && \
    mkdir -p /workspace "/home/${CG_USER}/.claude" && \
    chown "${CG_USER}:${CG_GID}" /workspace "/home/${CG_USER}/.claude"

# Owned by the account so Claude Code can update itself in place.
ARG CLAUDE_CODE_VERSION=latest
RUN npm install -g "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" && \
    chown -R "${CG_USER}:${CG_GID}" /usr/local/lib/node_modules /usr/local/bin

# uv manages the project's own environment (`uv sync`); Debian's Python is
# externally managed (PEP 668), so uv itself lives in a private venv.
RUN python3 -m venv /opt/uv && /opt/uv/bin/pip install --no-cache-dir uv && \
    ln -s /opt/uv/bin/uv /usr/local/bin/uv

COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod 0755 /usr/local/bin/entrypoint.sh

ENV TMUX_SESSION=chitragupta-importer
USER ${CG_USER}
WORKDIR /workspace
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
