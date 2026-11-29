"""Fail when a change removes or disables an existing Rust test.

    python3 tools/dev/test_guard.py --base origin/fork

The guard asks Cargo and rustc which test binaries and test names exist in the base revision and in
the working tree, then compares the active sets. This catches deleted or renamed tests, new
`#[ignore]` attributes, removed `mod tests;` declarations, `autotests = false`, removed workspace
members, cfg changes and moves between modules. Custom `harness = false` targets are not executed
by the inventory; the SHA-256 of their local source closure (root, modules and include fixtures) is
tracked instead. Doctests are protected by rustdoc name/count; cargo test executes their content.
A removed test or changed custom source needs its compiler-enumerated `binary::test_name` key in
tools/dev/test_guard_allowlist.json with a reason. New tests are unrestricted. CI runs this for
pull requests.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ALLOWLIST = ROOT / "tools/dev/test_guard_allowlist.json"
TEST_LINE = re.compile(r"^(.+): test$")
DOCTEST_LINE = re.compile(r"^(.*) \(line (\d+)\)$")
RUST_INPUTS = (
    ":(glob)**/*.rs",
    ":(glob)**/Cargo.toml",
    "Cargo.lock",
    "rust-toolchain",
    "rust-toolchain.toml",
    ":(glob).cargo/config*",
)


def run(root, args, env=None):
    result = subprocess.run(
        [str(arg) for arg in args],
        cwd=root,
        env=env,
        text=True,
        capture_output=True,
    )
    if result.returncode:
        detail = (result.stderr or result.stdout).strip().splitlines()
        tail = "\n".join(detail[-20:])
        raise RuntimeError(f"command failed ({result.returncode}): {' '.join(map(str, args))}\n{tail}")
    return result.stdout


def parse_test_listing(output):
    return {match.group(1) for line in output.splitlines() if (match := TEST_LINE.match(line))}


def normalize_doctests(names, ignored):
    """Line-independent active counts per rustdoc name; CI executes the doctest content."""
    # shortcut: this protects presence, not assertion text. cargo test runs the content and review
    # catches a test gutted without changing its name or count.
    groups = {}
    for name in names:
        base = DOCTEST_LINE.match(name).group(1)
        total, skipped = groups.get(base, (0, 0))
        groups[base] = (total + 1, skipped)
    for name in ignored:
        if name in names:
            base = DOCTEST_LINE.match(name).group(1)
            total, skipped = groups[base]
            groups[base] = (total, skipped + 1)
    return frozenset(
        f"{base}#{index}"
        for base, (total, skipped) in groups.items()
        for index in range(1, total - skipped + 1)
    )


def package_name(package_id):
    return package_id.rsplit("#", 1)[-1].rsplit("@", 1)[0]


def artifact_key(root, message):
    target = message["target"]
    source = Path(target["src_path"])
    if not source.is_absolute():
        source = root / source
    try:
        source = source.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        source = source.name
    kinds = ",".join(target["kind"])
    return f"{package_name(message['package_id'])}:{kinds}:{target['name']}:{source}"


def cargo_env(root):
    env = os.environ.copy()
    configured = Path(env.get("CARGO_TARGET_DIR", "target"))
    env["CARGO_TARGET_DIR"] = str(
        configured if configured.is_absolute() else root / configured
    )
    return env


def workspace_metadata(root):
    return json.loads(run(root, ["cargo", "metadata", "--no-deps", "--format-version", "1"]))


def custom_harness_targets(root, metadata=None):
    """(package, target kind, target name) entries declared with harness = false."""
    metadata = workspace_metadata(root) if metadata is None else metadata
    found = set()
    for package in metadata["packages"]:
        manifest = tomllib.loads(Path(package["manifest_path"]).read_text(encoding="utf-8"))
        for section, kind in (
            ("test", "test"),
            ("bin", "bin"),
            ("example", "example"),
            ("bench", "bench"),
        ):
            for target in manifest.get(section, []):
                if target.get("harness") is False:
                    found.add((package["name"], kind, target["name"]))
        library = manifest.get("lib")
        if isinstance(library, dict) and library.get("harness") is False:
            name = library.get("name", package["name"].replace("-", "_"))
            found.add((package["name"], "lib", name))
    return found


def local_dependency_paths(root, path, target_dir):
    """Lexical and resolved local paths, so glob names and symlink retargets stay visible."""
    root, target_dir = Path(os.path.abspath(root)), Path(os.path.abspath(target_dir))
    absolute = Path(os.path.abspath(path if path.is_absolute() else root / path))
    if absolute.is_relative_to(target_dir):
        return set()
    try:
        lexical = absolute.relative_to(root)
    except ValueError:
        return set()
    if not absolute.is_file():
        raise RuntimeError(f"custom harness dependency disappeared: {absolute}")
    found = {lexical}
    resolved = absolute.resolve()
    if resolved.is_file() and not resolved.is_relative_to(target_dir):
        try:
            found.add(resolved.relative_to(root))
        except ValueError:
            pass
    return found


def make_dep_tokens(text):
    """Split a Make dep-info prerequisite list; quotes are literal, not shell quoting."""
    tokens, current, index = [], [], 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text):
            current.append(text[index + 1])
            index += 2
            continue
        if char == "$" and index + 1 < len(text) and text[index + 1] == "$":
            current.append("$")
            index += 2
            continue
        if char.isspace():
            if current:
                tokens.append("".join(current))
                current = []
        else:
            current.append(char)
        index += 1
    if current:
        tokens.append("".join(current))
    return tokens


def dependency_files(root, executable, target_dir):
    """Local source files from rustc's dep-info for one test executable."""
    dep_info = executable.with_suffix(".d")
    if not dep_info.is_file():
        raise RuntimeError(f"missing rustc dependency file: {dep_info}")
    logical = dep_info.read_text(encoding="utf-8").replace("\\\n", " ")
    dependencies = next(
        (
            make_dep_tokens(line.split(": ", 1)[1])
            for line in logical.splitlines()
            if line and not line.startswith("#") and ": " in line
        ),
        [],
    )
    found = set()
    for dependency in dependencies:
        found |= local_dependency_paths(root, Path(dependency), target_dir)
    if not found:
        raise RuntimeError(f"no local source dependencies for custom harness: {executable}")
    return found


