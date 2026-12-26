# AURA Audio

AURA is a browser-based music player backed by a shared DBByte object-storage library.

## Features
- Responsive desktop and mobile music player.
- Shared uploaded audio catalog with editable title/artist metadata and upload progress.
- 18 MiB per-file maximum, supported audio extension allowlist, server-side signature checks and SHA-256 duplicate detection.
- Browser-local playlists and favorites. No account or authentication is required for playlists; they remain on the current browser and do not sync across devices.
- Dark, light and system appearance modes, accent presets and album-art ambient color tinting when cover art is available.
- Existing web terminal remains at `/tty`.

## Deployment and storage
Configure DBByte credentials and `FLASK_SECRET_KEY` as private Render environment variables. Never commit secrets.
Required DBByte variables: `DBBYTE_ACCESS_KEY_ID`, `DBBYTE_SECRET_ACCESS_KEY`, `DBBYTE_BUCKET`, `DBBYTE_CDN_TOKEN`; optional `DBBYTE_ENDPOINT`, `DBBYTE_REGION`.

## Upload security
Allowed extensions: MP3, FLAC, M4A, AAC, OGG, WAV, OPUS and WMA. The server verifies basic file signatures and uses server-generated object keys. Client-provided MIME types are not trusted. Audio uploads are shared with all visitors; playlists and favorites are local to the browser.
