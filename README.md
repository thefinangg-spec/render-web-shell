# Render Web Shell

A minimal browser-based Bash shell, packaged with Docker and deployable to Render.

## Security

- The terminal is protected with HTTP Basic Authentication (username: `shell`).
- Set a long, unique `SHELL_PASSWORD` in the Render service environment before using it.
- The shell runs as an unprivileged Linux user inside the container.
- This is an interactive shell with write access to its container. Do not expose it without a strong password.
- The free Render filesystem is ephemeral; files created in the container can disappear after restarts or redeploys.

## Deploy

This repository includes a Render Blueprint in `render.yaml`. Create the Blueprint from this repository, set the required `SHELL_PASSWORD` secret, and apply the plan.

The service listens on Render's `PORT` (defaulted to 10000).
