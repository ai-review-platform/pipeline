import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    "hash_inputs", Path(__file__).resolve().parents[1] / "actions/hash-inputs/hash_inputs.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class HashTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.git("init", "-q")
        self.write("src/main.go", "source")
        self.write("tests/case.txt", "test")
        self.write("go.mod", "module example")
        self.write(".golangci.yml", "config")
        self.write("README.md", "docs")
        self.paths = ["src", "go.mod", ".golangci.yml"]

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        self.git("add", "--", name)

    def hash(self, context="go=1;lint=2;pipeline=3"):
        return module.input_hash(self.root, self.paths, context)[0]

    def test_identical(self):
        self.assertEqual(self.hash(), self.hash())

    def test_unrelated_test(self):
        old = self.hash()
        self.write("tests/case.txt", "changed")
        self.assertEqual(old, self.hash())

    def test_source_change(self):
        old = self.hash()
        self.write("src/main.go", "bad code")
        self.assertNotEqual(old, self.hash())

    def test_config_change(self):
        old = self.hash()
        self.write(".golangci.yml", "new rule")
        self.assertNotEqual(old, self.hash())

    def test_dependency_change(self):
        old = self.hash()
        self.write("go.mod", "new dependency")
        self.assertNotEqual(old, self.hash())

    def test_rename(self):
        old = self.hash()
        self.git("mv", "src/main.go", "src/other.go")
        self.assertNotEqual(old, self.hash())

    def test_add(self):
        old = self.hash()
        self.write("src/other.go", "source")
        self.assertNotEqual(old, self.hash())

    def test_delete(self):
        old = self.hash()
        self.git("rm", "-f", "src/main.go")
        self.assertNotEqual(old, self.hash())

    def test_context_change(self):
        self.assertNotEqual(self.hash(), self.hash("go=2;lint=2;pipeline=3"))

    def test_empty_selection_fails(self):
        with self.assertRaises(ValueError):
            module.input_hash(self.root, ["missing"], "context")

    def test_unstaged_change(self):
        old = self.hash()
        (self.root / "src/main.go").write_text("unstaged", encoding="utf-8")
        self.assertNotEqual(old, self.hash())


if __name__ == "__main__":
    unittest.main()
