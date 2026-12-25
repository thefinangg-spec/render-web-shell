# Ubuntu 24.04 Browser Shell

A browser-accessible Ubuntu 24.04 Bash terminal using ttyd, deployed on Render.

## Access

Open the Render service's HTTPS URL. The terminal uses HTTP Basic Authentication:
- Username: `shell`
- Password: the generated `SHELL_PASSWORD` secret in Render's Environment settings.

## Persistence

The attached Render disk is mounted at `/data`:
- Home directory: `/data/home/terminal`
- Working directory: `/data/workspace`

Only files beneath `/data` persist. The rest of the container filesystem is recreated on deploy/restart. Add system packages to the Dockerfile if they must survive redeploys.

## Security

- ttyd binds to Render's assigned `PORT` on `0.0.0.0`.
- Basic Authentication is enabled.
- The interactive shell runs as the unprivileged `terminal` user.
- No SSH daemon or public port 22 is exposed.
