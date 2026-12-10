import unittest

import policy

DASH = "—"


class BranchTest(unittest.TestCase):
    def test_valid(self):
        for name in (
            "feat/history-upsert_sultan",
            "chore/repo-rules_maaz",
            "test/rules_ahmad",
            "fix/a1_x",
        ):
            self.assertEqual(policy.branch_errors(name), [], name)

    def test_invalid(self):
        for name in (
            "main",
            "feature/x_maaz",
            "feat/History_maaz",
            "feat/x",
            "feat/a_b_c1",
            "feat/a--b_maaz",
        ):
            self.assertTrue(policy.branch_errors(name), name)


class MessageTest(unittest.TestCase):
    def test_type_prefix(self):
        for subject in ("feat: add x", "fix(api): y", "chore!: z"):
            self.assertTrue(policy.message_errors(subject, "c"), subject)
        for subject in (
            "Add history upsert",
            "Merge branch 'main' into feat/x_maaz",
            "Fix bug",
        ):
            self.assertEqual(policy.message_errors(subject, "c"), [], subject)

    def test_em_dash(self):
        self.assertTrue(policy.message_errors(f"Add x {DASH} and y", "c"))
        self.assertEqual(policy.message_errors("Add x - and y", "c"), [])

    def test_ai_attribution(self):
        bad = (
            "Co-Authored-By: Claude Opus <noreply@anthropic.com>",
            "co-authored-by: GitHub Copilot <x@y>",
            "Generated with [Claude Code](https://claude.com/claude-code)",
        )
        for line in bad:
            self.assertTrue(policy.message_errors(f"Add x\n\n{line}", "c"), line)
        self.assertEqual(
            policy.message_errors("Add x\n\nCo-authored-by: Ahmad <a@b.c>", "c"), []
        )

    def test_comments_and_scissors_ignored(self):
        msg = f"Add x\n# {DASH} comment\n{policy.SCISSORS}\n+ text {DASH}\n"
        self.assertEqual(policy.message_errors(msg, "c"), [])


class EnvPathTest(unittest.TestCase):
    def test_env_paths(self):
        for path in (
            ".env",
            ".env.local",
            "backend/.env",
            "a/.env.prod",
            "frontend/.env.local",
        ):
            self.assertTrue(policy.is_env_path(path), path)
        for path in (
            ".env.example",
            "frontend/.env.example",
            "env.py",
            "backend/app/config.py",
            ".envrc",
        ):
            self.assertFalse(policy.is_env_path(path), path)


class LockfileTest(unittest.TestCase):
    def test_rules(self):
        both = [policy.LOCKFILE, policy.PACKAGE_JSON]
        self.assertEqual(policy.lockfile_errors(both, policy.REPO_OWNER_LOGIN), [])
        self.assertTrue(policy.lockfile_errors(both, "someone"))
        self.assertTrue(
            policy.lockfile_errors([policy.LOCKFILE], policy.REPO_OWNER_LOGIN)
        )
        self.assertEqual(policy.lockfile_errors(["backend/uv.lock"], "someone"), [])


class SizeTest(unittest.TestCase):
    def test_exclusions(self):
        rows = [
            "1000\t0\tbackend/uv.lock",
            "1000\t0\tfrontend/package-lock.json",
            "1000\t0\tfrontend/src/lib/api/schema.d.ts",
            "1000\t0\tknowledge/playbook/bola.md",
            "1000\t0\tevals/dataset/labels.jsonl",
            "1000\t0\tevals/results/runs/x.json",
            "1000\t0\tdocs/my/PRD.md",
            "-\t-\timage.png",
            "10\t5\tbackend/app/main.py",
        ]
        numstat = "\n".join(rows)
        self.assertEqual(policy.counted_lines(numstat), 15)

    def test_limit_and_label(self):
        numstat = "1501\t0\tbackend/app/main.py"
        self.assertTrue(policy.size_errors(numstat, []))
        self.assertEqual(policy.size_errors(numstat, [policy.LARGE_PR_LABEL]), [])
        self.assertEqual(policy.size_errors("1500\t0\tbackend/app/main.py", []), [])


if __name__ == "__main__":
    unittest.main()
