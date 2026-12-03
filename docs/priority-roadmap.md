# Priority roadmap — ranked execution order

Companion to `docs/fork-roadmap.md` (status/parity) and `docs/gap-plan.md` (JD2 gaps).
Legend: `P0` = ship/verify first, `P1` = core JD2 parity, `P2` = onboarding/ship friction,
`P3` = polish/parity, `P4` = quality/health, `P5` = bigger bets gated on decisions.

## P0 — Now (stability + daily UX)

### P0.1 Wayland Super-latch verify+harden — ✅ done
- Scope: real Hyprland/Wayland test `Super+1..9` after window move/focus/search; audit `request_focus`/`memory_mut().request_focus`/search-field focus paths.
- Files: `crates/app/src/app.rs`, `crates/app/src/chrome.rs`.
- Done: no stuck Super after workspace switch; no focus-steal regressions; keyboard nav still works.
- Risk: Wayland IME/focus edge cases; needs interactive verify.

### P0.2 Command palette coverage + shortcuts/frecency — ✅ done
- Scope: every toolbar/menu/context action discoverable by name; shortcut hint in row; recent/frecency ranking; stable group→command nav; clean empty/no-result states.
- Files: `crates/app/src/app.rs` (palette build/match/fire).
- Done: `theme/sort/queue/extract/...` all findable; Enter fires; hints shown; repeat commands bubble up.

### P0.3 Column filter funnels (JD2 header) — ✅ done (verified existing)
- Scope: per-column filter dropdown/funnel in list and grabber headers (text/status/host/size/category); clear-all; filter indicator.
- Files: `crates/app/src/list.rs`, grabber/list header code, filter state/model.
- Done: filter by column, combine filters, clear fast; no perf hit on large lists.

## P1 — Core JD2 parity

### P1.1 Grabber context menu JD2-flavored — ✅ done
- Scope: right-click package/link: start/force-start, priority (later hook), remove, open folder, copy URL/name, properties, check/uncheck.
- Files: `crates/app/src/grabber.rs`, shared context menu helpers.
- Done: key JD2 grabber actions one click from context menu.

### P1.2 Credential leak audit — ✅ done
- Scope: audit logs/errors/UI/debug/remote for cookies/passwords/tokens; redact at boundary; add tests/grep guard.
- Files: `crates/app/src/*`, `crates/engine/src/*`, `crates/torrents/*`, remote/api.
- Done: secrets never in logs/UI; redaction tests pass.

### P1.3 Large-list perf pass — ✅ done
- Scope: profile first; virtualize where needed; cut per-frame allocs in list/palette/dock; package collapse cheap.
- Files: `list.rs`, `app.rs`, `grabber.rs`, `dock.rs`.
- Done: smooth scroll/filter on large lists; no obvious frame spikes.

## P2 — Onboarding + ship friction

### P2.1 Starter Packagizer rule packs — ✅ done
- Scope: built-in templates (Archives/Videos/Music/Programs/Documents), preview, one-click add, non-destructive merge.
- Files: `crates/app/src/packagizer.rs`, settings/template data.
- Done: new user gets useful rules in <1 min.

### P2.2 CI release artifacts (.deb/AppImage/nightlies) — ✅ done
- Scope: GitHub Actions builds Linux x86_64/arm64 `.deb`, AppImage, `.zsync` and symbols with checksums/smoke tests; Nightly queues that pipeline on the `nightly` branch.
- Files: `.github/workflows/release.yml`, `.github/workflows/nightly.yml`, `ci.yml`, `tools/installer/build-linux.sh`.
- Done: tagged releases auto-publish; nightly pushes and the daily schedule produce Actions artifacts only (no release/store upload).

### P2.3 Grabber property editor polish — ✅ done
- Scope: finish validation, keyboard flow, bulk edit, name/folder/password/extract/delete consistency.
- Files: `crates/app/src/grabber.rs`, property dock/editor.
- Done: no rough edges; bulk edit safe.

