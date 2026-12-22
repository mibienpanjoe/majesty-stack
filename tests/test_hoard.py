import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOARD = REPO / "scripts" / "hoard"


def write_jsonl(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def claude_tool(name, inp, ts="2026-11-05T10:00:00Z"):
    return {"type": "assistant", "timestamp": ts,
            "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}}


def claude_call(mid, tokens, content=(), ts="2026-11-05T10:00:00Z"):
    return {"type": "assistant", "timestamp": ts,
            "message": {"id": mid, "usage": {"input_tokens": tokens}, "content": list(content)}}


def codex_tokens(n, ts="2026-11-05T10:00:00Z"):
    return {"timestamp": ts, "type": "event_msg",
            "payload": {"type": "token_count", "info": {"last_token_usage": {"input_tokens": n}}}}


def codex_call(cmd, name="exec", ts="2026-11-05T10:00:00Z"):
    return {"timestamp": ts, "type": "response_item",
            "payload": {"type": "custom_tool_call", "name": name, "input": cmd}}


def gate_event(project, event, detail, agent="claude", ts="2026-11-05T10:00:00Z"):
    return {"ts": ts, "project": project, "agent": agent, "event": event, "detail": detail}


class HoardTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        h = self.home = Path(self._tmp.name)
        write_jsonl(h / ".claude/projects/p/s1.jsonl", [
            claude_tool("Skill", {"skill": "holy-oath"}),
            claude_tool("Read", {"file_path": str(h / ".claude/skills/no-false-verification/SKILL.md")}),
            claude_tool("Read", {"file_path": str(h / ".claude/skills/kings-word/SKILL.md")}, ts="2025-01-01T00:00:00Z"),
            {"type": "user", "timestamp": "2026-11-05T10:00:00Z",
             "message": {"content": "please read skills/kings-word/SKILL.md"}},
        ])
        write_jsonl(h / ".codex/sessions/2026/11/05/rollout-a.jsonl",
                    [codex_call(f"sed -n 1,20p {h}/.agents/skills/oracle/SKILL.md") for _ in range(12)]
                    + [codex_call("*** Update File: skills/spellbook/SKILL.md", name="apply_patch")])
        write_jsonl(h / ".cursor/projects/p/agent-transcripts/u/u.jsonl", [
            {"role": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Read", "input": {"path": str(h / ".agents/skills/oracle/SKILL.md")}}]}},
        ])
        idle = h / ".agents/skills/never-used"
        idle.mkdir(parents=True)
        (idle / "SKILL.md").write_text("x" * 400)

    def tearDown(self):
        self._tmp.cleanup()

    def hoard(self, *args):
        env = dict(os.environ, HOME=str(self.home))
        p = subprocess.run([sys.executable, str(HOARD), "--since", "2026-11-01", "--json", *args],
                           env=env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        return {r["skill"]: r for r in out["skills"]}, out

    def gate(self, *args):
        write_jsonl(self.home / ".local/share/majesty/gate-events.jsonl", [
            gate_event("/home/x/shop", "block", "stale: files changed"),
            gate_event("/home/x/shop", "waived", "no device"),
            gate_event("/home/x/shop", "waived", "no device", agent="codex"),
            gate_event("/home/x/blog", "gave-up", "failed: make exited 1", ts="2026-11-06T10:00:00Z"),
            gate_event("/home/x/blog", "ended-unverified", "stale: files changed", agent="cursor"),
            gate_event("/home/x/old", "block", "stale", ts="2025-01-01T00:00:00Z"),
            gate_event("/tmp/gate-proof/fail/proj", "block", "missing"),
            dict(gate_event("/home/x/shop", "run", "verified", agent="shell"), seconds=90),
            dict(gate_event("/home/x/shop", "run", "failed"), seconds=30),
            gate_event("/home/x/shop", "skip", "unchanged"),
        ])
        env = dict(os.environ, HOME=str(self.home))
        p = subprocess.run([sys.executable, str(HOARD), "--since", "2026-11-01", "--gate", *args],
                           env=env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def test_rules_reports_each_rules_record_and_the_overrides_that_stood(self):
        write_jsonl(self.home / ".local/share/majesty/gate-events.jsonl", [
            dict(gate_event("/home/x/shop", "block", "stale: files changed"), rule="excalibur.unverified", object="t1"),
            dict(gate_event("/home/x/shop", "waived", "no device"), rule="excalibur.unverified", object="t1"),
            dict(gate_event("/home/x/shop", "nudge", "ship"), rule="regent.ship"),
        ])
        env = dict(os.environ, HOME=str(self.home))
        p = subprocess.run([sys.executable, str(HOARD), "--since", "2026-11-01", "--rules"], env=env,
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertRegex(p.stdout, r"excalibur.unverified +blocks +1 +1 +0 +0 +1 +0 +0 +0%")
        self.assertRegex(p.stdout, r"regent.ship +nudges +1 +1 +1 ")
        self.assertIn("stood: excalibur.unverified in /home/x/shop, no device", p.stdout)

    def test_gate_counts_events_per_project(self):

        rows = {r["project"]: r for r in json.loads(self.gate("--json"))["projects"]}
        self.assertEqual((rows["/home/x/shop"]["block"], rows["/home/x/shop"]["waived"]), (1, 2))
        self.assertEqual(rows["/home/x/blog"]["gave_up"], 1)

    def test_gate_counts_runs_and_the_minutes_they_took(self):
        shop = {r["project"]: r for r in json.loads(self.gate("--json"))["projects"]}["/home/x/shop"]
        self.assertEqual((shop["runs"], shop["failed_runs"], shop["run_minutes"], shop["unchanged"]), (2, 1, 2.0, 1))
        self.assertNotIn("run:", self.gate())

    def test_gate_leaves_out_old_events_and_throwaway_projects(self):
        rows = {r["project"] for r in json.loads(self.gate("--json"))["projects"]}
        self.assertEqual(rows, {"/home/x/shop", "/home/x/blog"})

    def test_gate_lists_each_waiver_reason_because_each_is_a_bug_report(self):
        out = self.gate()
        self.assertIn("waived: no device (x2)", out)
        self.assertIn("gave up: failed: make exited 1", out)
        self.assertIn("ended unverified: stale: files changed", out)

    def test_gate_counts_sessions_that_ended_unverified(self):
        rows = {r["project"]: r for r in json.loads(self.gate("--json"))["projects"]}
        self.assertEqual((rows["/home/x/blog"]["ended_unverified"], rows["/home/x/blog"]["gave_up"]), (1, 1))

    def test_gate_filters_by_agent(self):
        rows = json.loads(self.gate("--json", "--agent", "codex"))["projects"]
        self.assertEqual([(r["project"], r["waived"], r["block"]) for r in rows], [("/home/x/shop", 1, 0)])

    def test_gate_with_no_log_says_so(self):
        env = dict(os.environ, HOME=str(self.home))
        p = subprocess.run([sys.executable, str(HOARD), "--gate"], env=env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("no gate events", p.stdout)

    def test_legacy_name_folds_into_new_name(self):
        rows, _ = self.hoard()
        self.assertEqual(rows["holy-oath"]["loads"], 2)
        self.assertNotIn("no-false-verification", rows)

    def test_gate_report_names_the_slowest_checks(self):
        write_jsonl(self.home / ".local/share/majesty/gate-events.jsonl", [
            dict(gate_event("/home/x/shop", "run", "verified"), seconds=300, checks={"test": 240, "lint": 20}),
            dict(gate_event("/home/x/shop", "run", "failed"), seconds=200, checks={"test": 160, "lint": 30}),
            dict(gate_event("/home/x/shop", "run", "verified"), seconds=50)])
        env = dict(os.environ, HOME=str(self.home))
        p = subprocess.run([sys.executable, str(HOARD), "--gate", "--since", "2026-11-01"], env=env,
                           capture_output=True, text=True)
        self.assertIn("slowest checks (median): test 200s, lint 25s", p.stdout)

    def test_loop_flag_and_session_counts(self):
        rows, _ = self.hoard("--loop", "10")
        self.assertEqual(rows["oracle"]["sessions"], 2)
        self.assertEqual(rows["oracle"]["loads"], 13)
        self.assertEqual(rows["oracle"]["max_per_session"], 12)
        self.assertTrue(rows["oracle"]["loop"])
        self.assertFalse(rows["holy-oath"]["loop"])

    def test_a_load_after_a_compaction_is_not_a_repeat(self):
        read = codex_call(f"cat {self.home}/.agents/skills/holy-oath/SKILL.md", ts="2026-11-06T10:00:00Z")
        compacted = {"timestamp": "2026-11-06T10:00:00Z", "type": "compacted", "payload": {}}
        write_jsonl(self.home / ".codex/sessions/2026/11/06/rollout-long.jsonl",
                    [e for _ in range(12) for e in (read, codex_tokens(1000, ts="2026-11-06T10:00:00Z"), compacted)]
                    + [read, read])
        rows, _ = self.hoard("--loop", "10", "--agent", "codex")
        self.assertEqual(rows["holy-oath"]["max_per_session"], 14)
        self.assertEqual(rows["holy-oath"]["again"], 1)  # only the last read found the text still there
        self.assertFalse(rows["holy-oath"]["loop"])
        self.assertEqual(rows["oracle"]["again"], 11)  # 12 reads with no compaction between them
        self.assertTrue(rows["oracle"]["loop"])
        self.assertEqual(rows["holy-oath"]["resident_share"],
                         round(rows["holy-oath"]["resident_tokens"] / 12000, 4))

    def test_edits_old_loads_and_plain_text_are_not_loads(self):
        rows, _ = self.hoard()
        self.assertNotIn("spellbook", rows)
        self.assertNotIn("kings-word", rows)

    def test_agent_filter(self):
        rows, out = self.hoard("--agent", "cursor")
        self.assertEqual(set(rows), {"oracle"})
        self.assertEqual(list(out["summary"]["agents"]), ["cursor"])
        self.assertEqual(out["summary"]["agents"]["cursor"]["sessions_loading_skills"], 1)

    def test_idle_lists_installed_skills_without_loads(self):
        _, out = self.hoard()
        self.assertIn("never-used", out["idle"])
        self.assertNotIn("oracle", out["idle"])

    def test_token_estimate_counts_partial_reads(self):
        rows, _ = self.hoard()
        data = (REPO / "skills/oracle/SKILL.md").read_bytes()
        share = min(1.0, 20 / data.count(b"\n"))
        # 12 Codex reads of lines 1-20, plus 1 whole-file read from Cursor
        self.assertEqual(rows["oracle"]["read_tokens"], round(len(data) * (12 * share + 1) / 4))
        self.assertFalse(rows["oracle"]["loop"])  # 12 < default threshold of 25

    def test_idle_folds_old_names(self):
        old = self.home / ".cursor/skills/golden-cohort-regression"
        old.mkdir(parents=True)
        (old / "SKILL.md").write_text("old copy of oracle")
        _, out = self.hoard()
        self.assertNotIn("golden-cohort-regression", out["idle"])
        self.assertNotIn("oracle", out["idle"])


    def test_resident_cost_counts_calls_until_compaction(self):
        h = self.home
        read = {"type": "tool_use", "name": "Read",
                "input": {"file_path": str(h / ".claude/skills/spellbook/SKILL.md")}}
        write_jsonl(h / ".claude/projects/p/s2.jsonl", [
            claude_call("m1", 100, [read]),
            claude_call("m1", 100),          # same message id: one call, not two
            claude_call("m2", 200),
            claude_call("m3", 300),
            {"type": "system", "subtype": "compact_boundary", "timestamp": "2026-11-05T11:00:00Z"},
            claude_call("m4", 400),          # after compaction: skill text is gone
        ])
        rows, out = self.hoard("--agent", "claude")
        size = (REPO / "skills/spellbook/SKILL.md").stat().st_size
        # the read happens in m1's response, so it rides along on m2 and m3
        self.assertEqual(rows["spellbook"]["resident_tokens"], round(size * 2 / 4))
        agent = out["summary"]["agents"]["claude"]
        self.assertEqual(agent["input_tokens"], 1000)
        self.assertEqual(agent["resident_tokens"], round(size * 2 / 4))

    def test_codex_resident_cost_uses_token_counts_and_compactions(self):
        h = self.home
        write_jsonl(h / ".codex/sessions/2026/11/06/rollout-b.jsonl", [
            codex_call(f"cat {h}/.agents/skills/journeys-end/SKILL.md"),
            codex_tokens(1000), codex_tokens(1000), codex_tokens(1000),
            {"timestamp": "2026-11-06T10:00:00Z", "type": "compacted", "payload": {}},
            codex_tokens(1000),
        ])
        rows, out = self.hoard("--agent", "codex")
        size = (REPO / "skills/journeys-end/SKILL.md").stat().st_size
        self.assertEqual(rows["journeys-end"]["resident_tokens"], round(size * 3 / 4))
        self.assertEqual(out["summary"]["agents"]["codex"]["input_tokens"], 4000)

    def test_idle_covers_synced_and_plugin_skills(self):
        h = self.home
        synced = h / ".claude/skills/synced/abc/pptx"
        synced.mkdir(parents=True)
        (synced / "SKILL.md").write_text("---\nname: pptx\n---\n")
        plugin = h / "plugin-cache/demo/skills/demo-skill"
        plugin.mkdir(parents=True)
        (plugin / "SKILL.md").write_text("x")
        (h / ".claude/plugins").mkdir(parents=True)
        (h / ".claude/plugins/installed_plugins.json").write_text(json.dumps(
            {"plugins": {"demo@m": [{"installPath": str(h / "plugin-cache/demo")}]}}))
        write_jsonl(h / ".claude/projects/p/s3.jsonl", [
            claude_tool("Skill", {"skill": "anthropic-skills:docx"})])
        _, out = self.hoard()
        self.assertIn("pptx", out["idle"])
        self.assertIn("demo-skill", out["idle"])

    def test_plugin_prefix_is_dropped(self):
        write_jsonl(self.home / ".claude/projects/p/s4.jsonl", [
            claude_tool("Skill", {"skill": "caveman:caveman-commit"})])
        rows, _ = self.hoard("--agent", "claude")
        self.assertIn("caveman-commit", rows)
        self.assertNotIn("caveman:caveman-commit", rows)


if __name__ == "__main__":
    unittest.main()
