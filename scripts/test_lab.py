"""在临时 Git 仓里检验四角色五步新流转、历史七步兼容及真实验收反例。"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class LabChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        (self.root / "scripts").mkdir()
        shutil.copy(Path(__file__).with_name("lab.py"), self.root / "scripts")
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.slug = "01-fixture"
        self.directory = self.root / "labs/example"
        self.exp = self.directory / self.slug
        self.results = self.exp / "results"
        self.results.mkdir(parents=True)
        (self.root / ".gitignore").write_text("*.hprof\n")
        self.rows = []
        for state, role, actor, names in (
            ("PROPOSED", "owner", "o", ["design.md"]),
            ("DESIGNED", "owner", "o", ["design.md"]),
            ("IMPLEMENTED", "executor", "e", ["Makefile"]),
            ("EXECUTED", "executor", "e", ["results/run.txt"]),
            ("REVIEWED", "reviewer", "r", ["results/review.md"]),
            ("VERIFIED", "verifier", "v", ["results/verify.md", "results/repeat.txt"]),
            ("ACCEPTED", "director", "d", ["results/acceptance.md"]),
        ):
            for name in names:
                (self.exp / name).write_text("decision PASS\n" if name.endswith(".md") else "fixture\n")
            refs = ",".join(f"{self.slug}/{name}" for name in names)
            self.rows.append(" | ".join((self.slug, state, role, actor, refs)))
        self.write_rows(self.rows)
        digest = self.cli("--fingerprint", str(self.exp)).stdout
        (self.results / "acceptance.md").write_text(f"decision PASS\n{digest}")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def write_rows(self, rows):
        (self.directory / "plan.md").write_text("```lab-events\n" + "\n".join(rows) + "\n```\n")

    def cli(self, *args):
        return subprocess.run([sys.executable, "scripts/lab.py", *args], cwd=self.root, capture_output=True, text=True)

    def fails(self, clue, *args):
        result = self.cli(*args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(clue, result.stderr)

    def test_accept_and_drift(self):
        self.assertIn("ACCEPTED=1", self.cli("--base", "HEAD").stdout)
        (self.exp / "Makefile").write_text("changed")
        self.fails("指纹")

    def test_jump_and_self_review(self):
        self.write_rows(self.rows[:3] + self.rows[4:5])
        self.fails("非法流转")
        self.write_rows(self.rows[:4] + [self.rows[4].replace("| r |", "| e |")])
        self.fails("独立角色")
        self.write_rows(self.rows[:4] + [self.rows[4].replace("| r |", "| o |")])
        self.fails("设计者")

    def test_implemented_needs_entry(self):
        self.write_rows(self.rows[:2] + [self.rows[2].replace("Makefile", "design.md")])
        self.fails("运行入口")

    def test_verify_needs_new_log_and_new_report(self):
        for old, reused, reason in [("repeat.txt", "run.txt", "原始输出"), ("verify.md", "review.md", "独立报告")]:
            with self.subTest(old=old):
                self.write_rows(self.rows[:5] + [self.rows[5].replace(old, reused)])
                self.fails(reason)

    def test_missing_or_ignored_evidence(self):
        (self.results / "repeat.hprof").write_text("ignored")
        self.write_rows(self.rows[:5] + [self.rows[5].replace("repeat.txt", "repeat.hprof")])
        self.fails("忽略")
        (self.results / "repeat.txt").unlink()
        self.write_rows(self.rows[:6])
        self.fails("缺少证据")

    def test_exception_and_replay(self):
        failed = self.rows[6].replace("ACCEPTED", "FAILED")
        self.write_rows(self.rows + [failed, self.rows[2]])
        self.assertIn("IMPLEMENTED=1", self.cli().stdout)
        self.write_rows(self.rows + [failed, self.rows[2], self.rows[3]])
        self.fails("原始输出")
        blocked = self.rows[0].replace("PROPOSED", "BLOCKED")
        self.write_rows(self.rows[:1] + [blocked, self.rows[2]])
        self.fails("非法流转")

    def test_blocked_recovery_and_terminal_superseded(self):
        proposal = self.rows[0]
        blocked = proposal.replace("PROPOSED", "BLOCKED")
        retired = proposal.replace("PROPOSED | owner | o", "SUPERSEDED | director | d")
        self.write_rows([proposal, blocked, proposal, self.rows[1], retired])
        self.assertIn("SUPERSEDED=1", self.cli().stdout)
        self.write_rows([proposal, retired, proposal])
        self.fails("非法流转")

    def test_new_topic_and_scenario_from_shared_template(self):
        template = Path(__file__).resolve().parents[1] / "templates/direction"
        for scope in ("labs/redis", "scenarios/cache-consistency"):
            dest = self.root / scope
            shutil.copytree(template, dest)
            plan = dest / "plan.md"
            event = "01-fixture | PROPOSED | owner | topic-session | README.md"
            plan.write_text(plan.read_text().replace("```lab-events\n", f"```lab-events\n{event}\n"))
        report = self.cli("--base", "HEAD")
        self.assertEqual(report.returncode, 0, report.stderr)
        self.assertIn("合计 3 PROPOSED=2 ACCEPTED=1", report.stdout)

    def test_append_only(self):
        self.write_rows(self.rows[:6])
        self.fails("历史事件", "--base", "HEAD")
        self.write_rows(self.rows)
        (self.results / "review.md").write_text("changed")
        self.fails("记录被修改", "--base", "HEAD")

    def test_four_role_streamlined_workflow(self):
        """检验新的四角色五步流转（PROPOSED -> CONFIRMED -> EXECUTED -> AUDITED -> ACCEPTED）及门禁。"""
        slug = "02-rabbitmq-dlx"
        exp = self.directory / slug
        res = exp / "results"
        res.mkdir(parents=True)
        (exp / "design.md").write_text("confirmed scope\n")
        (exp / "Makefile").write_text("up:\n\ttrue\n")
        (res / "exec.txt").write_text("baseline vs dlx\n")
        (res / "audit.md").write_text("decision PASS\n")
        (res / "audit-replay.txt").write_text("replayed output\n")
        (res / "acceptance.md").write_text("placeholder\n")

        # 1. 直接 EXECUTED 若未引用 Makefile/run.sh 必须拒绝
        bad_exec = [
            f"{slug} | PROPOSED | owner | main-coord | {slug}/design.md",
            f"{slug} | CONFIRMED | owner | main-coord | {slug}/design.md",
            f"{slug} | EXECUTED | executor | exec-subagent | {slug}/results/exec.txt",
        ]
        self.write_rows(self.rows + bad_exec)
        self.fails("运行入口")

        # 2. AUDITED 缺少复跑原始输出或与 owner/executor 身份冲突必须拒绝
        valid_prefix = [
            f"{slug} | PROPOSED | owner | main-coord | {slug}/design.md",
            f"{slug} | CONFIRMED | owner | main-coord | {slug}/design.md",
            f"{slug} | EXECUTED | executor | exec-subagent | {slug}/Makefile,{slug}/results/exec.txt",
        ]
        self.write_rows(self.rows + valid_prefix + [
            f"{slug} | AUDITED | auditor | audit-subagent | {slug}/results/audit.md"
        ])
        self.fails("原始输出")

        self.write_rows(self.rows + valid_prefix + [
            f"{slug} | AUDITED | auditor | exec-subagent | {slug}/results/audit.md,{slug}/results/audit-replay.txt"
        ])
        self.fails("独立角色")

        self.write_rows(self.rows + valid_prefix + [
            f"{slug} | AUDITED | auditor | main-coord | {slug}/results/audit.md,{slug}/results/audit-replay.txt"
        ])
        self.fails("设计者")

        # 3. 完整合规四角色闭环（主会话兼任 owner 与 coordinator，两个独立子会话分别担任 executor 与 auditor）
        full_flow = valid_prefix + [
            f"{slug} | AUDITED | auditor | audit-subagent | {slug}/results/audit.md,{slug}/results/audit-replay.txt",
            f"{slug} | ACCEPTED | coordinator | main-coord | {slug}/results/acceptance.md",
        ]
        self.write_rows(self.rows + full_flow)
        digest = self.cli("--fingerprint", str(exp)).stdout
        (res / "acceptance.md").write_text(f"decision PASS\n{digest}")
        report = self.cli("--base", "HEAD")
        self.assertEqual(report.returncode, 0, report.stderr)
        self.assertIn("合计 2 ACCEPTED=2", report.stdout)


if __name__ == "__main__":
    unittest.main()
