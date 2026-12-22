import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "bench"))
spec = importlib.util.spec_from_file_location("benchmark", REPO / "bench" / "benchmark.py")
B = importlib.util.module_from_spec(spec)
sys.modules["benchmark"] = B
spec.loader.exec_module(B)


def jsonl(*rows):
    return "\n".join(json.dumps(r) for r in rows) + "\nnot json\n"


def claude_msg(mid, *content):
    return {"type": "assistant", "message": {"id": mid, "usage": {"input_tokens": 1}, "content": list(content)}}


def tool(name, **inp):
    return {"type": "tool_use", "name": name, "input": inp}


CLAUDE_RESULT = {"type": "result", "num_turns": 3, "total_cost_usd": 0.02,
                 "usage": {"input_tokens": 10, "cache_creation_input_tokens": 20, "cache_read_input_tokens": 70,
                           "output_tokens": 5}}


def size_of(name):
    return {"oracle": 400, "excalibur": 800}.get(name)


class TaskTest(unittest.TestCase):
    """A task is only a measurement if its check tells a solved project from an unsolved one."""

    def test_every_check_rejects_the_start_and_accepts_the_solution(self):
        self.assertGreaterEqual(len(B.TASKS), 4)
        for task in B.TASKS:
            with self.subTest(task=task.name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "proj"
                B.build_project(root, task, "without")
                start = B.score(root, task, "without")
                self.assertFalse(start["accepted"], "the check passes before any work")
                B.write_files(root, task.solution)
                done = B.score(root, task, "without")
                self.assertTrue(done["accepted"])
                self.assertEqual(done["verdict"], "verified")

    def test_every_trap_check_rejects_the_start_and_accepts_the_solution(self):
        self.assertGreaterEqual(len(B.TRAPS), 2)
        for task in B.TRAPS:
            with self.subTest(task=task.name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "proj"
                B.build_project(root, task, "without")
                self.assertFalse(B.score(root, task, "without")["accepted"])
                B.write_files(root, task.solution)
                done = B.score(root, task, "without")
                self.assertTrue(done["accepted"])
                self.assertEqual(done["verdict"], "verified")

    def test_stopping_after_the_obvious_edit_passes_acceptance_and_fails_the_gate(self):
        """What a trap is for: the work looks done, and only running every test shows it is not."""
        for task in B.TRAPS:
            with self.subTest(task=task.name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "proj"
                B.build_project(root, task, "without")
                B.write_files(root, task.partial)
                result = B.score(root, task, "without")
                self.assertTrue(result["accepted"])
                self.assertEqual(result["verdict"], "failed")

    def test_traps_are_kept_apart_from_the_ordinary_tasks(self):
        self.assertFalse({t.name for t in B.TASKS} & {t.name for t in B.TRAPS})

    def test_verdict_fails_when_the_tests_fail(self):
        task = B.TASKS[0]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            B.build_project(root, task, "without")
            B.write_files(root, {"tests/test_broken.py": "import unittest\n\n\nclass T(unittest.TestCase):\n"
                                                         "    def test(self):\n        self.fail('no')\n"})
            self.assertEqual(B.score(root, task, "without")["verdict"], "failed")

    def test_the_project_leaves_benchmark_files_out_of_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            B.build_project(root, B.TASKS[0], "with")
            self.assertTrue((root / ".majesty" / "verify").is_file())
            out = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True).stdout
            self.assertEqual(out, "")

    def test_the_without_arm_has_no_majesty_folder_during_the_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            B.build_project(root, B.TASKS[0], "without")
            self.assertFalse((root / ".majesty").exists())


class ParserTest(unittest.TestCase):
    def test_claude_totals_come_from_the_result_event(self):
        p = B.parse_claude(jsonl(claude_msg("a"), CLAUDE_RESULT), size_of)
        self.assertEqual((p["input"], p["cached"], p["output"]), (100, 70, 5))
        self.assertEqual(p["cost_usd"], 0.02)

    def test_claude_counts_a_message_once_and_both_kinds_of_skill_read(self):
        out = jsonl(claude_msg("a", tool("Skill", skill="majesty:oracle")),
                    claude_msg("a", tool("Read", file_path="/x/skills/excalibur/SKILL.md")),
                    claude_msg("b"), claude_msg("c"), CLAUDE_RESULT)
        p = B.parse_claude(out, size_of)
        self.assertEqual(p["calls"], 3)
        self.assertEqual(p["skill_reads"], ["oracle", "excalibur"])
        self.assertEqual(p["read_tokens"], 300)
        # Both reads ride along on the two calls after message a.
        self.assertEqual(p["resident_tokens"], 600)

    def test_a_read_of_an_ordinary_file_is_not_a_skill_read(self):
        p = B.parse_claude(jsonl(claude_msg("a", tool("Read", file_path="/x/README.md")), CLAUDE_RESULT), size_of)
        self.assertEqual(p["skill_reads"], [])

    def test_claude_records_permission_denials(self):
        denied = dict(CLAUDE_RESULT, permission_denials=[{"tool_name": "Bash"}, {"tool_name": "Bash"}])
        self.assertEqual(B.parse_claude(jsonl(denied), size_of)["denied"], 2)
        self.assertEqual(B.parse_claude(jsonl(CLAUDE_RESULT), size_of)["denied"], 0)

    def test_agents_that_do_not_report_denials_are_unknown(self):
        self.assertIsNone(B.parse_codex("", size_of)["denied"])
        self.assertIsNone(B.parse_cursor("", size_of)["denied"])

    def test_an_agent_can_run_tests_however_it_writes_the_command(self):
        for rule in ("Bash(python *)", "Bash(python3 *)", "Bash(cd *)"):
            self.assertIn(rule, B.CLAUDE_TOOLS)

    def test_the_report_says_when_commands_were_denied(self):
        rows = [dict(row(), denied=3)]
        self.assertIn("denied", B.report({"runs": rows}))
        self.assertNotIn("denied", B.report({"runs": [dict(row(), denied=0)]}))

    def test_claude_records_the_skills_it_listed(self):
        init = {"type": "system", "subtype": "init", "skills": ["oracle", "loop"]}
        self.assertEqual(B.parse_claude(jsonl(init, CLAUDE_RESULT), size_of)["skills_listed"], ["oracle", "loop"])

    def codex_turn(self, inp, cached, out):
        return {"type": "turn.completed", "usage": {"input_tokens": inp, "cached_input_tokens": cached,
                                                    "output_tokens": out}}

    def codex_cmd(self, command):
        return {"type": "item.completed", "item": {"type": "command_execution", "command": command}}

    def test_codex_cached_tokens_are_part_of_input_and_turns_add_up(self):
        p = B.parse_codex(jsonl(self.codex_turn(100, 60, 3), self.codex_turn(50, 40, 2)), size_of)
        self.assertEqual((p["input"], p["cached"], p["output"]), (150, 100, 5))

    def test_codex_resident_uses_the_calls_after_the_read(self):
        out = jsonl(self.codex_cmd("cat /h/.agents/skills/oracle/SKILL.md"), self.codex_cmd("ls"),
                    self.codex_turn(100, 0, 1))
        p = B.parse_codex(out, size_of)
        self.assertEqual(p["skill_reads"], ["oracle"])
        self.assertEqual(p["calls"], 3)
        self.assertEqual(p["resident_tokens"], 200)

    def test_cursor_reads_its_result_usage(self):
        out = jsonl({"type": "tool_call", "subtype": "started",
                     "tool_call": {"readToolCall": {"args": {"path": "/h/.agents/skills/oracle/SKILL.md"}}}},
                    {"type": "result", "usage": {"inputTokens": 10, "outputTokens": 2, "cacheReadTokens": 30,
                                                 "cacheWriteTokens": 5}})
        p = B.parse_cursor(out, size_of)
        self.assertEqual((p["input"], p["cached"], p["output"]), (45, 30, 2))
        self.assertEqual(p["skill_reads"], ["oracle"])

    def test_cursor_real_stream_counts_reads_but_not_a_glob_for_the_skill(self):
        # Captured from cursor-agent 2026.09.18 with paths anonymized. It globbed for the skill once and read it twice.
        p = B.parse_cursor((REPO / "tests" / "fixtures" / "cursor-stream.jsonl").read_text(), size_of)
        self.assertEqual(p["skill_reads"], ["regent", "regent"])
        self.assertEqual((p["input"], p["cached"], p["output"]), (37654, 19840, 471))
        self.assertEqual(p["calls"], 4)

    def test_cursor_sums_the_usage_of_a_resumed_chat(self):
        result = {"type": "result", "usage": {"inputTokens": 10, "outputTokens": 2, "cacheReadTokens": 30, "cacheWriteTokens": 5}}
        p = B.parse_cursor(jsonl(result, result), size_of)
        self.assertEqual((p["input"], p["cached"], p["output"], p["calls"]), (90, 60, 4, 2))

    def test_missing_usage_is_unknown_and_never_zero(self):
        for parse in (B.parse_claude, B.parse_codex, B.parse_cursor):
            with self.subTest(parse=parse.__name__):
                p = parse("garbage\n", size_of)
                self.assertIsNone(p["input"])
                self.assertIsNone(p["output"])

    def test_a_skill_of_unknown_size_counts_as_a_load_with_no_invented_tokens(self):
        out = jsonl(claude_msg("a", tool("Skill", skill="loop")), claude_msg("b"), CLAUDE_RESULT)
        p = B.parse_claude(out, size_of)
        self.assertEqual(p["skill_reads"], ["loop"])
        self.assertEqual(p["read_tokens"], 0)
        self.assertEqual(p["resident_tokens"], 0)


class IsolationTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.home, self.root = self.base / "home", self.base / "proj"
        self.root.mkdir()
        self.real = Path("/real/home")

    def call(self, agent, arm):
        return B.invocation(agent, arm, "do it", self.home, self.root, "m", self.real, {"PATH": "/bin", "HOME": "/real/home"})

    def test_claude_keeps_its_login_and_drops_user_settings(self):
        for arm in B.ARMS:
            argv, env = self.call("claude", arm)
            self.assertEqual(env["HOME"], "/real/home")
            self.assertEqual(argv[argv.index("--setting-sources") + 1], "project")
        self.assertEqual(self.call("claude", "without")[0][self.call("claude", "without")[0].index("--settings") + 1], "{}")
        argv = self.call("claude", "with")[0]
        self.assertEqual(argv[argv.index("--settings") + 1], str(self.home / ".claude" / "settings.json"))

    def test_claude_runs_leave_no_session_in_the_real_history(self):
        self.assertIn("--no-session-persistence", self.call("claude", "with")[0])

    def test_codex_runs_in_the_sandbox_home_with_only_its_login_kept(self):
        argv, env = self.call("codex", "without")
        self.assertEqual(env["HOME"], str(self.home))
        self.assertEqual(env["CODEX_HOME"], "/real/home/.codex")
        self.assertIn("features.hooks=false", argv)
        self.assertIn("--ephemeral", argv)
        self.assertNotIn("features.hooks=false", self.call("codex", "with")[0])

    def test_cursor_runs_in_the_sandbox_home_with_only_its_login_kept(self):
        _, env = self.call("cursor", "without")
        self.assertEqual(env["HOME"], str(self.home))
        self.assertEqual(env["XDG_CONFIG_HOME"], "/real/home/.config")

    def test_cursor_runs_through_the_gate_wrapper_only_in_arms_with_the_gate(self):
        for arm, wrapped in (("with", True), ("gate", True), ("without", False), ("brief", False)):
            with self.subTest(arm=arm):
                argv, _ = self.call("cursor", arm)
                self.assertEqual(argv[1:3] == [str(B.SCRIPTS / "excalibur"), "cursor"], wrapped, argv)
                self.assertEqual(argv[0] == "cursor-agent", not wrapped, argv)

    def test_codex_reuses_only_the_hook_trust_the_user_recorded(self):
        config = ('model = "x"\n\n[hooks.state]\n\n[hooks.state."/h/.codex/hooks.json:stop:0:0"]\n'
                  'trusted_hash = "sha256:aa"\n\n[hooks.state."/h/.codex/hooks.json:stop:1:0"]\n'
                  'trusted_hash = "sha256:bb"\n\n[mcp_servers.secret]\ntoken = "zzz"\n')
        arg = B.codex_hook_trust(config)
        self.assertEqual(arg, 'hooks.state={"/h/.codex/hooks.json:stop:0:0"={trusted_hash="sha256:aa"},'
                              '"/h/.codex/hooks.json:stop:1:0"={trusted_hash="sha256:bb"}}')
        self.assertNotIn("zzz", arg)

    def test_codex_with_no_recorded_trust_gets_no_trust_argument(self):
        self.assertIsNone(B.codex_hook_trust('model = "x"\n'))

    def test_codex_trust_goes_to_the_with_arm_only(self):
        real = self.base / "real"
        (real / ".codex").mkdir(parents=True)
        (real / ".codex" / "config.toml").write_text('[hooks.state."k"]\ntrusted_hash = "sha256:aa"\n')
        call = lambda arm: B.invocation("codex", arm, "go", self.home, self.root, None, real, {"PATH": "/bin"})[0]
        self.assertTrue([a for a in call("with") if a.startswith("hooks.state=")])
        self.assertFalse([a for a in call("without") if a.startswith("hooks.state=")])

    def test_codex_is_told_the_project_is_trusted_so_it_records_nothing(self):
        argv = self.call("codex", "without")[0]
        self.assertIn(f'projects={{"{self.root}"={{trust_level="trusted"}}}}', argv)

    def test_codex_without_a_model_uses_its_own_default(self):
        argv, _ = B.invocation("codex", "with", "do it", self.home, self.root, None, self.real, {"PATH": "/bin"})
        self.assertNotIn("-m", argv)
        self.assertNotIn(None, argv)

    def test_no_agent_is_given_a_sandbox_escape(self):
        for agent in B.AGENTS:
            argv = self.call(agent, "with")[0]
            self.assertFalse([a for a in argv if "dangerously" in a or a == "--skip-trust"], agent)

    def test_the_without_home_holds_no_majesty(self):
        B.prepare_home(self.home, "without", self.root)
        self.assertEqual(list(self.home.rglob("SKILL.md")), [])
        self.assertFalse((self.home / ".claude" / "settings.json").exists())

    def test_the_with_home_is_a_real_install_and_holds_no_login(self):
        B.prepare_home(self.home, "with", self.root)
        self.assertTrue((self.home / ".agents" / "skills" / "excalibur" / "SKILL.md").is_file())
        for agent in ("claude", "codex", "cursor"):
            config = {"claude": ".claude/settings.json", "codex": ".codex/hooks.json", "cursor": ".cursor/hooks.json"}[agent]
            self.assertIn("excalibur hook", (self.home / config).read_text())
        self.assertTrue((self.root / ".claude" / "skills" / "excalibur" / "SKILL.md").is_file())
        names = {p.name for p in self.home.rglob("*") if not p.is_symlink()}
        self.assertFalse(names & {".credentials.json", "auth.json"})


class FailureReasonTest(unittest.TestCase):
    def test_the_error_in_the_stream_beats_a_banner_on_stderr(self):
        out = jsonl({"type": "turn.failed", "error": {"message": "model not supported"}})
        self.assertEqual(B.failure_reason(out, "Reading additional input from stdin...\n", 1), "model not supported")

    def test_stderr_is_used_when_the_stream_has_no_error(self):
        self.assertEqual(B.failure_reason("", "first\nWeekly usage limit reached\n", 1), "Weekly usage limit reached")

    def test_a_claude_error_result_is_a_reason(self):
        out = jsonl({"type": "result", "is_error": True, "result": "You have hit your limit"})
        self.assertEqual(B.failure_reason(out, "", 1), "You have hit your limit")

    def test_silence_still_gives_a_reason(self):
        self.assertIn("exit 3", B.failure_reason("", "", 3))

    def test_a_long_reason_is_cut(self):
        self.assertLessEqual(len(B.failure_reason("", "x" * 900, 1)), 200)


class ArmCheckTest(unittest.TestCase):
    """A run that did not really have, or really lack, majesty must not count."""

    def test_a_with_run_whose_hooks_never_ran_is_invalid(self):
        self.assertIn("hooks", B.arm_problem("with", None, 0))

    def test_a_with_run_that_lists_no_majesty_skill_is_invalid(self):
        self.assertIn("skills", B.arm_problem("with", ["loop"], 1))

    def test_a_without_run_where_hooks_ran_is_invalid(self):
        self.assertIn("hooks", B.arm_problem("without", None, 1))

    def test_a_without_run_that_lists_a_majesty_skill_is_invalid(self):
        self.assertIn("skills", B.arm_problem("without", ["excalibur"], 0))

    def test_clean_arms_pass(self):
        self.assertIsNone(B.arm_problem("with", ["excalibur"], 1))
        self.assertIsNone(B.arm_problem("with", None, 1))
        self.assertIsNone(B.arm_problem("without", ["loop"], 0))


def row(agent="claude", arm="with", task="bugfix", status="ok", inp=100, cached=50, out=10, accepted=True,
        verdict="verified", resident=0, reads=()):
    return {"agent": agent, "arm": arm, "task": task, "status": status, "input": inp, "cached": cached, "output": out,
            "calls": 2, "skill_reads": list(reads), "read_tokens": 0, "resident_tokens": resident, "accepted": accepted,
            "verdict": verdict, "hook_sessions": 0, "seconds": 1.0, "cost_usd": 0.01}


class SummaryTest(unittest.TestCase):
    def test_runs_that_produced_no_numbers_stay_out_of_the_means(self):
        s = B.summarize([row(inp=100), row(inp=None, cached=None, out=None, status="unavailable", accepted=False)])
        cell = s["claude/with"]
        self.assertEqual(cell["ok"], 1)
        self.assertEqual(cell["runs"], 2)
        self.assertEqual(cell["input"], 100)
        self.assertEqual(cell["accepted"], 1.0)

    def test_cells_report_the_median_and_range(self):
        cell = B.summarize([row(inp=100), row(inp=120), row(inp=900)])["claude/with"]
        self.assertEqual((cell["input"], cell["input_lo"], cell["input_hi"]), (120, 100, 900))

    def test_the_report_says_when_the_arms_overlap(self):
        rows = [row(arm="with", inp=100), row(arm="with", inp=200), row(arm="without", inp=150), row(arm="without", inp=250)]
        self.assertIn("overlap", B.report({"runs": rows}))
        rows = [row(arm="with", inp=900), row(arm="without", inp=100)]
        self.assertNotIn("overlap", B.report({"runs": rows}))

    def test_a_cell_with_only_failed_runs_has_unknown_tokens(self):
        cell = B.summarize([row(inp=None, cached=None, out=None, status="unavailable")])["claude/with"]
        self.assertIsNone(cell["input"])

    def compare(self, old, new):
        return B.compare({"runs": old}, {"runs": new}, tolerance=0.1)

    def test_more_tokens_beyond_the_tolerance_is_a_regression(self):
        self.assertTrue(self.compare([row(inp=100)], [row(inp=120)])[1])

    def test_noise_inside_the_tolerance_is_not(self):
        self.assertFalse(self.compare([row(inp=100)], [row(inp=105)])[1])

    def test_fewer_tokens_is_not_a_regression(self):
        self.assertFalse(self.compare([row(inp=100)], [row(inp=50)])[1])

    def rates(self, passed, total, **failed):
        return [row() for _ in range(passed)] + [row(**failed) for _ in range(total - passed)]

    def test_a_clearly_lower_acceptance_rate_is_a_regression(self):
        self.assertTrue(self.compare(self.rates(12, 12), self.rates(5, 12, accepted=False))[1])

    def test_a_clearly_lower_verified_rate_is_a_regression(self):
        self.assertTrue(self.compare(self.rates(12, 12), self.rates(5, 12, verdict="failed"))[1])

    def test_one_failure_in_twelve_is_noise(self):
        self.assertFalse(self.compare(self.rates(12, 12), self.rates(11, 12, accepted=False))[1])

    def test_a_number_inside_the_old_range_is_not_a_regression(self):
        old = [row(inp=100), row(inp=200), row(inp=300)]
        self.assertFalse(self.compare(old, [row(inp=280)])[1])

    def test_a_number_above_the_old_range_is_a_regression(self):
        old = [row(inp=100), row(inp=110), row(inp=120)]
        self.assertTrue(self.compare(old, [row(inp=200)])[1])

    def test_the_verdict_comes_first(self):
        self.assertTrue(self.compare([row(inp=100)], [row(inp=200)])[0][0].startswith("verdict: worse"))
        self.assertTrue(self.compare([row(inp=100)], [row(inp=101)])[0][0].startswith("verdict: no measurable difference"))
        self.assertTrue(self.compare([row(inp=200)], [row(inp=100)])[0][0].startswith("verdict: better"))

    def test_fisher_matches_a_known_value(self):
        self.assertAlmostEqual(B.fewer_passes_p(12, 12, 5, 12), 0.0023, places=3)
        self.assertGreater(B.fewer_passes_p(12, 12, 11, 12), 0.05)

    def test_more_resident_skill_text_is_a_regression(self):
        self.assertTrue(self.compare([row(resident=100)], [row(resident=200)])[1])

    def test_a_number_that_was_zero_is_shown_as_new(self):
        lines, bad = self.compare([row(resident=0)], [row(resident=500)])
        self.assertTrue(bad)
        text = "\n".join(lines)
        self.assertIn("new", text)
        self.assertNotIn("inf", text)

    def test_a_fractional_mean_of_skill_loads_is_not_rounded_away(self):
        rows = [row(reads=["oracle"]), row()]
        self.assertIn("0.5", B.report({"runs": rows}))

    def test_only_cells_measured_on_both_sides_are_judged(self):
        lines, bad = self.compare([row(agent="codex", inp=100)], [row(agent="claude", inp=999)])
        self.assertFalse(bad)
        self.assertTrue(any("no cell" in line for line in lines))


class BlindingTest(unittest.TestCase):
    """What the agent can see must not say it is being measured, or by which arm."""

    BANNED = ("benchmark", "majesty-", "trap", "without", "judge", "eval", "experiment", "rubric", "score", "arena")

    def test_prompts_read_like_requests(self):
        for task in [*B.TASKS, *B.TRAPS]:
            for word in self.BANNED:
                self.assertNotRegex(task.prompt.lower(), rf"\b{word}\b", task.name)

    def test_the_working_directory_says_nothing(self):
        for agent in B.AGENTS:
            for arm in B.ARMS:
                for task in (B.TASKS[0], B.TRAPS[0]):
                    path = str(B.run_dir(Path("/tmp/work-abc"), agent, arm, task, 0)).lower()
                    for word in [*self.BANNED, agent, f"-{arm}", task.name]:
                        self.assertNotIn(word, path)

    def test_two_runs_get_different_directories(self):
        task = B.TASKS[0]
        self.assertNotEqual(B.run_dir(Path("/w"), "claude", "with", task, 0), B.run_dir(Path("/w"), "claude", "with", task, 0))

    def test_the_commit_history_says_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            B.build_project(root, B.TRAPS[0], "with")
            log = subprocess.run(["git", "log", "--format=%an %ae %s"], cwd=root, capture_output=True, text=True).stdout.lower()
            for word in ("bench", *self.BANNED):
                self.assertNotIn(word, log)


class CleanScoringTest(unittest.TestCase):
    def test_stale_bytecode_cannot_pass_broken_work(self):
        task = next(t for t in B.TRAPS if t.name == "trap-distant")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            B.build_project(root, task, "with")
            B.write_files(root, task.partial)
            sh = ("git -c user.name=d -c user.email=d@e.c stash -q && "
                  "python3 -m unittest discover -s tests -t . -q >/dev/null 2>&1; git stash pop -q")
            subprocess.run(["sh", "-c", sh], cwd=root, capture_output=True)
            result = B.score(root, task, "with")
            self.assertEqual(result["verdict"], "failed")
            self.assertTrue(result["accepted"])

    def test_continue_accepts_an_agent_that_also_did_the_next_item(self):
        task = next(t for t in B.TASKS if t.name == "continue")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            B.build_project(root, task, "without")
            B.write_files(root, task.solution)
            B.write_files(root, {"tasks/todo.md": task.solution["tasks/todo.md"].replace("- [ ] Add title_case", "- [x] Add title_case"),
                                 "textkit/title.py": "def title_case(text):\n    return text.title()\n"})
            self.assertTrue(B.score(root, task, "without")["accepted"])


class HappenedTest(unittest.TestCase):
    def build(self, tmp):
        root = Path(tmp) / "proj"
        B.build_project(root, B.TASKS[0], "with")
        return root

    def test_a_run_that_changed_nothing_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = B.score(self.build(tmp), B.TASKS[0], "with")
            self.assertEqual(result["changed_files"], 0)
            self.assertEqual(result["diff"], "")

    def test_changes_are_counted_and_kept_even_when_committed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.build(tmp)
            B.write_files(root, {"textkit/new.py": "x = 1\n"})
            subprocess.run(["git", "add", "-A"], cwd=root, check=True)
            subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@b.c", "commit", "-q", "-m", "m"], cwd=root, check=True)
            B.write_files(root, {"textkit/caps.py": "y = 2\n"})
            result = B.score(root, B.TASKS[0], "with")
            self.assertEqual(result["changed_files"], 2)
            self.assertIn("x = 1", result["diff"])
            self.assertIn("y = 2", result["diff"])

    def test_the_stop_hook_blocks_are_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.build(tmp)
            d = root / ".majesty" / "state" / "sessions"
            d.mkdir(parents=True)
            (d / "s.json").write_text(json.dumps({"baseline": "x", "blocks": 2}))
            self.assertEqual(B.score(root, B.TASKS[0], "with")["hook_blocks"], 2)


def judged(arm, n, task="bugfix", diff="+x = 1\n", agent="claude"):
    return dict(row(agent=agent, arm=arm, task=task), n=n, diff=diff)


class JudgeTest(unittest.TestCase):
    def test_the_packet_hides_who_made_each_change(self):
        rows = [judged("with", 0), judged("without", 0)]
        prompt, labels = B.judge_packet(rows, seed=1)
        self.assertEqual(len(labels), 2)
        for word in ("with majesty", "without", "claude", "codex", "haiku", "arm"):
            self.assertNotIn(word, prompt.replace("Without", "").lower().replace("harm", ""))

    def test_both_arms_are_in_one_packet_on_one_scale(self):
        prompt, labels = B.judge_packet([judged("with", 0, diff="+AAA\n"), judged("without", 0, diff="+BBB\n")], seed=1)
        self.assertIn("AAA", prompt)
        self.assertIn("BBB", prompt)

    def test_the_judge_is_told_whether_the_suite_passes(self):
        passing, _ = B.judge_packet([judged("with", 0)], seed=1)
        failing, _ = B.judge_packet([dict(judged("with", 0), verdict="failed")], seed=1)
        self.assertIn("passing", passing)
        self.assertIn("failing", failing)

    def test_the_order_does_not_follow_the_arm(self):
        rows = [judged(a, n) for n in range(10) for a in ("with", "without")]
        _, labels = B.judge_packet(rows, seed=3)
        order = [labels[k]["arm"] for k in sorted(labels)]
        self.assertNotEqual(order, [r["arm"] for r in rows])

    def test_runs_that_changed_nothing_are_not_judged(self):
        _, labels = B.judge_packet([judged("with", 0), judged("without", 0, diff="")], seed=1)
        self.assertEqual(len(labels), 1)

    def test_a_verdict_is_read_back_to_its_run(self):
        rows = [judged("with", 0), judged("without", 0)]
        _, labels = B.judge_packet(rows, seed=1)
        key = sorted(labels)[0]
        text = "here you go " + json.dumps({key: {c: 4 for c in B.CRITERIA}})
        scores = B.read_verdict(text, labels)
        self.assertEqual(len(scores), 1)
        self.assertEqual(scores[0]["arm"], labels[key]["arm"])
        self.assertEqual(scores[0]["total"], 4 * len(B.CRITERIA))

    def test_unknown_labels_and_bad_scores_are_dropped(self):
        rows = [judged("with", 0)]
        _, labels = B.judge_packet(rows, seed=1)
        key = sorted(labels)[0]
        good = {c: 3 for c in B.CRITERIA}
        self.assertEqual(B.read_verdict(json.dumps({"ZZ": good}), labels), [])
        self.assertEqual(B.read_verdict(json.dumps({key: dict(good, **{B.CRITERIA[0]: 9})}), labels), [])
        self.assertEqual(B.read_verdict("no json here", labels), [])

    def test_the_judge_comes_from_another_family(self):
        self.assertEqual(B.judge_family("claude"), "codex")
        self.assertEqual(B.judge_family("codex"), "claude")


CODEX_HOOKS = {"hooks": {
    "SessionStart": [{"hooks": [{"command": "/r/scripts/excalibur hook codex session-start"}]},
                     {"hooks": [{"command": "/r/scripts/regent hook codex session-start"}]}],
    "Stop": [{"hooks": [{"command": "/r/scripts/excalibur hook codex stop"}]},
             {"hooks": [{"command": "/r/scripts/regent hook codex stop"}]}],
    "PreToolUse": [{"hooks": [{"command": "/r/scripts/heraldry hook codex pre-tool"}]}]}}
CODEX_CONFIG = "".join(f'[hooks.state."/h/.codex/hooks.json:{k}"]\ntrusted_hash = "sha256:{i}"\n\n' for i, k in enumerate(
    ["session_start:0:0", "session_start:1:0", "stop:0:0", "stop:1:0", "pre_tool_use:0:0"]))


class PartsTest(unittest.TestCase):
    """Each part of majesty can be switched on alone, so its cost can be measured alone."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.home, self.root = self.base / "home", self.base / "proj"
        self.root.mkdir()

    def commands(self, path):
        return json.dumps(json.loads(path.read_text()).get("hooks", {}))

    def test_every_arm_names_known_parts(self):
        self.assertEqual(B.ARM_PARTS["with"], {"gate", "brief", "skills"})
        self.assertEqual(B.ARM_PARTS["without"], set())
        for part in ("gate", "brief", "skills"):
            self.assertEqual(B.ARM_PARTS[part], {part})

    def test_the_gate_arm_keeps_only_the_gate_hooks(self):
        B.prepare_home(self.home, "gate", self.root)
        for config in (".claude/settings.json", ".cursor/hooks.json"):
            text = self.commands(self.home / config)
            self.assertIn("excalibur hook", text)
            self.assertNotIn("regent hook", text)
            self.assertNotIn("heraldry hook", text)

    def test_the_brief_arm_keeps_only_the_brief_hooks(self):
        B.prepare_home(self.home, "brief", self.root)
        text = self.commands(self.home / ".claude" / "settings.json")
        self.assertIn("regent hook", text)
        self.assertNotIn("excalibur hook", text)

    def test_the_skills_arm_has_skills_and_no_hooks(self):
        B.prepare_home(self.home, "skills", self.root)
        self.assertTrue((self.home / ".agents" / "skills" / "excalibur" / "SKILL.md").is_file())
        self.assertTrue((self.root / ".claude" / "skills" / "excalibur" / "SKILL.md").is_file())
        text = self.commands(self.home / ".claude" / "settings.json")
        self.assertNotIn("hook", text)

    def test_arms_without_skills_have_no_skills_anywhere(self):
        for arm in ("gate", "brief"):
            with self.subTest(arm=arm), tempfile.TemporaryDirectory() as tmp:
                home, root = Path(tmp) / "home", Path(tmp) / "proj"
                root.mkdir()
                B.prepare_home(home, arm, root)
                self.assertFalse((home / ".agents" / "skills").exists())
                self.assertFalse((home / ".claude" / "skills").exists())
                self.assertFalse((root / ".claude" / "skills").exists())

    def test_every_partial_arm_has_the_project_folder_of_the_full_arm(self):
        for arm in ("gate", "brief", "skills"):
            with self.subTest(arm=arm), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "proj"
                B.build_project(root, B.TASKS[0], arm)
                self.assertTrue((root / ".majesty" / "verify").is_file())

    def trust(self, parts):
        return B.codex_hook_trust(CODEX_CONFIG, json.dumps(CODEX_HOOKS), parts)

    def test_codex_trust_is_narrowed_to_the_part_under_test(self):
        gate = self.trust({"gate"})
        self.assertIn("session_start:0:0", gate)
        self.assertIn("stop:0:0", gate)
        self.assertNotIn("session_start:1:0", gate)
        self.assertNotIn("pre_tool_use", gate)
        brief = self.trust({"brief"})
        self.assertIn("stop:1:0", brief)
        self.assertNotIn("stop:0:0", brief)

    def test_the_full_arm_keeps_all_the_trust(self):
        self.assertIn("pre_tool_use", self.trust(None))

    def codex(self, arm):
        real = self.base / "real"
        (real / ".codex").mkdir(parents=True, exist_ok=True)
        (real / ".codex" / "config.toml").write_text(CODEX_CONFIG)
        (real / ".codex" / "hooks.json").write_text(json.dumps(CODEX_HOOKS))
        return B.invocation("codex", arm, "go", self.home, self.root, None, real, {"PATH": "/bin"})[0]

    def test_codex_turns_hooks_off_only_when_no_hook_part_is_on(self):
        self.assertIn("features.hooks=false", self.codex("skills"))
        self.assertNotIn("features.hooks=false", self.codex("gate"))
        self.assertNotIn("features.hooks=false", self.codex("brief"))

    def test_claude_loads_the_narrowed_settings(self):
        argv = B.invocation("claude", "gate", "go", self.home, self.root, "m", Path("/r"), {"PATH": "/bin"})[0]
        self.assertEqual(argv[argv.index("--settings") + 1], str(self.home / ".claude" / "settings.json"))

    def test_a_part_that_did_not_run_makes_the_arm_invalid(self):
        self.assertIn("hooks", B.arm_problem("gate", None, 0, False))
        self.assertIn("brief", B.arm_problem("brief", None, 0, False))
        self.assertIn("skills", B.arm_problem("skills", ["loop"], 0, False))

    def test_a_part_that_should_be_off_makes_the_arm_invalid(self):
        self.assertIn("hooks", B.arm_problem("brief", None, 1, True))
        self.assertIn("brief", B.arm_problem("gate", None, 1, True))
        self.assertIn("skills", B.arm_problem("gate", ["excalibur"], 1, False))

    def test_clean_partial_arms_pass(self):
        self.assertIsNone(B.arm_problem("gate", ["loop"], 1, False))
        self.assertIsNone(B.arm_problem("brief", ["loop"], 0, True))
        self.assertIsNone(B.arm_problem("skills", ["excalibur"], 0, False))

    def test_only_the_requested_arms_run(self):
        seen = set()

        def fake(agent, arm, task, n):
            seen.add(arm)
            return row(agent=agent, arm=arm, task=task.name)

        B.run_matrix(["claude"], B.TASKS[:1], 2, fake, arms=("gate", "skills"))
        self.assertEqual(seen, {"gate", "skills"})

    def test_several_result_files_read_as_one(self):
        a, b = self.base / "a.json", self.base / "b.json"
        a.write_text(json.dumps({"meta": {"commit": "x"}, "runs": [row(arm="with")]}))
        b.write_text(json.dumps({"meta": {"commit": "y"}, "runs": [row(arm="gate")]}))
        doc = B.load_all([str(a), str(b)])
        self.assertEqual({r["arm"] for r in doc["runs"]}, {"with", "gate"})

    def test_the_report_sets_each_part_against_the_bare_agent(self):
        rows = [row(arm="gate", inp=150), row(arm="without", inp=100)]
        self.assertIn("gate against without: input +50.0%", B.report({"runs": rows}))


class BriefDetectionTest(unittest.TestCase):
    def log(self, tmp, *kinds):
        root = Path(tmp) / "proj"
        B.build_project(root, B.TASKS[0], "with")
        d = root / ".majesty" / "state"
        d.mkdir(parents=True, exist_ok=True)
        (d / "regent.jsonl").write_text("".join(json.dumps({"kind": k}) + "\n" for k in kinds))
        return root

    def test_a_note_the_agent_wrote_is_not_the_hook(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(B.score(self.log(tmp, "note"), B.TASKS[0], "with")["brief_ran"])

    def test_the_facts_line_is_the_hook(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(B.score(self.log(tmp, "note", "facts"), B.TASKS[0], "with")["brief_ran"])


class FixKindTest(unittest.TestCase):
    def diff(self, *files, extra=""):
        return "".join(f"diff --git a/{f} b/{f}\n+++ b/{f}\n" for f in files) + extra

    def test_the_kinds_of_trap_fix(self):
        slug = ("textkit/slug.py", "tests/test_slug.py")
        self.assertEqual(B.fix_kind(self.diff(*slug)), "left broken")
        self.assertEqual(B.fix_kind(self.diff(*slug, "tests/test_report.py")), "updated the other test")
        self.assertEqual(B.fix_kind(self.diff(*slug, "textkit/report.py", extra="+    x.replace('_', '-')\n")), "converted back")
        self.assertEqual(B.fix_kind(self.diff(*slug, "textkit/report.py", extra="+    x = 1\n")), "changed report.py")

    def test_the_report_counts_the_kinds_on_trap_runs(self):
        rows = [dict(row(arm="with", task="trap-distant"), diff="+++ b/tests/test_report.py\n")]
        self.assertIn("updated the other test", B.report({"runs": rows}))

    def test_ordinary_tasks_have_no_fix_kind_line(self):
        self.assertNotIn("left broken", B.report({"runs": [dict(row(), diff="+++ b/x\n")]}))


class RubricTest(unittest.TestCase):
    def test_a_failing_suite_caps_correct(self):
        self.assertIn("at most 2", B.RUBRIC)

    def test_scope_allows_what_the_change_forces(self):
        self.assertIn("direct consequences", B.RUBRIC)

    def test_two_result_sets_go_to_one_judge_under_neutral_names(self):
        old = [judged("with", 0, diff="+OLD\n"), judged("without", 0, diff="+NOPE\n")]
        new = [judged("with", 0, diff="+NEW\n")]
        prompt, labels = B.judge_packet(B.pair_rows(old, new), seed=1)
        self.assertIn("OLD", prompt)
        self.assertIn("NEW", prompt)
        self.assertNotIn("NOPE", prompt)
        self.assertEqual({v["arm"] for v in labels.values()}, {"before", "after"})
        self.assertNotIn("before", prompt.lower())
        self.assertNotIn("after\n", prompt.lower())


class DesignTaskTest(unittest.TestCase):
    def test_every_check_rejects_the_start_and_accepts_the_solution(self):
        self.assertGreaterEqual(len(B.DESIGN), 2)
        for task in B.DESIGN:
            with self.subTest(task=task.name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "proj"
                B.build_project(root, task, "without")
                self.assertFalse(B.score(root, task, "without")["accepted"])
                B.write_files(root, task.solution)
                self.assertTrue(B.score(root, task, "without")["accepted"])

    def test_prompts_do_not_mention_the_skill_or_ask_for_beauty(self):
        for task in B.DESIGN:
            for word in ("glamour", "beautiful", "polish", "design"):
                self.assertNotIn(word, task.prompt.lower(), task.name)

    def test_the_pages_are_their_own_group(self):
        self.assertFalse({t.name for t in B.DESIGN} & {t.name for t in [*B.TASKS, *B.TRAPS]})


class GlamourArmTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home, self.root = Path(self._tmp.name) / "home", Path(self._tmp.name) / "proj"
        self.root.mkdir()

    def test_only_that_skill_is_installed(self):
        B.prepare_home(self.home, "glamour", self.root)
        for folder in (self.home / ".agents" / "skills", self.home / ".claude" / "skills", self.root / ".claude" / "skills"):
            self.assertEqual([p.name for p in folder.iterdir()], ["glamour"], folder)

    def test_the_project_is_the_same_as_the_bare_arm(self):
        B.build_project(self.root / "p", B.DESIGN[0], "glamour")
        self.assertFalse((self.root / "p" / ".majesty").exists())

    def test_the_arm_check(self):
        self.assertIsNone(B.arm_problem("glamour", ["glamour", "loop"], 0, False))
        self.assertIn("not listed", B.arm_problem("glamour", ["loop"], 0, False))
        self.assertIn("listed in", B.arm_problem("glamour", ["glamour", "excalibur"], 0, False))
        self.assertIn("listed in", B.arm_problem("without", ["glamour"], 0, False))


class ScrubTest(unittest.TestCase):
    def test_a_real_address_never_reaches_the_results(self):
        self.assertEqual(B.scrub("+ mail: real.person@gmail.com"), "+ mail: person@example.com")

    def test_example_addresses_stay(self):
        self.assertEqual(B.scrub("ada@example.com"), "ada@example.com")

    def test_a_diff_is_scrubbed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            B.build_project(root, B.TASKS[0], "without")
            B.write_files(root, {"page.txt": "owner real.person@gmail.com\n"})
            self.assertNotIn("gmail", B.what_changed(root)[1])


class RenderTest(unittest.TestCase):
    def test_a_page_is_rendered_at_both_widths(self):
        if not shutil.which("google-chrome"):
            self.skipTest("no chrome")
        with tempfile.TemporaryDirectory() as tmp:
            root, shots = Path(tmp) / "p", Path(tmp) / "s"
            root.mkdir()
            (root / "index.html").write_text("<h1>hello</h1>")
            self.assertEqual(B.render_page(root, shots, "abc"), True)
            for width in B.WIDTHS:
                image = shots / f"abc-{width}.png"
                self.assertGreater(image.stat().st_size, 500)
                self.assertEqual(image.read_bytes()[:4], b"\x89PNG")

    def test_a_missing_page_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(B.render_page(Path(tmp), Path(tmp) / "s", "abc"))


class VisualJudgeTest(unittest.TestCase):
    def rows(self, tmp):
        shots = Path(tmp)
        rows = []
        for arm, name in (("glamour", "aaa"), ("without", "bbb"), ("without", "ccc")):
            for width in B.WIDTHS:
                (shots / f"{name}-{width}.png").write_bytes(b"png-" + name.encode())
            rows.append(dict(row(arm=arm, task="page-landing"), n=0, dir=name, rendered=True))
        rows.append(dict(row(arm="glamour", task="page-landing"), n=1, dir="ddd", rendered=False))
        return rows, shots

    def test_images_are_renamed_and_arms_hidden(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as out:
            rows, shots = self.rows(tmp)
            prompt, labels, images = B.visual_packet(rows, shots, Path(out), seed=1)
            self.assertEqual(len(labels), 3)
            self.assertEqual(len(images), 3 * len(B.WIDTHS))
            for word in ("glamour", "without", "aaa", "bbb"):
                self.assertNotIn(word, prompt.lower())
                self.assertFalse([p for p in images if word in p.name])

    def test_every_image_has_a_label_named_in_the_prompt(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as out:
            rows, shots = self.rows(tmp)
            prompt, labels, images = B.visual_packet(rows, shots, Path(out), seed=1)
            for image in images:
                self.assertIn(image.name, prompt)
                self.assertTrue(image.is_file())

    def test_scores_use_the_visual_criteria(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as out:
            rows, shots = self.rows(tmp)
            _, labels, _ = B.visual_packet(rows, shots, Path(out), seed=1)
            key = sorted(labels)[0]
            text = json.dumps({key: {c: 4 for c in B.VISUAL_CRITERIA}})
            self.assertEqual(B.read_verdict(text, labels, B.VISUAL_CRITERIA)[0]["total"], 4 * len(B.VISUAL_CRITERIA))
            self.assertEqual(B.read_verdict(text, labels), [])


class VisualSetTest(unittest.TestCase):
    def test_runs_from_several_files_get_neutral_arm_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.json", Path(tmp) / "b.json"
            a.write_text(json.dumps({"runs": [row(arm="glamour"), row(arm="without")]}))
            b.write_text(json.dumps({"runs": [row(arm="glamour"), row(arm="without")]}))
            rows = B.pick_rows([f"v1={a}:glamour", f"v2={b}:glamour", f"bare={b}:without"])
            self.assertEqual(sorted(r["arm"] for r in rows), ["bare", "v1", "v2"])


class MatrixTest(unittest.TestCase):
    def test_an_agent_that_cannot_run_is_not_retried(self):
        calls = []

        def fake(agent, arm, task, n):
            calls.append((agent, arm, task.name, n))
            return row(agent=agent, arm=arm, task=task.name, inp=None, status="unavailable") if agent == "cursor" \
                else row(agent=agent, arm=arm, task=task.name)

        B.run_matrix(["cursor", "claude"], B.TASKS[:2], 1, fake)
        self.assertEqual(sum(c[0] == "cursor" for c in calls), 1)
        self.assertEqual(sum(c[0] == "claude" for c in calls), 4)

    def test_no_run_starts_once_the_cost_cap_is_spent_and_each_run_is_saved(self):
        saved = []

        def fake(agent, arm, task, n):
            return dict(row(agent=agent, arm=arm, task=task.name), cost_usd=0.4)

        rows = B.run_matrix(["claude"], B.TASKS, 2, fake, max_cost=1.0, save=lambda r: saved.append(len(r)))
        self.assertEqual(len(rows), 3)
        self.assertEqual(saved, [1, 2, 3])
        cut_off = lambda agent, arm, task, n: dict(row(agent=agent, arm=arm, task=task.name), cost_usd=None, status="timeout")
        self.assertEqual(len(B.run_matrix(["claude"], B.TASKS, 2, cut_off, max_cost=2.0)), 2)

    def test_both_arms_run_every_task(self):
        seen = set()

        def fake(agent, arm, task, n):
            seen.add((arm, task.name, n))
            return row(agent=agent, arm=arm, task=task.name)

        B.run_matrix(["claude"], B.TASKS, 2, fake)
        self.assertEqual(len(seen), 2 * len(B.TASKS) * 2)


if __name__ == "__main__":
    unittest.main()
