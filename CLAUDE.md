# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Overview

Archive of the 旭丘高校軽音楽部67期 mobile site, saved from a mobile space service (mbsp.jp) that closed in 2020. An Astro site in `src/pages/` provides the new top-level pages; the original pages are static HTML under `public/archived/html/`. Deployed to GitHub Pages at https://hkoketsu.github.io/asahikeion67/ by `.github/workflows/deploy.yml` on every push to `main`.

## Archived pages

- **Encoding**: all archived HTML is UTF-8. GitHub Pages sends `charset=utf-8` in the HTTP header, which overrides `<meta charset>`, so a Shift_JIS page renders garbled. Never add Shift_JIS files.
- **Links must include the base path**: the site is served under `/asahikeion67/`, so a root-absolute link like `/archived/...` 404s. Internal links in archived pages are absolute `/asahikeion67/...` URLs; in Astro pages use `getAssetPath()` from `src/utils/paths.js` or `import.meta.env.BASE_URL`.
- **File names**: the original site was one flat directory of PHP pages; each `page.php?a=b` was saved as `page.php-a=b.html` and sorted into `bbs/`, `diary/`, `profile/`, `real/`, `misc/`. Many pages exist twice (an older copy in `bbs/` and the canonical one in its section); link to the section copy.
- `scripts/restore_archive.py` re-encodes pages and rewrites links to the files' real locations. It is idempotent; rerun it after adding archived files.
- Pages that were never saved (comment/edit forms, later pages of long threads) fall through to `src/pages/404.astro`.
