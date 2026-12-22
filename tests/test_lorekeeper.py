import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LORE = REPO / "scripts" / "lorekeeper"


def write_jsonl(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def claude_user(text, entrypoint="cli", date="2026-10-01"):
    return {"type": "user", "entrypoint": entrypoint, "cwd": "/home/u/projects/shop", "timestamp": f"{date}T10:00:00Z",
            "message": {"content": text}}


def claude_agent(text, date="2026-10-01"):
    return {"type": "assistant", "timestamp": f"{date}T09:59:00Z", "message": {"content": [{"type": "text", "text": text}]}}


CLAIM = "The shortcut is fixed, try it again."


def codex_session(source, *texts, date="2026-10-02", agent_said=CLAIM):
    rows = [{"type": "session_meta", "payload": {"cwd": "/home/u/projects/api", "source": source}}]
    for t in texts:
        rows.append({"timestamp": f"{date}T09:59:00Z", "type": "event_msg", "payload": {"type": "agent_message", "message": agent_said}})
        rows.append({"timestamp": f"{date}T10:00:00Z", "type": "event_msg", "payload": {"type": "user_message", "message": t}})
        rows.append({"timestamp": f"{date}T10:00:00Z", "type": "response_item",
                     "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": t}]}})
    return rows


class LorekeeperTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        h = self.home = Path(self._tmp.name)
        write_jsonl(h / ".claude/projects/p/a.jsonl", [
            claude_agent(CLAIM),
            claude_user("there is still a persisting problem with the shortcut"),
            claude_user("never add a co-auth trail in commit messages"),
            claude_user("<command-name>/clear</command-name>"),
            claude_user("the export is not working when the title has an emoji"),  # a first bug report, not a false done
        ])
        write_jsonl(h / ".claude/projects/p/b.jsonl", [claude_agent(CLAIM), claude_user("you did nothing, nothing changed", entrypoint="sdk-cli")])
        write_jsonl(h / ".codex/sessions/2026/10/02/rollout-a.jsonl",
                    codex_session("cli", "I said you can merge it", "why did you commit that? not the videos"))
        write_jsonl(h / ".codex/sessions/2026/10/02/rollout-b.jsonl",
                    codex_session({"subagent": {"other": "guardian"}},
                                  "The following is the Codex agent history added since your last approval assessment. you did nothing"))
        write_jsonl(h / ".codex/sessions/2026/10/02/rollout-c.jsonl", codex_session("exec", "you did nothing"))
        for i in range(3):  # an eval run: the same prompt in 3 sessions on one day
            write_jsonl(h / f".claude/projects/p/eval{i}.jsonl",
                        [claude_user("I tested on my iphone, i did not see the new feature", date="2026-11-02")])
        write_jsonl(h / ".cursor/projects/shop/agent-transcripts/u/u.jsonl", [
            {"role": "user", "message": {"content": [{"type": "text", "text": "<timestamp>Nov 3</timestamp> i told you to finish the review"}]}}])

    def tearDown(self):
        self._tmp.cleanup()

    def mine(self, *args):
        p = subprocess.run([sys.executable, str(LORE), "mine", "--json", "--examples", "20", *args],
                           env=dict(os.environ, HOME=str(self.home)), capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        return out, {c["id"]: c for c in out["classes"]}

    def false_done(self, name, *rows):
        write_jsonl(self.home / f".claude/projects/p/{name}.jsonl", list(rows))
        return self.texts(self.mine()[1]["false-done"])

    def test_a_false_done_counts_only_after_the_agent_claimed_done(self):
        first, plan, still = "the export is still broken", "the import is still broken", "the search is still broken"
        self.assertNotIn(first, self.false_done("first", claude_user(first)))  # the first message of a session
        self.assertNotIn(plan, self.false_done("plan", claude_agent("Here is the plan. Which option do you prefer?"),
                                               claude_user(plan)))
        self.assertIn(still, self.false_done("claim", claude_agent("Tests pass and the search works now."), claude_user(still)))

    def test_a_claim_answers_only_the_next_message_and_french_and_cursor_count(self):
        later = "it is still slow on big files"
        self.assertNotIn(later, self.false_done("later", claude_agent(CLAIM), claude_user("thanks, commit it"),
                                                claude_user(later)))
        fr = "c'est toujours le meme probleme"
        self.assertIn(fr, self.false_done("fr", claude_agent("C'est corrigé, vous pouvez tester."), claude_user(fr)))
        write_jsonl(self.home / ".cursor/projects/shop/agent-transcripts/v/v.jsonl", [
            {"role": "assistant", "message": {"content": [{"type": "text", "text": "Done, reload the page."}]}},
            {"role": "user", "message": {"content": [{"type": "text", "text": "nothing changed on the page"}]}}])
        self.assertIn("nothing changed on the page", self.texts(self.mine()[1]["false-done"]))

    def test_the_agents_words_are_never_printed(self):
        secret = "The password is hunter2, it is fixed, try it."
        self.false_done("secret", claude_agent(secret), claude_user("it is still broken"))
        for args in (["mine", "--json", "--examples", "20"], ["mine"]):
            p = subprocess.run([sys.executable, str(LORE), *args], env=dict(os.environ, HOME=str(self.home)),
                               capture_output=True, text=True)
            self.assertNotIn("hunter2", p.stdout)

    def discover(self, answer, *args, sessions=("d1", "d2", "d3")):
        """Three sessions with the same new complaint, and a fake model that gives `answer` and keeps the prompt."""
        for i, name in enumerate(sessions):
            write_jsonl(self.home / f".claude/projects/p/{name}.jsonl", [
                claude_agent("I renamed the helper and reformatted the file."),
                claude_user(f"you reformatted file {i} again, leave the formatting alone"),
                claude_agent("The password is hunter2."),
                claude_user(f"add a csv export to report page {i} please")])
        fake = self.home / "model"
        fake.write_text(f'#!/bin/sh\ncat > "$HOME/prompt.txt"\ncat <<\'EOF\'\n{answer}\nEOF\n')
        fake.chmod(0o755)
        p = subprocess.run([sys.executable, str(LORE), "discover", "--since", "2026-01-01", *args],
                           env=dict(os.environ, HOME=str(self.home), MAJESTY_MODEL_CMD=str(fake)),
                           capture_output=True, text=True)
        prompt = self.home / "prompt.txt"
        return p.returncode, p.stdout, prompt.read_text() if prompt.exists() else ""

    def numbers(self, prompt, word):
        return [int(n) for n in re.findall(rf"^(\d+)\. .*{word}", prompt, re.M)]

    def test_discover_sends_only_unmatched_answers_to_the_agent_and_never_the_agents_words(self):
        code, out, prompt = self.discover('{"classes": []}')
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.numbers(prompt, "reformatted file")), 3)
        self.assertNotIn("persisting problem", prompt)   # a class already catches it
        self.assertNotIn("hunter2", prompt)
        self.assertIn("Claimed done, but nothing changed for the user", prompt)  # the classes it must not repeat
        self.assertIn("0 new class(es) hold up", out)

    def test_discover_counts_from_the_messages_and_gives_an_entry_for_the_rules(self):
        _, _, prompt = self.discover('{"classes": []}')
        cited = self.numbers(prompt, "reformatted file")
        answer = json.dumps({"classes": [{"id": "Unasked Reformat", "title": "Reformatted code nobody asked to touch",
                                          "messages": cited + [9999], "patterns": ["leave the formatting alone", "(broken"]}]})
        code, out, _ = self.discover(answer, "--json")
        self.assertEqual(code, 0, out)
        c = json.loads(out)["classes"][0]
        self.assertEqual((c["id"], c["messages"], c["sessions"]), ("unasked-reformat", 3, 3))
        self.assertEqual(c["patterns"], ["leave the formatting alone"])  # the one that does not compile is left out
        self.assertEqual((c["pattern_finds_cited"], c["pattern_hits"]), (3, 3))
        self.assertEqual(c["rule"]["enforced_by"][0]["layer"], "prose")
        self.assertNotIn("unasked-reformat", (REPO / "lore" / "rules.json").read_text())

    def test_discover_drops_what_does_not_come_back_or_is_already_a_class(self):
        _, _, prompt = self.discover('{"classes": []}')
        one = self.numbers(prompt, "reformatted file")[:1]
        answer = json.dumps({"classes": [{"id": "one-remark", "title": "t", "messages": one * 5, "patterns": []},
                                         {"id": "false-done", "title": "t", "messages": [1, 2, 3], "patterns": []}]})
        code, out, _ = self.discover(answer)
        self.assertIn("0 new class(es) hold up, 2 dropped", out)
        self.assertIn("dropped false-done: already a class", out)

    def test_discover_dry_run_calls_nothing_and_a_bad_answer_is_an_error_not_a_result(self):
        code, out, prompt = self.discover("{}", "--dry-run")
        self.assertEqual((code, prompt), (0, ""))
        self.assertIn("Nothing sent", out)
        code, out, _ = self.discover("Sure! Here are some thoughts.")
        self.assertEqual(code, 1)
        self.assertIn("no result", out)

    def test_the_classes_found_by_discover_count_corrections_and_not_plain_requests(self):
        said = {"had-access-already": ("but gh is authenticated", "commit and push, gh is authenticated"),
                "needless-text": ("there are unnecessary little explanation texts all over", "add a short explanation under the title"),
                "ui-not-looked-at": ("have you looked at it visually ?", "check it on mobile too and fix what looks off")}
        rows = [claude_agent("Here is the result.")]
        for correction, request in said.values():
            rows += [claude_user(correction), claude_agent("Noted."), claude_user(request), claude_agent("Noted.")]
        write_jsonl(self.home / ".claude/projects/p/found.jsonl", rows)
        classes = self.mine()[1]
        for cid, (correction, request) in said.items():
            self.assertEqual(classes[cid]["strongest"], "prose" if cid == "had-access-already" else "hook")
            self.assertIn(correction, self.texts(classes[cid]))
            self.assertNotIn(request, self.texts(classes[cid]))

    def watch(self, today="2026-11-05"):
        p = subprocess.run([sys.executable, str(LORE), "watch", "--today", today],
                           env=dict(os.environ, HOME=str(self.home)), capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout, json.loads((self.home / ".local/share/majesty/watch.json").read_text())

    def test_watch_is_silent_until_a_prose_only_class_comes_back_in_two_sessions(self):
        out, found = self.watch()
        self.assertIn("nothing crossed a threshold", out)
        self.assertEqual((found["lessons"], found["gates"]), ([], []))
        for name in ("w1", "w2"):
            write_jsonl(self.home / f".claude/projects/p/{name}.jsonl",
                        [claude_user("but aws is already logged in", date="2026-11-01")])
        out, found = self.watch()
        self.assertEqual(found["lessons"], ["had-access-already 2 corrections in 2 sessions"])
        self.assertIn("lorekeeper: had-access-already 2 corrections in 2 sessions", out)

    def test_watch_forgets_corrections_older_than_its_window_and_classes_a_check_holds(self):
        for name in ("w1", "w2"):
            write_jsonl(self.home / f".claude/projects/p/{name}.jsonl", [
                claude_user("but aws is already logged in", date="2026-08-01"),
                claude_user("never add a co-auth trail in commit messages", date="2026-11-01")])
        self.assertEqual(self.watch()[1]["lessons"], [])

    def test_watch_names_a_project_whose_gate_took_too_long_this_week(self):
        def run(project, seconds, ts="2026-11-03T10:00:00Z"):
            return {"ts": ts, "project": project, "agent": "claude", "event": "run", "detail": "verified", "seconds": seconds}
        write_jsonl(self.home / ".local/share/majesty/gate-events.jsonl", [
            run("/home/u/editor", 1200), run("/home/u/editor", 900), run("/home/u/quick", 60),
            run("/home/u/old", 9000, ts="2026-10-01T10:00:00Z"), run("/tmp/proof/x", 9000)])
        self.assertEqual(self.watch()[1]["gates"], ["editor gate 35 min over 2 runs"])

    def test_alike_waivers_no_exception_covers_make_a_proposal(self):
        # Two screens waived because they sit behind sign-in or only exist on staging.
        def ev(event, detail, project="/home/u/webapp", ts="2026-12-01T10:00:00Z", **extra):
            return dict({"ts": ts, "project": project, "agent": "claude", "event": event, "detail": detail}, **extra)
        write_jsonl(self.home / ".local/share/majesty/gate-events.jsonl", [
            ev("block", "screen not looked at", rule="excalibur.screen"),
            ev("waived", "screen not looked at: the editor sits behind sign-in", rule="excalibur.screen"),
            ev("waived", "screen not looked at: to be checked on staging after deploy", ts="2026-12-05T10:00:00Z"),
            ev("waived", "lint fails only in develop's own file", project="/home/u/backend"),
            ev("waived", "lint fails only in develop's own file, again", project="/home/u/backend"),
            ev("waived", "the moon is in the wrong phase"),
            ev("gave-up", "stale: files changed after the last run"),
            ev("gave-up", "stale: files changed after the last run"),
            ev("waived", "behind sign-in", project="/tmp/proof/x"),
            ev("waived", "behind sign-in", ts="2026-10-01T10:00:00Z")])
        rows = {(w["id"], w["rule"]): w for w in self.mine("--since", "2026-11-01")[0]["waivers"]}
        reach = rows[("cannot-reach", "excalibur.screen")]
        self.assertEqual((reach["count"], reach["propose"], reach["projects"]), (2, True, ["webapp"]))
        inherited = rows[("inherited", "excalibur.unverified")]
        self.assertEqual((inherited["count"], inherited["propose"]), (2, False))  # a typed exception covers it now
        self.assertFalse(rows[("unclassified", "excalibur.unverified")]["propose"])  # one alone is a remark
        self.assertFalse(rows[("gave-up", "excalibur.unverified")]["propose"])  # no reason to type
        p = subprocess.run([sys.executable, str(LORE), "mine", "--since", "2026-11-01"],
                           env=dict(os.environ, HOME=str(self.home)), capture_output=True, text=True)
        self.assertIn("cannot-reach   excalibur.screen", p.stdout)
        self.assertIn("<- propose a typed exception or a narrower trigger", p.stdout)
        self.assertIn('"screen not looked at: to be checked on staging after deploy"', p.stdout)

    def test_each_waiver_class_names_an_exception_the_registry_holds(self):
        sys.path.insert(0, str(LORE.parent))
        import decree as D
        held = {f"{r.id}/{e.name}" for r in D.RULES for e in r.exceptions}
        for c in json.loads((LORE.parent.parent / "lore" / "waivers.json").read_text())["classes"]:
            if c["covered_by"]:
                self.assertIn(c["covered_by"], held, c["id"])

    def texts(self, cls):
        return [e["text"] for e in cls["examples"]]

    def test_only_the_users_own_typed_messages_count(self):
        out, classes = self.mine()
        all_text = " ".join(e["text"] for c in classes.values() for e in c["examples"])
        self.assertNotIn("approval assessment", all_text)
        self.assertNotIn("/clear", all_text)
        self.assertEqual(classes["false-done"]["corrections"], 1)  # sdk-cli, exec and guardian sessions are ignored

    def test_being_asked_to_fix_listed_gaps_counts_as_stopping_early(self):
        rules = json.loads((REPO / "lore" / "rules.json").read_text())["classes"]
        patterns = next(c["patterns"] for c in rules if c["id"] == "stopped-early")
        hits = lambda text: any(re.search(p, text, re.I) for p in patterns)
        self.assertTrue(hits("I kept asking to fix gaps identified that you mentioned"))
        self.assertTrue(hits("then fix the limits that could be"))
        self.assertTrue(hits("the gaps you found should be gone"))
        self.assertFalse(hits("fix the rate limit on the login route"))

    def test_a_ci_cause_named_without_the_log_counts_only_after_the_agent_spoke_of_a_failing_check(self):
        # The agent said a re-run would fix it, the user asked back.
        write_jsonl(self.home / ".claude/projects/p/ci1.jsonl", [
            claude_user("where does my PR stand"),
            claude_agent("One check fails, Code review (advisory). Re-running the job fixes it."),
            claude_user("advisory check ?")])
        write_jsonl(self.home / ".claude/projects/p/ci2.jsonl", [
            claude_user("advisory check ?"),  # first message of a session, nothing claimed before it
            claude_agent("Here is the plan for the search slice."),
            claude_user("did you read the ci logs")])  # the agent spoke of no check just before
        _, classes = self.mine()
        self.assertEqual(self.texts(classes["ci-cause-unread"]), ["advisory check ?"])

    def test_a_finished_slice_left_uncommitted_and_a_skipped_tracker_rule_count(self):
        # Words users type when a slice is left uncommitted.
        rules = {c["id"]: c["patterns"] for c in json.loads((REPO / "lore" / "rules.json").read_text())["classes"]}
        hits = lambda cls, text: any(re.search(p, text, re.I) for p in rules[cls])
        self.assertTrue(hits("stopped-early", "why are the new files uncommitted? is that normal?"))
        self.assertTrue(hits("stopped-early", "so do that commit and open the pr"))
        self.assertTrue(hits("stopped-early", "we can commit it now and push, or is something missing"))
        self.assertFalse(hits("stopped-early", "commit the migration first, then the handler"))
        self.assertTrue(hits("team-process", "i thought it was said to check them in the repo docs?"))
        self.assertTrue(hits("team-process", "do you check done on the todo as you implement?"))
        self.assertFalse(hits("team-process", "check the docs for the API shape"))

    def test_being_told_one_case_hides_others_counts_as_a_narrow_fix(self):
        # Words users type when one case hides others.
        rules = {c["id"]: c["patterns"] for c in json.loads((REPO / "lore" / "rules.json").read_text())["classes"]}
        hits = lambda text: any(re.search(p, text, re.I) for p in rules["narrow-fix"])
        self.assertTrue(hits("think wider, one pattern found could hide several other cases"))
        self.assertTrue(hits("test widely to detect other cases like that and fix them"))
        self.assertTrue(hits("il y a sans doute d'autres cas semblables ailleurs"))
        self.assertFalse(hits("a supervisor will inspect it before and merge it himself in most cases"))
        self.assertFalse(hits("add a test case for the empty cart"))

    def test_classes_match_the_users_words(self):
        _, classes = self.mine()
        self.assertEqual(self.texts(classes["false-done"]), ["there is still a persisting problem with the shortcut"])
        self.assertIn("I said you can merge it", self.texts(classes["stopped-early"]))
        self.assertIn("i told you to finish the review", self.texts(classes["stopped-early"]))
        self.assertIn("why did you commit that? not the videos", self.texts(classes["unwanted-action"]))

    def test_codex_event_and_message_copies_count_once(self):
        _, classes = self.mine()
        self.assertEqual(self.texts(classes["stopped-early"]).count("I said you can merge it"), 1)

    def test_repeated_eval_prompt_counts_once(self):
        _, classes = self.mine()
        self.assertEqual(classes["wrong-surface"]["corrections"], 1)

    def test_attribution_suppresses_unwanted_action(self):
        _, classes = self.mine()
        self.assertEqual(classes["attribution"]["corrections"], 1)
        self.assertNotIn("never add a co-auth trail in commit messages", self.texts(classes["unwanted-action"]))

    def test_compare_splits_before_and_after(self):
        _, classes = self.mine("--compare", "2026-10-02")
        self.assertEqual((classes["stopped-early"]["before"], classes["stopped-early"]["after"]), (0, 2))
        self.assertEqual((classes["false-done"]["before"], classes["false-done"]["after"]), (1, 0))

    def test_since_and_project_filters(self):
        _, classes = self.mine("--project", "api")
        self.assertEqual(classes["false-done"]["corrections"], 0)
        self.assertEqual(classes["stopped-early"]["corrections"], 1)


if __name__ == "__main__":
    unittest.main()