def path_digest(root, relative):
    data = (root / relative).read_bytes()
    return hashlib.sha256(
        relative.as_posix().encode("utf-8")
        + b"\0"
        + len(data).to_bytes(8, "big")
        + data
    ).hexdigest()


def source_digest(root, executable, target_dir):
    digest = hashlib.sha256()
    for relative in sorted(dependency_files(root, executable, target_dir)):
        digest.update(path_digest(root, relative).encode("ascii"))
    return digest.hexdigest()


def doctest_input_paths(root, target_dir):
    """Any file can enter rustdoc through include_str!, regardless of its extension."""
    # shortcut: every edit builds the base inventory. Replace this with compiler doc dep-info if
    # pull-request volume makes that cost material.
    triggers = set()
    if (root / ".git").exists():
        listed = run(
            root, ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
        )
        sources = [root / relative for relative in listed.split("\0") if relative]
    else:
        sources = root.rglob("*")
    for source in sources:
        if not source.is_file() or source.is_relative_to(target_dir):
            continue
        triggers |= local_dependency_paths(root, source, target_dir)
    return triggers


def inventory(root, target_dir=None, with_dependencies=False):
    """Compiler-enumerated active tests, keyed by stable binary/doctest identity."""
    env = cargo_env(root)
    if target_dir is not None:
        env["CARGO_TARGET_DIR"] = str(target_dir)
    output = run(
        root,
        ["cargo", "test", "--workspace", "--no-run", "--message-format=json"],
        env,
    )
    metadata = workspace_metadata(root)
    custom_harnesses = custom_harness_targets(root, metadata)
    package_roots = {
        package["name"]: Path(package["manifest_path"]).parent for package in metadata["packages"]
    }
    executables = {}
    for line in output.splitlines():
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        if (
            message.get("reason") == "compiler-artifact"
            and message.get("profile", {}).get("test")
            and message.get("executable")
        ):
            executables[artifact_key(root, message)] = Path(message["executable"])

    found, trigger_paths = {}, set()
    for key, executable in sorted(executables.items()):
        package, kinds, target, _source = key.split(":", 3)
        if (package, kinds, target) in custom_harnesses:
            trigger_paths |= dependency_files(root, executable, Path(env["CARGO_TARGET_DIR"]))
            digest = source_digest(root, executable, Path(env["CARGO_TARGET_DIR"]))
            # shortcut: every custom-source or local module/include edit needs review; replace
            # hashes with stable check IDs if a harness grows a machine-readable inventory.
            found[key] = frozenset({f"source-sha256:{digest}"})
            continue
        listed = parse_test_listing(run(root, [executable, "--list"], env))
        ignored = parse_test_listing(run(root, [executable, "--ignored", "--list"], env))
        found[key] = frozenset(listed - ignored)

    docs, ignored_docs = {}, {}
    for package in metadata["packages"]:
        if not any(target.get("doctest") for target in package["targets"]):
            continue
        name = package["name"]
        docs[name] = parse_test_listing(
            run(root, ["cargo", "test", "-p", name, "--doc", "--", "--list"], env)
        )
        ignored_docs[name] = parse_test_listing(
            run(root, ["cargo", "test", "-p", name, "--doc", "--", "--ignored", "--list"], env)
        )
    doc_sources = doctest_input_paths(root, Path(env["CARGO_TARGET_DIR"]))
    if with_dependencies:
        trigger_paths |= doc_sources
    for package, names in docs.items():
        active = normalize_doctests(names, ignored_docs.get(package, set()))
        if active:
            found[f"doctest:{package}"] = active
    return (found, trigger_paths) if with_dependencies else found


