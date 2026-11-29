"""Self-tests for tools/dev/test_guard.py."""

import tempfile
import unittest
from pathlib import Path

import test_guard


class TestGuardTests(unittest.TestCase):
    def test_test_listing_is_parsed(self):
        output = "running 2 tests\nalpha::one: test\nbeta::two: test\n1 test, 0 benchmarks\n"
        self.assertEqual(test_guard.parse_test_listing(output), {"alpha::one", "beta::two"})

    def test_doctest_line_moves_keep_identity_and_duplicates_stay_distinct(self):
        names = {"src/lib.rs - same (line 10)", "src/lib.rs - same (line 20)", "other (line 5)"}
        active = test_guard.normalize_doctests(names, {"src/lib.rs - same (line 20)"})
        self.assertEqual(len(active), 2)
        moved = {name.replace("line 10", "line 110").replace("line 20", "line 120") for name in names}
        self.assertEqual(
            test_guard.normalize_doctests(moved, {"src/lib.rs - same (line 120)"}), active
        )

        singleton = test_guard.normalize_doctests({"src/lib.rs - same (line 10)"}, set())
        duplicated = test_guard.normalize_doctests(
            {"src/lib.rs - same (line 10)", "src/lib.rs - same (line 20)"}, set()
        )
        self.assertTrue(singleton <= duplicated)
        self.assertEqual(
            test_guard.normalize_doctests(
                {"src/lib.rs - same (line 5)", "src/lib.rs - same (line 10)"},
                {"src/lib.rs - same (line 5)"},
            ),
            singleton,
        )
        removed = test_guard.normalize_doctests({"src/lib.rs - same (line 20)"}, set())
        self.assertEqual(len(duplicated - removed), 1)

    def test_compiler_inventory_tracks_doctest_presence_not_line_numbers(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(root, "pub fn value() {}\n")
            source = root / "src/lib.rs"
            source.write_text(
                "//! ```\n//! assert_eq!(1, 1);\n//! ```\npub fn value() {}\n",
                encoding="utf-8",
            )
            before = test_guard.inventory(root)
            source.write_text(
                "//! ```ignore\n//! assert_eq!(9, 9);\n//! ```\n"
                "//! ```\n//! assert_eq!(1, 1);\n//! ```\npub fn value() {}\n",
                encoding="utf-8",
            )
            after = test_guard.inventory(root)
            problems, _ = test_guard.compare_inventories(before, after, {})
            self.assertEqual(problems, [])

    def test_artifact_identity_is_stable_across_worktrees(self):
        message = {
            "package_id": "path+file:///tmp/base#mdm-app@0.6.0-alpha.4",
            "target": {
                "name": "zdownloader3",
                "kind": ["bin"],
                "src_path": "/tmp/base/crates/app/src/main.rs",
            },
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            message["target"]["src_path"] = str(root / "crates/app/src/main.rs")
            self.assertEqual(
                test_guard.artifact_key(root, message),
                "mdm-app:bin:zdownloader3:crates/app/src/main.rs",
            )

    def test_removed_test_or_binary_fails_unless_approved(self):
        before = {"mdm-app:bin:app:src/main.rs": {"kept", "removed"}, "old-target": {"gone"}}
        after = {"mdm-app:bin:app:src/main.rs": {"kept", "added"}}
        problems, allowed = test_guard.compare_inventories(before, after, {})
        self.assertEqual(
            problems,
            [
                "mdm-app:bin:app:src/main.rs::removed: active test removed or disabled",
                "old-target::gone: active test removed or disabled",
            ],
        )
        self.assertEqual(allowed, [])

        allowlist = {
            "mdm-app:bin:app:src/main.rs::removed": "replaced by an integration test",
            "old-target::gone": "target retired",
        }
        problems, allowed = test_guard.compare_inventories(before, after, allowlist)
        self.assertEqual(problems, [])
        self.assertEqual(len(allowed), 2)

    def test_rust_input_change_detection(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            test_guard.run(root, ["git", "init", "-q"])
            test_guard.run(root, ["git", "config", "user.email", "guard@example.invalid"])
            test_guard.run(root, ["git", "config", "user.name", "Guard Test"])
            (root / "src").mkdir()
            (root / "src/lib.rs").write_text("pub fn value() {}\n", encoding="utf-8")
            (root / "Cargo.toml").write_text("[package]\nname = 'fixture'\n", encoding="utf-8")
            test_guard.run(root, ["git", "add", "."])
            test_guard.run(root, ["git", "commit", "-qm", "base"])
            self.assertFalse(test_guard.rust_inputs_changed(root, "HEAD"))
            (root / "src/lib.rs").write_text("pub fn changed() {}\n", encoding="utf-8")
            self.assertTrue(test_guard.rust_inputs_changed(root, "HEAD"))

    def fixture(self, root, source, autotests=True):
        (root / "src").mkdir(exist_ok=True)
        (root / "src/lib.rs").write_text(source, encoding="utf-8")
        (root / "Cargo.toml").write_text(
            "[package]\nname = 'guard-fixture'\nversion = '0.0.0'\nedition = '2021'\n"
            f"autotests = {str(autotests).lower()}\n[workspace]\n",
            encoding="utf-8",
        )

    def test_compiler_inventory_catches_ignore_and_cfg_disabling(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(root, "#[cfg(test)]\nmod tests {\n    #[test]\n    fn active() {}\n}\n")
            before = test_guard.inventory(root)
            (root / "src/lib.rs").write_text(
                "#[cfg(test)]\nmod tests {\n    #[test]\n    #[ignore]\n    fn active() {}\n}\n",
                encoding="utf-8",
            )
            ignored = test_guard.inventory(root)
            problems, _ = test_guard.compare_inventories(before, ignored, {})
            self.assertEqual(len(problems), 1)
            self.assertIn("::active: active test removed or disabled", problems[0])

            (root / "src/lib.rs").write_text(
                "#[cfg(any())]\nmod tests {\n    #[test]\n    fn active() {}\n}\n",
                encoding="utf-8",
            )
            disabled = test_guard.inventory(root)
            problems, _ = test_guard.compare_inventories(before, disabled, {})
            self.assertEqual(len(problems), 1)

    def test_compiler_inventory_catches_autotests_false(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(root, "pub fn value() {}\n")
            (root / "tests").mkdir()
            (root / "tests/flow.rs").write_text("#[test]\nfn flow() {}\n", encoding="utf-8")
            before = test_guard.inventory(root)
            self.fixture(root, "pub fn value() {}\n", autotests=False)
            after = test_guard.inventory(root)
            problems, _ = test_guard.compare_inventories(before, after, {})
            self.assertEqual(len(problems), 1)
            self.assertIn("::flow: active test removed or disabled", problems[0])

    def test_custom_harness_is_hashed_without_executing_it(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(root, "pub fn value() {}\n")
            with (root / "Cargo.toml").open("a", encoding="utf-8") as manifest:
                manifest.write("\n[[test]]\nname = 'custom'\nharness = false\n")
            (root / "tests").mkdir()
            custom = root / "tests/custom.rs"
            custom.write_text('fn main() { panic!("inventory must not execute this"); }\n', encoding="utf-8")
            before = test_guard.inventory(root)
            key = next(key for key in before if ":test:custom:" in key)
            self.assertTrue(next(iter(before[key])).startswith("source-sha256:"))
            custom.write_text('fn main() { println!("different check"); }\n', encoding="utf-8")
            after = test_guard.inventory(root)
            problems, _ = test_guard.compare_inventories(before, after, {})
            self.assertEqual(len(problems), 1)
            self.assertIn(f"{key}::source-sha256:", problems[0])

    def test_custom_harness_digest_covers_modules_and_includes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(root, "pub fn value() {}\n", autotests=False)
            with (root / "Cargo.toml").open("a", encoding="utf-8") as manifest:
                manifest.write("\n[[test]]\nname = 'custom'\nharness = false\n")
            (root / "tests").mkdir()
            (root / "tests/fixtures").mkdir()
            (root / "tests/helper.rs").write_text("mod nested;\n", encoding="utf-8")
            nested = root / "tests/nested.rs"
            nested.write_text("pub fn check() {}\n", encoding="utf-8")
            fixture = root / "tests/fixtures/reply.txt"
            fixture.write_text("expected\n", encoding="utf-8")
            custom = root / "tests/custom.rs"
            custom.write_text(
                '#[path = "helper.rs"]\nmod helper;\n'
                'fn main() { let _ = include_str!("fixtures/reply.txt"); }\n',
                encoding="utf-8",
            )
            before = test_guard.inventory(root)
            key = next(key for key in before if ":test:custom:" in key)
            nested.write_text("pub fn check() { println!(\"changed\"); }\n", encoding="utf-8")
            after = test_guard.inventory(root)
            problems, _ = test_guard.compare_inventories(before, after, {})
            self.assertEqual(len(problems), 1)
            self.assertIn(f"{key}::source-sha256:", problems[0])
            before = after
            fixture.write_text("different\n", encoding="utf-8")
            after = test_guard.inventory(root)
            problems, _ = test_guard.compare_inventories(before, after, {})
            self.assertEqual(len(problems), 1)

    def test_fixture_only_custom_harness_change_runs_the_guard(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(root, "pub fn value() {}\n", autotests=False)
            with (root / "Cargo.toml").open("a", encoding="utf-8") as manifest:
                manifest.write("\n[[test]]\nname = 'custom'\nharness = false\n")
            (root / "tests/fixtures").mkdir(parents=True)
            fixture = root / "tests/fixtures/reply.txt"
            fixture.write_text("expected\n", encoding="utf-8")
            (root / "tests/custom.rs").write_text(
                'fn main() { let _ = include_str!("fixtures/reply.txt"); }\n',
                encoding="utf-8",
            )
            test_guard.run(root, ["git", "init", "-q"])
            test_guard.run(root, ["git", "config", "user.email", "guard@example.invalid"])
            test_guard.run(root, ["git", "config", "user.name", "Guard Test"])
            test_guard.run(root, ["git", "add", "."])
            test_guard.run(root, ["git", "commit", "-qm", "base"])
            fixture.write_text("different\n", encoding="utf-8")
            self.assertFalse(test_guard.rust_inputs_changed(root, "HEAD"))
            problems, allowed, unchanged = test_guard.check(root, "HEAD")
            self.assertIsNone(unchanged)
            self.assertEqual(allowed, [])
            self.assertEqual(len(problems), 1)
            self.assertIn("::source-sha256:", problems[0])

    def test_markdown_only_doctest_removal_runs_the_guard(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(root, '#[doc = include_str!("../README.md")]\npub fn value() {}\n')
            readme = root / "README.md"
            readme.write_text("```\nassert_eq!(1, 1);\n```\n", encoding="utf-8")
            test_guard.run(root, ["git", "init", "-q"])
            test_guard.run(root, ["git", "config", "user.email", "guard@example.invalid"])
            test_guard.run(root, ["git", "config", "user.name", "Guard Test"])
            test_guard.run(root, ["git", "add", "."])
            test_guard.run(root, ["git", "commit", "-qm", "base"])
            readme.write_text("No doctest here.\n", encoding="utf-8")
            self.assertFalse(test_guard.rust_inputs_changed(root, "HEAD"))
            problems, allowed, unchanged = test_guard.check(root, "HEAD")
            self.assertIsNone(unchanged)
            self.assertEqual(allowed, [])
            self.assertEqual(len(problems), 1)
            self.assertTrue(any("doctest:guard-fixture::" in problem for problem in problems))

    def test_included_markdown_uses_rustdoc_active_and_ignored_sets(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(root, '#[doc = include_str!("../README.md")]\npub fn value() {}\n')
            readme = root / "README.md"
            readme.write_text(
                "```rust no_run\nassert_eq!(1, 1);\n```\n\n"
                "```rust, ignore\nassert_eq!(9, 9);\n```\n",
                encoding="utf-8",
            )
            test_guard.run(root, ["git", "init", "-q"])
            test_guard.run(root, ["git", "config", "user.email", "guard@example.invalid"])
            test_guard.run(root, ["git", "config", "user.name", "Guard Test"])
            test_guard.run(root, ["git", "add", "."])
            test_guard.run(root, ["git", "commit", "-qm", "base"])
            readme.write_text(
                "```rust no_run\nassert_eq!(1, 1);\n```\n\n"
                "```rust, ignore\nassert_eq!(8, 8);\n```\n",
                encoding="utf-8",
            )
            problems, _, _ = test_guard.check(root, "HEAD")
            self.assertEqual(problems, [])
            readme.write_text(
                "```rust, ignore\nassert_eq!(8, 8);\n```\n",
                encoding="utf-8",
            )
            problems, _, _ = test_guard.check(root, "HEAD")
            self.assertEqual(len(problems), 1)

    def test_mixed_file_include_does_not_hide_normal_doctest_removal(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(
                root,
                "/**\n * ```rust\n * assert_eq!(1, 1);\n * ```\n */\n"
                '#[doc = include_str!("../README.md")]\npub fn value() {}\n',
            )
            (root / "README.md").write_text("```\nassert_eq!(2, 2);\n```\n", encoding="utf-8")
            test_guard.run(root, ["git", "init", "-q"])
            test_guard.run(root, ["git", "config", "user.email", "guard@example.invalid"])
            test_guard.run(root, ["git", "config", "user.name", "Guard Test"])
            test_guard.run(root, ["git", "add", "."])
            test_guard.run(root, ["git", "commit", "-qm", "base"])
            (root / "src/lib.rs").write_text(
                "/** No fence here. */\n"
                '#[doc = include_str!("../README.md")]\npub fn value() {}\n',
                encoding="utf-8",
            )
            problems, _, _ = test_guard.check(root, "HEAD")
            self.assertEqual(len(problems), 1)

    def test_all_doctest_input_extensions_trigger_and_non_files_are_skipped(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            test_guard.run(root, ["git", "init", "-q"])
            for name in ("README.MD", "guide.markdown", "notes.txt", "README"):
                (root / name).write_text("text\n", encoding="utf-8")
            (root / "directory.md").mkdir()
            (root / "broken.md").symlink_to("missing.md")
            triggers = test_guard.doctest_input_paths(root, root / "target")
            for name in ("README.MD", "guide.markdown", "notes.txt", "README"):
                self.assertIn(Path(name), triggers)
            self.assertNotIn(Path("directory.md"), triggers)
            self.assertNotIn(Path("broken.md"), triggers)

    def test_non_markdown_doctest_removal_runs_the_guard(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(root, '#[doc = include_str!("../GUIDE.MD")]\npub fn value() {}\n')
            guide = root / "GUIDE.MD"
            guide.write_text("```\nassert_eq!(1, 1);\n```\n", encoding="utf-8")
            test_guard.run(root, ["git", "init", "-q"])
            test_guard.run(root, ["git", "config", "user.email", "guard@example.invalid"])
            test_guard.run(root, ["git", "config", "user.name", "Guard Test"])
            test_guard.run(root, ["git", "add", "."])
            test_guard.run(root, ["git", "commit", "-qm", "base"])
            guide.write_text("No doctest here.\n", encoding="utf-8")
            problems, _, unchanged = test_guard.check(root, "HEAD")
            self.assertIsNone(unchanged)
            self.assertEqual(len(problems), 1)

    def test_doc_include_spacing_comments_and_raw_string_still_trigger(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(
                root,
                '#[doc = include_str /* gap */ ! /* gap */ (r#"../README.md"#)]\n'
                "pub fn value() {}\n",
            )
            readme = root / "README.md"
            readme.write_text("```\nassert_eq!(1, 1);\n```\n", encoding="utf-8")
            test_guard.run(root, ["git", "init", "-q"])
            test_guard.run(root, ["git", "config", "user.email", "guard@example.invalid"])
            test_guard.run(root, ["git", "config", "user.name", "Guard Test"])
            test_guard.run(root, ["git", "add", "."])
            test_guard.run(root, ["git", "commit", "-qm", "base"])
            readme.write_text("No doctest here.\n", encoding="utf-8")
            self.assertFalse(test_guard.rust_inputs_changed(root, "HEAD"))
            problems, _, unchanged = test_guard.check(root, "HEAD")
            self.assertIsNone(unchanged)
            self.assertEqual(len(problems), 1)

    def test_untracked_doctest_input_change_runs_the_guard(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(root, '#[doc = include_str!("../GUIDE.txt")]\npub fn value() {}\n')
            guide = root / "GUIDE.txt"
            guide.write_text("```\nassert_eq!(1, 1);\n```\n", encoding="utf-8")
            test_guard.run(root, ["git", "init", "-q"])
            test_guard.run(root, ["git", "config", "user.email", "guard@example.invalid"])
            test_guard.run(root, ["git", "config", "user.name", "Guard Test"])
            test_guard.run(root, ["git", "add", "."])
            test_guard.run(root, ["git", "commit", "-qm", "base"])
            test_guard.run(root, ["git", "rm", "--cached", "GUIDE.txt"])
            guide.write_text("No doctest here.\n", encoding="utf-8")
            self.assertFalse(test_guard.rust_inputs_changed(root, "HEAD"))
            problems, _, unchanged = test_guard.check(root, "HEAD")
            self.assertIsNone(unchanged)
            self.assertEqual(len(problems), 1)

    def test_markdown_prose_edit_does_not_remove_a_doctest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(root, '#[doc = include_str!("../README.md")]\npub fn value() {}\n')
            readme = root / "README.md"
            readme.write_text("Intro.\n\n```\nassert_eq!(1, 1);\n```\n", encoding="utf-8")
            test_guard.run(root, ["git", "init", "-q"])
            test_guard.run(root, ["git", "config", "user.email", "guard@example.invalid"])
            test_guard.run(root, ["git", "config", "user.name", "Guard Test"])
            test_guard.run(root, ["git", "add", "."])
            test_guard.run(root, ["git", "commit", "-qm", "base"])
            readme.write_text("Changed prose.\n\n\n```\nassert_eq!(1, 1);\n```\n", encoding="utf-8")
            problems, allowed, unchanged = test_guard.check(root, "HEAD")
            self.assertIsNone(unchanged)
            self.assertEqual(problems, [])
            self.assertEqual(allowed, [])

    def test_literal_dependency_paths_do_not_treat_globs_as_patterns(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            literal = root / "reply[1].txt"
            other = root / "reply1.txt"
            literal.write_text("one\n", encoding="utf-8")
            other.write_text("other\n", encoding="utf-8")
            test_guard.run(root, ["git", "init", "-q"])
            test_guard.run(root, ["git", "config", "user.email", "guard@example.invalid"])
            test_guard.run(root, ["git", "config", "user.name", "Guard Test"])
            test_guard.run(root, ["git", "add", "."])
            test_guard.run(root, ["git", "commit", "-qm", "base"])
            dependencies = {Path("reply[1].txt")}
            other.write_text("changed\n", encoding="utf-8")
            self.assertFalse(test_guard.dependency_inputs_changed(root, "HEAD", dependencies))
            literal.write_text("changed\n", encoding="utf-8")
            self.assertTrue(test_guard.dependency_inputs_changed(root, "HEAD", dependencies))

    def test_symlink_dependencies_keep_lexical_and_target_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first, second, link = root / "first.txt", root / "second.txt", root / "current.txt"
            first.write_text("first\n", encoding="utf-8")
            second.write_text("second\n", encoding="utf-8")
            link.symlink_to("first.txt")
            self.assertEqual(
                test_guard.local_dependency_paths(root, Path("current.txt"), root / "target"),
                {Path("current.txt"), Path("first.txt")},
            )
            test_guard.run(root, ["git", "init", "-q"])
            test_guard.run(root, ["git", "config", "user.email", "guard@example.invalid"])
            test_guard.run(root, ["git", "config", "user.name", "Guard Test"])
            test_guard.run(root, ["git", "add", "."])
            test_guard.run(root, ["git", "commit", "-qm", "base"])
            link.unlink()
            link.symlink_to("second.txt")
            dependencies = test_guard.local_dependency_paths(
                root, Path("current.txt"), root / "target"
            )
            self.assertTrue(test_guard.dependency_inputs_changed(root, "HEAD", dependencies))

    def test_dep_info_handles_escaped_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "target"
            executable = target / "debug/deps/custom"
            executable.parent.mkdir(parents=True)
            executable.touch()
            source = root / "src/with space.rs"
            source.parent.mkdir()
            source.write_text("fn main() {}\n", encoding="utf-8")
            executable.with_suffix(".d").write_text(
                f"{executable}: src/with\\ space.rs\n", encoding="utf-8"
            )
            self.assertEqual(
                test_guard.dependency_files(root, executable, target), {Path("src/with space.rs")}
            )

    def test_dep_info_skips_env_headers_before_target_rule(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "target"
            executable = target / "debug/deps/custom"
            executable.parent.mkdir(parents=True)
            executable.touch()
            (root / "src").mkdir()
            (root / "src/lib.rs").write_text("fn main() {}\n", encoding="utf-8")
            executable.with_suffix(".d").write_text(
                "# env-dep:cargo:rustc-env=FOO=bar: baz\n"
                f"{executable}: src/lib.rs\n",
                encoding="utf-8",
            )
            self.assertEqual(
                test_guard.dependency_files(root, executable, target),
                {Path("src/lib.rs")},
            )

    def test_dep_info_target_path_may_contain_a_colon(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repo:name"
            target = root / "target"
            executable = target / "debug/deps/custom"
            executable.parent.mkdir(parents=True)
            executable.touch()
            (root / "src").mkdir()
            (root / "src/lib.rs").write_text("fn main() {}\n", encoding="utf-8")
            executable.with_suffix(".d").write_text(
                f"{executable}: src/lib.rs\n", encoding="utf-8"
            )
            self.assertEqual(
                test_guard.dependency_files(root, executable, target),
                {Path("src/lib.rs")},
            )

    def test_dep_info_uses_make_escaping_not_shell_quoting(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "target"
            executable = target / "debug/deps/custom"
            executable.parent.mkdir(parents=True)
            executable.touch()
            relative = Path('src/dollar$ cash# "quote" back\\slash space.rs')
            source = root / relative
            source.parent.mkdir()
            source.write_text("fn main() {}\n", encoding="utf-8")
            escaped = r'src/dollar$$\ cash\#\ "quote"\ back\\slash\ space.rs'
            executable.with_suffix(".d").write_text(
                f"{executable}: {escaped}\n", encoding="utf-8"
            )
            self.assertEqual(
                test_guard.make_dep_tokens(escaped), [relative.as_posix()]
            )
            self.assertEqual(
                test_guard.dependency_files(root, executable, target), {relative}
            )

    def test_library_custom_harness_is_detected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(root, "fn main() { panic!(\"inventory must not execute this\"); }\n")
            manifest = root / "Cargo.toml"
            manifest.write_text(
                "[package]\nname = 'guard-fixture'\nversion = '0.0.0'\nedition = '2021'\n"
                "[lib]\nharness = false\n[workspace]\n",
                encoding="utf-8",
            )
            self.assertIn(
                ("guard-fixture", "lib", "guard_fixture"),
                test_guard.custom_harness_targets(root),
            )
            found = test_guard.inventory(root)
            key = next(key for key in found if ":lib:guard_fixture:" in key)
            self.assertTrue(next(iter(found[key])).startswith("source-sha256:"))


if __name__ == "__main__":
    unittest.main()
