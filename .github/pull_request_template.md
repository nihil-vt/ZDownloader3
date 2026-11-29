## Summary

<!-- What changes, and why? Link the upstream commits or fork issue when applicable. -->

## Change type

- [ ] Fork feature or fix
- [ ] Upstream sync
- [ ] Documentation/process only

## Upstream sync

<!-- Complete only for an upstream sync; otherwise write "not applicable". -->

- Target upstream commit:
- Previous integrated upstream baseline:
- Integration branch:
- Conflicts/renames/deletions and how each was resolved:
- Upstream behavior intentionally not adopted, with reason:
- Divergence inventory updated: yes / no / not applicable

## Verification

- [ ] `cargo fmt --all --check`
- [ ] `cargo clippy --workspace --all-targets -- -D warnings`
- [ ] `cargo test --workspace`
- [ ] `python3 tools/i18n/extract.py --check`
- [ ] `node tools/extension/test.mjs`
- [ ] No active Rust test was removed, renamed, moved or ignored without an approved guard exception
- [ ] Fork-only behavior and files were reviewed against `docs/fork-divergence.md`
- [ ] UI changes have light/dark screenshots, including a long language and RTL when relevant
- [ ] Download/resume smoke test passed for engine or transfer changes
- [ ] `ROADMAP.md`, `docs/priority-roadmap.md`, `docs/fork-roadmap.md` and `CHANGELOG.md` are current

## Review

<!-- A maintainer or review agent should summarize risks, conflict decisions and missing checks. -->
<!-- Maintainer review (or an attached agent review) and green required checks come before merging. -->
