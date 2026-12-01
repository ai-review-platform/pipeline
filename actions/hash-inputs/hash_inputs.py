"""Deterministic manifest of checked-out Git inputs."""
import hashlib
import os
from pathlib import Path
import subprocess


def input_hash(root, paths, context):
    if not paths or not context:
        raise ValueError("Both pathspecs and execution context are required")
    entries = subprocess.check_output(
        ["git", "ls-files", "--stage", "-z", "--", *paths], cwd=root
    ).split(b"\0")
    digest = hashlib.sha256()

    def add(data):
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)

    add(b"task-input-v1")
    add(context.encode())
    for spec in paths:
        add(spec.encode())
    count = 0
    for entry in sorted(filter(None, entries)):
        metadata, name = entry.split(b"\t", 1)
        mode, _, stage = metadata.split()
        if stage != b"0" or mode not in (b"100644", b"100755", b"120000"):
            raise ValueError("Unmerged or unsupported Git entry")
        path = root / os.fsdecode(name)
        add(name)
        add(mode)
        if path.is_symlink():
            add(b"symlink")
            add(os.fsencode(os.readlink(path)))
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
        Path.cwd(), [p for p in paths if p.strip()], os.environ["TASK_CONTEXT"]
    )
    print(f"Input hash: {result}; tracked files: {count}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print(f"hash={result}", file=output)
