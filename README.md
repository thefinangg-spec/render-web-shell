# Aura Audio — Glass Edition

A browser-based local music player hosted on Render.

## Features
- Add multiple local audio files and play them from the library sidebar.
- Album artwork, track title and artist metadata.
- Play/pause, previous/next, shuffle and repeat.
- Seek and volume controls.
- Collapsible library sidebar.
- Manual album-cover selection.

## Deployment
The app is served by Flask and Gunicorn on Render's free web-service plan. No paid disk or payment information is configured.

## Browser behavior
Audio files and selected cover images are processed locally in your browser. This hosted site does not upload music to the server. The library and manually selected covers are session-only and reset when the page is closed. Embedded artwork metadata is read using jsmediatags from a CDN, so automatic metadata reading requires internet access.