def rust_inputs_changed(root, base):
    result = subprocess.run(
        ["git", "diff", "--quiet", base, "--", *RUST_INPUTS],
        cwd=root,
        capture_output=True,
    )
    if result.returncode not in (0, 1):
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace").strip())
    return result.returncode == 1


def dependency_inputs_changed(root, base, dependencies):
    if not dependencies:
        return False
    untracked = set(
        run(
            root,
            ["git", "ls-files", "-z", "--others", "--exclude-standard"],
        ).split("\0")
    )
    if any(path.as_posix() in untracked for path in dependencies):
        return True
    result = subprocess.run(
        [
            "git",
            "diff",
            "--quiet",
            base,
            "--",
            *(f":(literal){path.as_posix()}" for path in dependencies),
        ],
        cwd=root,
        capture_output=True,
    )
    if result.returncode not in (0, 1):
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace").strip())
    return result.returncode == 1


def base_inventory(root, base, target_dir):
    with tempfile.TemporaryDirectory(prefix="zdownloader-test-guard-") as temporary:
        worktree = Path(temporary) / "base"
        run(root, ["git", "worktree", "add", "--detach", worktree, base])
        try:
            # Cargo build-script fingerprints include absolute package paths; sharing the head
            # target directory with another worktree can execute the wrong build script.
            # shortcut: the separate base target doubles cold builds; add dependency-only cache
            # reuse if pull-request volume makes that cost material.
            return inventory(worktree, target_dir / "test-guard-base")
        finally:
            run(root, ["git", "worktree", "remove", "--force", worktree])


def load_allowlist(path=ALLOWLIST):
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or any(
        not isinstance(key, str) or not key or not isinstance(reason, str) or not reason.strip()
        for key, reason in data.items()
    ):
        raise ValueError("test guard allowlist must map binary::test keys to non-empty reasons")
    return data


def compare_inventories(before, after, allowlist):
    """Return (unexpected removals, approved exceptions) as readable strings."""
    problems, allowed = [], []
    for binary, names in sorted(before.items()):
        for name in sorted(names - after.get(binary, frozenset())):
            key = f"{binary}::{name}"
            detail = f"{key}: active test removed or disabled"
            if key in allowlist:
                allowed.append(f"{detail}; approved: {allowlist[key]}")
            else:
                problems.append(detail)
    return problems, allowed


def check(root, base):
    target_dir = Path(cargo_env(root)["CARGO_TARGET_DIR"])
    after, trigger_paths = inventory(root, with_dependencies=True)
    if not rust_inputs_changed(root, base) and not dependency_inputs_changed(
        root, base, trigger_paths
    ):
        return [], [], "Rust, Cargo, custom harness and doctest inputs unchanged; inventory kept"
    before = base_inventory(root, base, target_dir)
    return (*compare_inventories(before, after, load_allowlist()), None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="revision whose active tests must survive")
    args = parser.parse_args()
    try:
        problems, allowed, unchanged = check(ROOT, args.base)
    except (RuntimeError, ValueError, json.JSONDecodeError) as error:
        sys.exit(f"test guard could not run: {error}")
    if unchanged:
        print(unchanged)
        return
    for line in allowed:
        print(line)
    for line in problems:
        print(line)
    if problems:
        sys.exit(
            f"{len(problems)} active Rust test(s) removed or disabled; restore them or record an "
            "approved exception in tools/dev/test_guard_allowlist.json"
        )
    print("active Rust tests kept")


if __name__ == "__main__":
    main()
