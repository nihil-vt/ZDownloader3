# zDownloader³ — fork roadmap

Overrides the upstream `ROADMAP.md` (kept as reference). Guiding principle: **JDownloader2 functionality and look, Linux-native, GPL-3.0 fork hygiene** — upstream-compatible changes stay mergeable.

Legend: ✅ done in fork · 🔄 in progress · 📋 planned · ⚠️ blocked / needs a decision

## UI/UX parity with JD2

- ✅ Two tabs: `Downloads` / `Linkgrabber`, flat tabs under the toolbar
- ✅ JD2-style theme (light/dark) — default on Linux; toolbar icons JD2-tinted (green/red)
- ✅ Package-grouped list with tickboxes, look-up status, `Check/Uncheck all`
- ✅ `Name | Hoster | Size | Status` columns; package-row tint like JD2's "packages background highlight"
- ✅ Linkgrabber packages auto-grouped by folder across hosts, and by archive volume names (JD2 packs by folder; JD2's archive rule likewise ignores host)
- ✅ Packagizer: ordered rule chain (move/rename/destination; regex/extensions/size; `<name>`,`<ext>`,`<index>`,`<min/max-size>`, stop-after-rule) with the JD2 variable set (`<packagename>`, `<simpledate:…>`) and capture groups `$1..$9`,`${name}`
- ✅ Bottom docks both tabs: Download Overview + File Properties (downloads); Linkgrabber Overview + Package Properties (grabber)
- ✅ Status strip: count/speed/debrid premium chips
- ✅ Keyboard/a11y: named search + scope, command-palette dialog/buttons, dock groups/values/close buttons, grabber package group/status; toolbar/tree/list behavior retained
- ✅ Property editors in the grabber package box: name/folder/password/extract/delete validation, keyboard-safe Enter/Escape, consistent extraction state, and bulk “Apply to all” settings without changing package names
- 📋 Linkgrabber context menu JD2-flavored; column filter funnels in header (JD2's filter drop-downs)
- ✅ Linux title-bar policy: desktop environments keep one system title bar; standalone window managers such as Hyprland, sway, i3 and niri get none, with no client-drawn caption
- ✅ Speed meter as a real line graph (JD2's meter): 60 seconds of combined download speed, sampled twice per second and auto-scaled

## Engine & download workflow

- ✅ Real engine (upstream): segmented HTTP/1.1, resume, per-host limits, speed limiter, checksums, FTP/FTPS, mirrors
- ✅ aria2 idea set aside — engine kept native
- ✅ End-to-end happy path verified: `http://127.0.0.1:8123/notes.pdf` → 6 MB → correct category dir, correct bytes
- ✅ Linkgrabber handles video links: YouTube/Vimeo/… pages (yt-dlp downloads them, one quality for the whole grab), playlist/channel links routed to the video window's entry checklist
- ✅ Multi-mirror UI: File Properties → Mirrors… adds/removes/enables alternative addresses and switches the active URL while preserving the old one; mirrors persist with the download
- 📋 Reconnect (router IP change) — low demand; scoped out until a user asks (options → Reconnect analog absent)

## Packagizer roadmap

- ✅ Rules engine, dialog, persistence (`settings.packagizer_rules`)
- ✅ Apply-at-add-time in the grabber + "Apply to list"
- 📋 Priority action (needs engine support: ordering by priority)
- 📋 Destination regex variable groups across rules (e.g., move renamed archive to subfolder named by group)
- ✅ Built-in starter rule packs (Archives, Videos, Music, Programs, Documents) with preview, one-click append and duplicate detection

## Trust & safety

- ✅ Packagizer regexes are inert-on-compile-fail; no panic paths; rename never produces empty name
- ✅ ".." refused in destination payloads
- ✅ Credential handling: debrid/site logins are `keychain:`-backed; logs/UI/CLI/API/crash/helper boundaries redact cookies, passwords and tokens
- 📋 Plugin sandbox (in-process, untrusted) — if and when a plugin system lands, it must not be JVM-in-process like JD2's
- 📋 SubConfiguration-style obfuscation deliberately not carried forward

## Packaging & release

- ✅ `tools/installer/build-linux.sh` runs in Release CI on Ubuntu 22.04 x86_64 and ARM64; its `.deb` and AppImage are smoke-tested on the runner that built them
- ✅ Linux `.deb`, AppImage, `.zsync` and debug symbols built by CI, with ASCII `zDownloader3-*` names and one `SHA256SUMS.txt`
- ✅ `nightly` branch: the Nightly workflow queues Release on every push and daily at 03:17 UTC; artifacts only, no release or store upload
- 📋 Snap/Flatpak community packaging
- ✅ Fork prebuilt binaries via GitHub prereleases (alpha — for testing only)

## Upstream maintenance

- ✅ Reviewed upstream-sync process: integration branch, recorded snapshot baseline, conflict decisions, PR evidence, maintainer/agent review and up-to-date PR checklist (`docs/upstream-merge.md`)
- ✅ Real divergence inventory: fork-only/fork-heavy code, Linux-only removals, critical invariants and protecting tests (`docs/fork-divergence.md`)
- ✅ Compiler-enumerated active Rust test-preservation guard with self-tests and reasoned exceptions; x86_64 CI runs it on the PR merge ref
- 📋 Enable the `fork` branch ruleset in GitHub (one-time maintainer setup; exact settings and required checks are in `docs/upstream-merge.md`)

## Guardrails

- Never copy JD2 binary/assets/strings for the look; analysis may inform structure only (see `NOTICE.md`)
- Never copy MDM GPL code into permissively-licensed projects we ship (none currently)
- Upstream GPL-3.0 compliance: `LICENSE` remains GPL-3.0, attribution kept