## P3 — Polish/parity

### P3.1 Speed meter line graph — ✅ done
- Files: `crates/app/src/dock.rs`, status strip/metrics source.
- Done: real-time line graph, readable in light/dark.

### P3.2 Keyboard/a11y pass — ✅ done
- Scope: tab order, focus rings, screen reader labels/names/roles after toolbar/palette/dock changes.
- Files: `chrome.rs`, `app.rs`, `winui.rs`, list/grabber widgets.
- Done: full keyboard flow; no unlabeled controls.

### P3.3 Multi-mirror UI — ✅ done
- Scope: persist alternative URLs on each download; Properties mirror editor adds/removes/enables them and switches the active URL while preserving the old one.
- Files: `model.rs`, `properties.rs`, `app.rs`.
- Done: user sees/controls mirrors; the engine keeps using the selected `Item::url` (no parallel mirror load-balancing).

### P3.4 JD2-style caption/title bar — ✅ done
- Scope: Linux desktop environments keep exactly one system title bar; standalone window managers such as Hyprland, sway, i3 and niri get none. No client-drawn Linux caption.
- Files: `unix.rs`, `main.rs`.
- Done: the desktop environment is detected once at window creation; window management stays with the desktop environment or compositor.

## P4 — Quality/health

### P4.1 Upstream merge cadence/process — 🔄 in progress
- Scope: reviewed PR-only upstream syncs; real divergence inventory; compiler-enumerated test-preservation on GitHub PR merge refs.
- Files: `docs/upstream-merge.md`, `docs/fork-divergence.md`, `CONTRIBUTING.md`, `.github/`, `tools/dev/`.
- Done: repeatable checklist, CODEOWNERS/PR template, baseline record and active-Rust-test guard are in-tree.
- Remaining: maintainer enables the documented `fork` branch ruleset in GitHub; workflows cannot enable branch protection.

### P4.2 Error surfaces (retry/actionable reasons) — ✅ done
- Scope: failed lookup/download/extract: clear reason + actions (retry/open/copy/log).
- Files: `crates/app/src/errors.rs`, `crates/app/src/app.rs`, `crates/app/src/progress.rs`, `crates/app/src/grabber.rs`, `crates/app/src/extractq.rs`, `crates/app/src/dialogs.rs`, `crates/app/src/model.rs`.
- Done: classifier maps engine failures to actions; download list/progress show Copy error/Open log/Open address; grabber failed links show Open in browser/Copy error/Open log; extract failures show dialog with Copy error/Open log/Extract again.

### P4.3 Import/export robustness — ✅ done
- Scope: MDM state + grabber packages export/import; versioned format; conflict handling.
- Files: `crates/app/src/transfer.rs`, `crates/app/src/grabber.rs`, `crates/app/src/app.rs`.
- Done: versioned `zdownloader3-export` v1 bundles for state and grabber packages; bad input/version/kind rejected; state import merges with URL dedupe and queue-name dedupe; grabber import merges by URL.

## P5 — Bigger bets (gated)

### P5.1 Packagizer priority action
- Dep: engine queue ordering/priority support.
- Files: `packagizer.rs`, engine scheduler/queue.
- Done: rule sets priority; reflected in start order.

### P5.2 Host/plugin decision + in-tree host modules
- Dep: product decision. Default path: in-tree modules, no JVM, no insecure in-process plugins.
- Files: `crates/engine/src/sites/*`, decision doc.
- Done: decision written; top requested hosts shipped as modules.

### P5.3 Premium hoster accounts
- Dep: host decision/targets.
- Done: 2-3 hosts, debrid-shaped account+traffic flow.

### P5.4 Captcha chain
- Dep: host/plugin demand. Manual-solve dialog first.
- Done: only when real captcha-host demand exists.

## Rule

Ship/verify P0 before P1. Gate P5 on explicit decisions.
