"""Deterministic manifest of checked-out Git inputs."""
import hashlib
import os
from pathlib import Path
import subprocess


def tracked_entries(root, paths):
    if not paths:
        return []
    return list(filter(None, subprocess.check_output(
        ["git", "ls-files", "--stage", "-z", "--", *paths], cwd=root
    ).split(b"\0")))


def input_hash(root, paths, context, metadata_paths=None):
    if not paths or not context:
        raise ValueError("Both pathspecs and execution context are required")
    metadata_paths = metadata_paths or []
    entries = tracked_entries(root, paths)
    metadata_names = {entry.split(b"\t", 1)[1] for entry in tracked_entries(root, metadata_paths)}
    digest = hashlib.sha256()

    def add(data):
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)

    add(b"task-input-v2")
    add(context.encode())
    for spec in paths:
        add(spec.encode())
    add(b"metadata-paths")
    for spec in metadata_paths:
        add(spec.encode())
    count = 0
    for entry in sorted(entries, key=lambda entry: entry.split(b"\t", 1)[1]):
        metadata, name = entry.split(b"\t", 1)
        mode, _, stage = metadata.split()
        if stage != b"0" or mode not in (b"100644", b"100755", b"120000"):
            raise ValueError("Unmerged or unsupported Git entry")
        path = root / os.fsdecode(name)
        add(name)
        add(mode)
        if path.is_symlink():
            raise ValueError("Symlink inputs are unsupported; refusing to cache")
        if not path.is_file():
            raise ValueError("Missing or unsupported checkout input")
        if name in metadata_names:
            add(b"metadata-only")
        else:
            add(b"file")
            add(path.read_bytes())
        count += 1
    if not count:
        raise ValueError("No matching tracked inputs; refusing to cache")
    return digest.hexdigest(), count


if __name__ == "__main__":
    paths = os.environ["TASK_PATHS"].splitlines()
    result, count = input_hash(
        Path.cwd(), [p for p in paths if p.strip()], os.environ["TASK_CONTEXT"],
        [p for p in os.environ.get("TASK_METADATA_PATHS", "").splitlines() if p.strip()]
    )
    print(f"Input hash: {result}; tracked files: {count}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print(f"hash={result}", file=output)
