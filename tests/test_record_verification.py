"""Exercise the real Git history and reference updates in a disposable repository."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "record_verification.py"


class VerificationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        (self.root / "app").mkdir()
        (self.root / "app/app.conf").write_text("VersionName = test\n")
        self.git("add", ".")
        self.stable = self.save("base")
        self.git("switch", "-qc", "upstream")
        self.save("author 1")
        self.original = self.save("author 2")
        self.git("switch", "-qc", "dev", "main")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def save(self, name):
        (self.root / name).write_text(name)
        self.git("add", ".")
        self.git("commit", "-qm", name)
        return self.git("rev-parse", "HEAD")

    def verify(self, tested, *args):
        return subprocess.run([sys.executable, SCRIPT, tested, "test", *args],
                              cwd=self.root, text=True, capture_output=True)

    def test_squash_between_merges_and_preserve_pending_merge(self):
        self.save("feature 1")
        self.save("feature 2")
        self.git("merge", "--no-ff", "-m", "sync 1", "upstream")
        self.save("custom 1")
        tested = self.save("custom 2")
        self.git("switch", "-q", "upstream")
        later = self.save("author 3")
        self.git("switch", "-q", "dev")
        self.git("merge", "--no-ff", "-m", "sync 2", "upstream")
        tip = self.save("pending")
        result = self.verify(tested, "--title", "custom", "--apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git("log", "--first-parent", "--format=%s").splitlines(),
                         ["pending", "sync 2", "custom", "sync 1", "feature 2", "base"])
        self.assertEqual(self.git("rev-parse", "main~1^2"), self.original)
        self.assertEqual(self.git("rev-parse", "dev~1^2"), later)
        self.assertEqual(self.git("merge-base", "main", "upstream"), self.original)
        self.assertEqual(self.git("rev-list", "dev..upstream"), "")
        for old, new in [(tested, "main"), (tip, "dev")]:
            self.assertEqual(self.git("rev-parse", old + "^{tree}"), self.git("rev-parse", new + "^{tree}"))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_only_first_parent_snapshots_are_eligible(self):
        self.git("merge", "--no-ff", "-m", "sync", "upstream")
        tip = self.git("rev-parse", "dev")
        self.assertNotEqual(self.verify(self.original, "--apply").returncode, 0)
        self.assertEqual(self.verify(tip).returncode, 0)
        self.assertEqual(self.git("rev-parse", "main"), self.stable)
        self.assertEqual(self.git("rev-parse", "dev"), tip)
        result = self.verify(tip, "--apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git("rev-parse", "main^2"), self.original)
        self.assertEqual(self.git("rev-parse", "main"), self.git("rev-parse", "dev"))


if __name__ == "__main__":
    unittest.main()
