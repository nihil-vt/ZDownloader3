# Fork divergence inventory

This is the review map for changes from
[Mister Download Manager](https://github.com/anefzaoui/misterdownloadmanager) into zDownloader³.
It is intentionally grouped by behavior: the full tree diff is much larger because the fork also
changes identity, removes non-Linux release paths, rewrites documentation and translations, and
contains generated assets.

## Baselines

- Original upstream import: `1d151bede82a6c4d8ac182b279bee7d3855f9292` (2026-11-16).
- Snapshot fork root: `55938d23472048c703f8a7cef6c9d47cdefc58f5`.
- Last integrated upstream commit: `1d151bede82a6c4d8ac182b279bee7d3855f9292` (initial import).
- Machine-readable record: [`tools/dev/upstream_baseline.json`](../tools/dev/upstream_baseline.json).
- Upstream and fork have no shared Git ancestry. Compare trees directly; do not use a three-dot
  merge-base diff.

Regenerate the authoritative path list before every sync:

```sh
git fetch upstream main
git diff --name-status 1d151bede82a6c4d8ac182b279bee7d3855f9292 fork
git diff --stat 1d151bede82a6c4d8ac182b279bee7d3855f9292 fork
git diff --name-status <last-integrated-upstream> upstream/main
```

The first command is the complete fork divergence. The second summarizes it. The third is the new
upstream delta that must be reviewed and applied. The merge procedure is in
[`upstream-merge.md`](upstream-merge.md).

## Fork-only and fork-heavy code

| Area | Paths | What must survive an upstream sync |
| --- | --- | --- |
| Packagizer | `crates/app/src/packagizer.rs`, `grabber.rs`, `options.rs`, `settings.rs` | Ordered rules, starter packs, capture variables, preview and persistence |
| Download docks and speed graph | `crates/app/src/dock.rs`, `progress.rs`, `app.rs` | Overview/Properties panels, 60-second speed history and accessibility names |
| Multi-mirror management | `crates/app/src/model.rs`, `properties.rs`, `app.rs` | Persistent alternatives and active-address switching without claiming parallel downloads |
| Command palette and list behavior | `crates/app/src/palette.rs`, `list.rs`, `chrome.rs`, `app.rs` | Fuzzy command discovery, virtualized rows, column funnels and keyboard flow |
| Linux title-bar policy | `crates/app/src/main.rs`, `unix.rs` | One system bar on desktop environments; none on standalone window managers |
| Security boundaries | `crates/engine/src/redact.rs`, `secrets.rs`, `remote.rs`, `helpers.rs`, `app.rs`, `crash.rs` | Credential redaction at every output boundary |
| Grabber package editor | `crates/app/src/grabber.rs` | Validation, keyboard-safe commit/cancel and bulk settings |
| Theme and icon system | `theme.rs`, `themefile.rs`, `themeicons.rs`, `palette.rs`, `winui.rs` | JD2 look, theme tokens, glyph coverage and light/dark contrast |
| Linux process/platform behavior | `main.rs`, `unix.rs`, `tray.rs`, `update.rs`, `renderer.rs`, `win32.rs` | Wayland/X11 selection, tray lifecycle, Linux-only release policy |

`dock.rs` and `packagizer.rs` are fork-only. Other rows mix new and modified files; use the raw
diff rather than assuming a path is safe to replace.

## Assets and identity

Preserve unless the pull request explicitly changes product identity:

- `crates/app/assets/themes/jdownloader.toml` and `crates/app/assets/themes/jdownloader/`;
- `crates/app/assets/fonts/JetBrainsMono-*.ttf` and its OFL notice;
- `art/zDownloader³.png`;
- `NOTICE.md`, `ATTRIBUTION.md`, `LICENSE`, `README.md`, `PRODUCT.md`, `DESIGN.md`;
- `APP_ID`, application title, desktop entry and Linux package names.

Upstream browser logos remain third-party assets with their own sources and notices. JD2 artwork,
icons, sounds and strings are never imported.

## Linux-only packaging and automation

The fork intentionally removes or replaces upstream website publishing, Windows/macOS installers
and non-Linux release jobs. Review upstream changes in these paths instead of restoring them
automatically:

- `.github/workflows/release.yml` and `.github/workflows/nightly.yml`;
- `tools/installer/build-linux.sh`, `tools/installer/smoke.py`;
- Linux package names, ASCII artifact names and unsigned alpha/prerelease labels;
- `Dockerfile`, `docker/`, `.dockerignore` and CLI/server behavior.

## Critical invariants and their tests

| Invariant | Protecting tests/checks |
| --- | --- |
| Mirror URLs persist and switching preserves the old address | `properties::tests::mirrors_*` |
| Packagizer rules stay ordered, inert on bad regex and persistent | `packagizer::tests::*`, `grabber::tests::*` |
| Reviewed translations are never silently replaced | `tools/i18n/reviewed_guard.py` |
| Active Rust tests cannot be deleted or disabled silently | `tools/dev/test_guard.py` |
| Large lists materialize only visible/accessibility rows | `list::tests::a_large_list_builds_only_visible_rows` |
| Palette and dock controls expose accessible names | `command_palette_exposes_named_buttons`, `dock_exposes_panels_values_and_named_close_buttons` |
| URL credentials and tokens are redacted | `secret_boundaries_keep_their_redaction`, `api_list_redacts_addresses_and_errors` |
| Desktop environments and standalone window managers get different decorations | `unix::tests::window_managers_read_gnomes_settings` |
| Every user-visible string is extracted | CI's English-catalog check |

## Review rule

An upstream change may replace a fork implementation only when the pull request explains why,
updates this inventory, and keeps equivalent protection in tests. A clean `git apply` or green
compile is not sufficient evidence that fork behavior survived.
