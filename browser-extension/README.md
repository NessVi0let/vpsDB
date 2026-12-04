# vpsDB Browser Extension

Companion browser extension for **vpsDB (Vocal Percussion Showdown Database / ボ対データベース)**, forked from otoDB.

## Before Production Release

Production domain is currently set to the placeholder `https://vpsdb.example.com`.
When the production domain is decided, update these two files:

1. `public/manifest.json` — replace `https://vpsdb.example.com/*` in `content_scripts[].matches` and `host_permissions`.
2. `src/config.ts` — replace the default `VPSDB_ORIGIN` value (or pass `VITE_VPSDB_ORIGIN=https://your-domain` at build time).

> Note: If users are expected to install both the upstream otoDB extension and this vpsDB extension at the same time, review `public/rules.json`, `public/niconico.js`, and `public/youtube.js` to avoid duplicate embed patches.

## Build

Requires [Bun](https://bun.sh).

```bash
bun i
bun run build
```

Build output will be located in the `dist/` directory. The same build works in both Chrome and Firefox.

To rebuild on changes during development (load `dist/` as an unpacked/temporary extension):

```bash
bun run watch
```

To pack the build into a .zip archive for distribution:

```bash
bun run pack
```
