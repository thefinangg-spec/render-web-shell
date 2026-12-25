#!/usr/bin/env bash
set -Eeuo pipefail

: "${SHELL_PASSWORD:?Set SHELL_PASSWORD in Render environment variables}"
PORT="${PORT:-10000}"
PERSIST_HOME="/data/home/terminal"
WORKSPACE="/data/workspace"

if [[ "${SHELL_PASSWORD}" == *:* ]]; then
  echo "SHELL_PASSWORD must not contain a colon." >&2
  exit 1
fi

install -d -o terminal -g terminal "${PERSIST_HOME}" "${WORKSPACE}"

for file in .bashrc .profile; do
  if [[ ! -e "${PERSIST_HOME}/${file}" ]]; then
    cp "/etc/skel/${file}" "${PERSIST_HOME}/${file}"
    chown terminal:terminal "${PERSIST_HOME}/${file}"
  fi
done

exec runuser -u terminal -- env \
  HOME="${PERSIST_HOME}" USER=terminal LOGNAME=terminal \
  ttyd --writable --check-origin --interface 0.0.0.0 \
    --port "${PORT}" --credential "shell:${SHELL_PASSWORD}" \
    --cwd "${WORKSPACE}" bash -l
