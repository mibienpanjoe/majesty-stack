import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HERALDRY = REPO / "scripts" / "heraldry"

MESSAGE = """fix: keep the invoked pane

Body line.

Co-authored-by: Ada Lovelace <ada@example.com>
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Co-authored-by: Cursor Agent <cursoragent@cursor.com>
Claude-Session: https://claude.ai/code/abc
"""
CONTRIBUTING = """# Contribuer

5. Commit atomique au format `<type>: <description courte>`.
6. Pousser quand la tranche est utilisable.

Types usuels : `docs`, `feat`, `fix`, `test`, `refactor`, `chore`.
"""
PR_BODY = "## Why\n\nIt was broken.\n\n\U0001F916 Generated with [Claude Code](https://claude.com/claude-code)\n"


class HeraldryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self._home = tempfile.TemporaryDirectory()  # refusals write the gate log, which must never be the user's
        self.env = dict(os.environ, HOME=self._home.name)

    def tearDown(self):
        self._tmp.cleanup()
        self._home.cleanup()

    def gate_log(self) -> list:
        f = Path(self._home.name) / ".local" / "share" / "majesty" / "gate-events.jsonl"
        return [json.loads(line) for line in f.read_text().splitlines()] if f.is_file() else []

    def her(self, *args, stdin=None, cwd=None):
        p = subprocess.run([sys.executable, str(HERALDRY), *args], input=stdin, cwd=cwd or self.dir,
                           capture_output=True, text=True, env=self.env)
        return p.returncode, p.stdout

    def hook(self, agent, command):
        if agent == "cursor":
            payload = {"command": command, "cwd": str(self.dir)}
        elif agent == "antigravity":
            payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": command}}, "cwd": str(self.dir)}
        else:
            payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.dir)}
        code, out = self.her("hook", agent, "pre-tool", stdin=json.dumps(payload))
        self.assertEqual(code, 0)
        return json.loads(out) if out.strip() else None

    def planning_project(self):
        (self.dir / "tasks").mkdir()
        (self.dir / "tasks" / "todo.md").write_text("# T\n\n- [ ] T3: Export.\n- [ ] Q30: Import.\n")
        subprocess.run(["git", "init", "-q"], cwd=self.dir, check=True)

    def denied(self, command, agent="claude"):
        out = self.hook(agent, command)
        if not out:
            return ""
        if agent == "claude":
            return out["hookSpecificOutput"]["permissionDecisionReason"]
        return out.get("reason") or out.get("agent_message") or ""

    def test_only_the_commit_or_pr_command_is_read_not_the_commands_chained_around_it(self):
        # `convert ... && git commit -qm "docs: logo" && squire review --request "...generated with
        # Cursor"` was refused, since the whole line was read as the commit message.
        ai = "Generated with Claude Code"
        for command in (f'convert a b && git add -A && git commit -qm "docs: logo" && echo "{ai.lower()}"',
                        f"sed -i 's/x/{ai}/' f; git commit -m 'plain'",
                        f"git commit -m 'plain' | tee log && echo '{ai}'"):
            self.assertEqual(self.denied(command), "", command)
        for command in (f'git commit -m "$(cat <<\'EOF\'\nfix "x"; ok && y\n\n{ai}\nEOF\n)" && echo done',
                        f'git commit -m "a; {ai}"',
                        f'echo start && git commit -m "a && b | c\n\n{ai}"',
                        f"gh pr create --title t --body-file - <<'EOF'\nbody | pipe; x\n{ai}\nEOF",
                        f"git commit -F - <<EOF\nfix\n{ai}"):  # a heredoc with no end keeps the rest of the line
            self.assertIn("AI attribution", self.denied(command), command)

    def test_a_user_who_allows_attribution_keeps_it(self):
        # exception: heraldry.attribution/allowed
        # exception: heraldry.strip/allowed
        command = 'git commit -m "fix: x\n\nCo-Authored-By: Claude <noreply@anthropic.com>"'
        msg = self.dir / "MSG"
        msg.write_text(MESSAGE)
        prefs = Path(self._home.name) / ".majesty" / "preferences.json"
        prefs.parent.mkdir()
        for text in ("{broken", "[]", '{"attribution": "refuse"}'):  # anything but "allow" keeps the rule
            prefs.write_text(text)
            self.assertIn("AI attribution", self.denied(command), text)
        prefs.write_text('{"attribution": "allow"}')
        self.assertEqual(self.denied(command), "")
        self.her("strip", str(msg))
        self.assertEqual(msg.read_text(), MESSAGE)
        self.planning_project()
        self.assertIn("planning ID", self.denied('git commit -m "T3: add export"'))

    def test_cursor_cli_with_an_empty_cwd_reads_the_workspace_root(self):
        # cursor-agent sent cwd "" and `git commit -m "fix: Q30 ..."` went through.
        self.planning_project()
        payload = {"command": 'git commit -m "fix: Q30 close alias links"', "cwd": "",
                   "workspace_roots": [str(self.dir)]}
        code, out = self.her("hook", "cursor", "pre-tool", stdin=json.dumps(payload), cwd=tempfile.gettempdir())
        self.assertEqual(json.loads(out).get("permission"), "deny")
        self.assertIn("planning ID (Q30)", out)

    def test_planning_ids_are_refused_in_commits_and_prs(self):
        # rule: heraldry.planning-id
        self.planning_project()
        for command in ('git commit -m "T3: add export"', 'git commit -am "finish Q30"',
                        'git commit -m "add export" -m "closes T3"', 'git commit --message="T3 done"',
                        'git commit -m "implement FR-031"', 'git commit -m "record DEC-07"',
                        'gh pr create --title "T3 export" --body "x"', 'gh pr create --title "x" --body "see T3"',
                        'git -C . commit -m "T3"',
                        """git commit -m "$(cat <<'EOF'\nadd export for T3\nEOF\n)\""""):
            self.assertIn("planning ID", self.denied(command), command)

    def test_planning_ids_are_refused_in_a_pr_body_file(self):
        self.planning_project()
        (self.dir / "body.md").write_text("Finishes T3.\n")
        self.assertIn("planning ID", self.denied('gh pr create --title "x" --body-file body.md'))

    def test_new_branches_named_after_planning_ids_are_refused(self):
        self.planning_project()
        for command in ("git checkout -b t3-export", "git switch -c feature/q30", "git branch m13-work",
                        "git branch -m old m13-work", "git checkout -b fr-031-reply", 'gh pr create --title "x" --head m9-work'):
            self.assertIn("branch name", self.denied(command), command)

    def test_clear_names_and_messages_pass(self):
        self.planning_project()
        for command in ('git commit -m "add csv export"', "git checkout -b add-csv-export", "git branch -d m13-old",
                        "git branch -m m13-old add-csv-export", 'git add tasks/T3.md && git commit -m "add export"',
                        'git commit -m "store files on S3 over HTTP2"', 'git log --grep "T3"', "git checkout m13-old",
                        'grep -m 1 "T3" tasks/todo.md', "docker build -t T3 .",
                        'git commit -m "use the t3 instance type"'):
            self.assertEqual(self.denied(command), "", command)

    def test_no_task_list_is_needed_to_refuse_the_usual_shapes(self):
        for command in ('git commit -m "T3 export"', 'git commit -m "finish M13"', 'git commit -m "wrap up milestone 13"',
                        'git commit -m "Q30: add import"', 'git commit -m "[AB-12]: add import"',
                        'git commit -m "implement FR-031"', "git checkout -b t3-export", "git checkout -b m13-work"):
            self.assertIn("planning ID", self.denied(command), command)

    def test_technical_names_are_not_planning_ids(self):
        for command in ('git commit -m "S3: retry uploads"', 'git commit -m "H2: use the new driver"',
                        'git commit -m "add HTTP2 and EC2 support"', 'git commit -m "use the T-shirt size"',
                        "git checkout -b s3-retries", "git checkout -b v2-api", 'git commit -m "fix(api): retry"'):
            self.assertEqual(self.denied(command), "", command)

    def test_repository_names_paths_and_other_commands_are_not_planning_ids(self):
        # A commit chained with `gh issue comment --body "... --repo octo/T6-ParcelDesk ..."`
        # was refused for T6, which only named the repository, in a comment git does not publish.
        self.planning_project()
        for command in ('git commit -qam "ci: check the key" && gh issue comment 35 --body "see T3 and finish Q30"',
                        'git commit -m "x"; gh issue comment 35 --body "T3"',
                        'git commit -m "deploy octo/T6-ParcelDesk from main"',
                        'gh pr create --title "x" --body "see github.com/octo/T6-ParcelDesk"',
                        'git commit -m "move docs/T3.md into the guide"',
                        "python3 - <<'EOF'\nt = 'git commit -m \"closes T3\"'\nEOF\ngit commit -qam \"keep lists refused\""):
            self.assertEqual(self.denied(command), "", command)
        for command in ('gh issue comment 35 --body "ok" && git commit -m "T3 done"',
                        'GIT_EDITOR=true git commit -m "closes T3"', 'git commit -m "T3/T4 export"',
                        'git commit -m "T3-export"', 'git commit -m "T3-Export the CSV"',
                        'git commit -m "T3/T4-export"', 'git add -A\ngit commit -m "closes T3"',
                        'cd .\ngit commit -m "closes T3"', 'env GIT_EDITOR=true git commit -m "closes T3"',
                        'time git commit -m "closes T3"', 'git commit -m "feat(export/T3): csv"',
                        'git commit -m "fix: done w/T3"', 'git commit -m "closes T3/T4/T5"', 'if true; then git commit -m "closes T3"; fi',
                        'gh -R "owner/repo" pr create --title "closes T3"',
                        'git --git-dir="../wt/.git" commit -m "closes T3"', 'git commit -m "feat: T3-GitHub login"'):
            self.assertIn("planning ID", self.denied(command), command)

    def test_attribution_inside_bash_c_is_still_refused(self):
        self.assertIn("AI attribution", self.denied(
            "bash -c 'git commit -m \"fix: x\n\nCo-Authored-By: Claude <noreply@anthropic.com>\"'"))

    def test_finished_tasks_in_the_archive_are_still_planning_ids(self):
        self.planning_project()
        (self.dir / "tasks" / "done.md").write_text("# Done\n\n- [x] Q12: Old work.\n## ZX9 Older\n"
                                                     "#### Task QW30: Archived by section — done\n")
        for tid in ("Q12", "ZX9", "QW30"):
            self.assertIn("planning ID", self.denied(f'git commit -m "follow up on {tid}"'))

    def test_words_inside_a_script_or_quotes_are_not_commands(self):
        for command in ("python3 - <<'EOF'\nprint('git checkout -b m13-work')\nEOF",
                        'echo "git checkout -b t3-export"', "grep 'git branch m13-work' notes.txt",
                        "cat <<EOF > notes\ngit commit -m 'T3'\nEOF"):
            self.assertEqual(self.denied(command), "", command)
        self.assertIn("branch name", self.denied("python3 - <<'EOF'\nx\nEOF\ngit checkout -b m13-work"))

    def test_every_agent_gets_the_refusal(self):
        self.planning_project()
        for agent in ("codex", "cursor"):
            self.assertIn("planning ID", self.denied('git commit -m "T3"', agent), agent)

    def test_strip_removes_ai_attribution_and_keeps_humans(self):
        f = self.dir / "msg"
        f.write_text(MESSAGE)
        self.her("strip", str(f))
        text = f.read_text()
        self.assertIn("Ada Lovelace", text)
        self.assertIn("Body line.", text)
        for gone in ["Claude Opus", "cursoragent", "Claude-Session"]:
            self.assertNotIn(gone, text)

    def test_check(self):
        self.assertEqual(self.her("check", stdin=PR_BODY)[0], 1)
        self.assertEqual(self.her("check", stdin="## Why\n\nMade with care.\n")[0], 0)

    def test_claude_hook_denies_pr_with_footer_in_body_file(self):
        # rule: heraldry.attribution
        (self.dir / "body.md").write_text(PR_BODY)
        out = self.hook("claude", "gh pr create --title t --body-file body.md")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("Generated with", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_codex_hook_blocks_commit_with_trailer_in_heredoc(self):
        cmd = "git commit -m \"$(cat <<'EOF'\nfix: x\n\nCo-Authored-By: Claude <noreply@anthropic.com>\nEOF\n)\""
        self.assertEqual(self.hook("codex", cmd)["decision"], "block")

    def test_cursor_hook_denies_and_stays_neutral_when_clean(self):
        out = self.hook("cursor", 'gh pr edit 3 --body "Done.\\n\\nCo-authored-by: Cursor <cursoragent@cursor.com>"')
        self.assertEqual(out["permission"], "deny")
        self.assertEqual(self.hook("cursor", "gh pr create --title t --body Done."), {})

    def test_antigravity_hook_denies_and_stays_neutral_when_clean(self):
        out = self.hook("antigravity", 'gh pr edit 3 --body "Done.\\n\\nCo-authored-by: Claude <noreply@anthropic.com>"')
        self.assertEqual(out["decision"], "deny")
        self.assertIn("AI attribution", out["reason"])
        self.assertEqual(self.gate_log()[-1]["agent"], "antigravity")
        self.assertEqual(self.hook("antigravity", "gh pr create --title t --body Done."), {})
        self.planning_project()
        payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": 'git commit -m "fix: Q30 close"'}},
                   "cwd": "", "workspacePaths": [str(self.dir)]}
        code, raw = self.her("hook", "antigravity", "pre-tool", stdin=json.dumps(payload), cwd=tempfile.gettempdir())
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(raw)["decision"], "deny")
        self.assertIn("planning ID (Q30)", raw)

    def test_git_and_gh_global_options_do_not_hide_the_subcommand(self):
        trailer = "\\n\\nCo-Authored-By: Claude <noreply@anthropic.com>"
        for cmd in [f'git -c user.email=t@t -c user.name=t commit -m "x{trailer}"',
                    f'git -C /tmp/repo commit -m "x{trailer}"',
                    f'git --no-pager commit -m "x{trailer}"']:
            self.assertEqual(self.hook("codex", cmd)["decision"], "block", cmd)
        out = self.hook("claude", f'gh -R owner/repo pr create --title t --body "Done.{trailer}"')
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_clean_and_unrelated_commands_pass(self):
        self.assertIsNone(self.hook("claude", 'git commit -m "fix: cursor position on resize"'))
        self.assertIsNone(self.hook("claude", "echo Co-Authored-By: Claude"))
        self.assertIsNone(self.hook("codex", "ls -la"))

    def test_git_hook_strips_a_real_commit(self):
        # rule: heraldry.strip
        repo = self.dir / "r"
        repo.mkdir()
        for c in (["init", "-q", "-b", "main"], ["config", "user.email", "t@e.com"], ["config", "user.name", "t"]):
            subprocess.run(["git", *c], cwd=repo, check=True)
        code, out = self.her("git-hook", cwd=repo)
        self.assertEqual(code, 0, out)
        (repo / "a.txt").write_text("x")
        env = dict(self.env, PATH=f"{REPO / 'scripts'}:{os.environ['PATH']}")
        subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", MESSAGE], cwd=repo, check=True, env=env)
        log = subprocess.run(["git", "log", "-1", "--format=%B"], cwd=repo, capture_output=True, text=True).stdout
        self.assertEqual([e["rule"] for e in self.gate_log()], ["heraldry.strip"])
        self.assertIn("Ada Lovelace", log)
        self.assertNotIn("anthropic", log)
        self.assertNotIn("cursoragent", log)

    def test_each_refusal_is_logged_with_its_own_rule(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("heraldry_mod", str(HERALDRY))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("heraldry_mod", loader))
        loader.exec_module(mod)
        filled = {"what": "commit message", "line": "x", "found": "T3", "subject": "wip", "source": "CONTRIBUTING.md",
                  "shape": "`<type>: <description>`", "branch": "main"}
        for rule, template in (("heraldry.attribution", mod.REASON), ("heraldry.planning-id", mod.ID_REASON),
                               ("heraldry.commit-format", mod.COMMIT_REASON), ("heraldry.draft", mod.DRAFT_REASON),
                               ("heraldry.default-branch", mod.DEFAULT_REASON), ("heraldry.review", mod.REVIEW_REASON)):
            self.assertEqual(mod.rule_of(template.format(**filled)), rule)
        self.planning_project()
        self.denied('git commit -m "T3: export"')
        self.assertEqual([e["rule"] for e in self.gate_log()], ["heraldry.planning-id"])

    def test_git_hook_does_not_overwrite_a_foreign_hook(self):
        repo = self.dir / "r2"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        hook = repo / ".git" / "hooks" / "commit-msg"
        hook.write_text("#!/bin/sh\necho mine\n")
        code, out = self.her("git-hook", cwd=repo)
        self.assertEqual(code, 1)
        self.assertIn("already exists", out)
        self.assertEqual(hook.read_text(), "#!/bin/sh\necho mine\n")


    def team_project(self, guide=CONTRIBUTING):
        subprocess.run(["git", "init", "-q"], cwd=self.dir, check=True)
        if guide:
            (self.dir / "CONTRIBUTING.md").write_text(guide)

    def test_commit_subject_must_follow_the_format_in_contributing(self):
        # rule: heraldry.commit-format
        self.team_project()
        (self.dir / "msg.txt").write_text("Keep test runs apart.\n\nBody.\n")
        heredoc = "git commit -m \"$(cat <<'EOF'\nKeep concurrent test runs from sharing one database.\n\nBody.\nEOF\n)\""
        for command in ('git commit -m "Keep concurrent test runs from sharing one database."',
                        'git add -A && git commit -am "update: the tests"', "git commit -F msg.txt", heredoc,
                        'git commit --message="style: reformat"'):
            for agent in ("claude", "codex", "cursor"):
                reason = self.denied(command, agent)
                self.assertIn("CONTRIBUTING.md", reason, (agent, command))
                self.assertIn("docs, feat, fix", reason)
        (self.dir / "msg.txt").write_text("fix: keep test runs apart\n")
        for command in ('git commit -m "fix: keep concurrent test runs apart"', 'git commit -m "feat(api)!: drop v1"',
                        "git commit -F msg.txt", heredoc.replace("Keep", "test: keep"), "git commit --amend --no-edit",
                        'git commit -m "Merge branch main into fix/x"', "git commit", 'echo "git commit -m nope"',
                        'git log --grep "commit -m wrong"'):
            self.assertEqual(self.denied(command), "", command)

    def test_a_later_heredoc_with_an_apostrophe_does_not_break_the_subject(self):
        self.team_project()
        body = "gh pr create --title \"feat: x\" --body \"$(cat <<'EOF'\nThe header shows \"Suivre l'ouverture\", and asks for no address.\nEOF\n)\""
        good = ('git add a && git commit -q -m "feat: announce the opening\n\nShows a \\"Bientôt\\" status." && '
                "git push -q && " + body)
        self.assertEqual(self.denied(good), "")
        self.assertIn("CONTRIBUTING.md", self.denied(good.replace("feat: announce", "Announce")))

    def test_the_subject_is_the_commits_own_not_an_option_of_a_command_before_it(self):
        self.team_project()
        self.assertEqual(self.denied('uv run pytest -m timing tests; git commit -qam "fix: x"'), "")
        self.assertIn("(timing)", self.denied('uv run pytest -m slow tests; git commit -qam "timing"'))

    def test_no_commit_rule_without_a_format_in_contributing(self):
        self.team_project(guide="# Contributing\n\nBe kind. Open a pull request.\n")
        self.assertEqual(self.denied('git commit -m "Keep test runs apart."'), "")
        self.team_project(guide="")
        (self.dir / "CONTRIBUTING.md").unlink()
        self.assertEqual(self.denied('git commit -m "Keep test runs apart."'), "")

    def test_conventional_commits_named_without_a_type_list(self):
        self.team_project(guide="# Contributing\n\nWe follow Conventional Commits.\n")
        self.assertIn("perf", self.denied('git commit -m "Speed things up"'))
        self.assertEqual(self.denied('git commit -m "perf: cache the index"'), "")

    def test_types_listed_after_a_placeholder(self):
        self.team_project(guide="Format : `type(scope): sujet`\n\n- `type` : feat, fix, docs, `wip`.\n")
        reason = self.denied('git commit -m "chore: tidy"')
        self.assertIn("feat, fix, docs", reason)
        self.assertNotIn("type,", reason)
        for subject in ("fix(web): garder les lacunes visibles", "wip: sketch"):
            self.assertEqual(self.denied(f'git commit -m "{subject}"'), "", subject)

    def test_branch_pattern_and_paths_are_not_commit_types(self):
        self.team_project(guide="## Branches\n\n- Branch from `develop`: `<type>/<issue>-<slug>` (see "
                          "[`docs/GIT_WORKFLOW.md`](docs/GIT_WORKFLOW.md)).\n\n## Commit messages\n\n"
                          "Conventional Commits, imperative: `feat(api): accept a claim`, `docs: add git workflow`.\n")
        for subject in ("feat(api): start the API", "feat: x", "chore: tidy", "docs: y"):
            self.assertEqual(self.denied(f'git commit -m "{subject}"'), "", subject)
        reason = self.denied('git commit -m "develop: x"')
        self.assertIn("feat", reason)
        self.assertNotIn("develop,", reason)
        self.team_project(guide="We follow Conventional Commits.\n\nAllowed `type` values: feat, fix, docs, chore.\n\n"
                          "Set `timeout: 30` in the config.\n")
        self.assertEqual(self.denied('git commit -m "chore: tidy"'), "")
        self.assertIn("feat", self.denied('git commit -m "timeout: x"'))
        self.team_project(guide="We follow Conventional Commits.\n\nTypes: feat/fix/docs, or `wip`.\n")
        self.assertEqual(self.denied('git commit -m "feat: add x"'), "")
        self.assertIn("wip, feat, fix, docs.", self.denied('git commit -m "chore: x"'))
        self.team_project(guide="We follow Conventional Commits.\n\nTypes/scopes: `feat`, `wip`.\n")
        self.assertEqual(self.denied('git commit -m "wip: x"'), "")
        self.team_project(guide="We follow Conventional Commits, so never write `wip: stuff`.\n")
        self.assertIn("feat", self.denied('git commit -m "wip: stuff"'))

    def test_draft_pull_requests_are_refused_unless_the_team_asks_for_them(self):
        # rule: heraldry.draft
        self.team_project()
        for command in ('gh pr create --draft --title "fix: x" --body "why"', 'gh pr create -t "fix: x" -b "why" -d',
                        'git push -u origin HEAD && gh pr create --fill --draft'):
            for agent in ("claude", "codex", "cursor"):
                self.assertIn("draft", self.denied(command, agent), (agent, command))
        for command in ('gh pr create --title "fix: x" --body "why"', 'gh pr create --title "x" --body "a --draft flag"',
                        'git branch -d old && gh pr create --fill', 'gh pr ready 12', 'gh pr list --draft'):
            self.assertEqual(self.denied(command), "", command)
        (self.dir / "CONTRIBUTING.md").write_text(CONTRIBUTING + "\nOpen the PR as a draft until CI is green.\n")
        self.assertEqual(self.denied('gh pr create --draft --title "fix: x" --body "why"'), "")

    def test_team_json_overrides_contributing(self):
        self.team_project()
        (self.dir / ".majesty").mkdir()
        (self.dir / ".majesty" / "team.json").write_text(json.dumps({"commit": None, "draft_prs": True}))
        self.assertEqual(self.denied('git commit -m "Keep test runs apart."'), "")
        self.assertEqual(self.denied('gh pr create --draft --title "x" --body "why"'), "")
        (self.dir / ".majesty" / "team.json").write_text(json.dumps({"commit": "^[A-Z]+-[0-9]+ ", "draft_prs": False}))
        self.assertIn(".majesty/team.json", self.denied('git commit -m "fix: keep test runs apart"'))
        self.assertEqual(self.denied('git commit -m "PAY-12 keep test runs apart"'), "")
        (self.dir / ".majesty" / "team.json").write_text("{not json")
        self.assertIn("CONTRIBUTING.md", self.denied('git commit -m "Keep test runs apart."'))

    def repo_with_remote(self, branch="main"):
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@e.com", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@e.com"}
        def git(*args):
            subprocess.run(["git", *args], cwd=self.dir, check=True, capture_output=True, env=env)
        git("init", "-q", "-b", branch)
        git("remote", "add", "origin", "https://example.invalid/x.git")
        return git

    def test_a_commit_on_the_default_branch_is_refused(self):
        # rule: heraldry.default-branch
        git = self.repo_with_remote()
        self.assertEqual(self.denied("git commit -m 'feat: first'"), "")          # the first commit of a repository
        git("commit", "-q", "--allow-empty", "-m", "init")
        for agent in ("claude", "codex", "cursor"):
            self.assertIn("the default branch", self.denied("git add a.py && git commit -m 'feat: add a'", agent))
        self.assertIn("git switch -c", self.denied("git commit --amend --no-edit"))
        self.assertEqual(self.denied("git switch -c add-a && git commit -m 'feat: add a'"), "")
        self.assertEqual(self.denied("git checkout -b add-a && git commit -m 'feat: add a'"), "")
        git("branch", "other")
        self.assertEqual(self.denied("git switch other && git commit -m 'feat: add a'"), "")
        self.assertEqual(self.denied("git status && git log -1"), "")
        for sly in ("git commit -C HEAD", "git commit --amend -C HEAD", "git switch main && git commit -m 'feat: x'",
                    "git checkout main && git commit -m 'feat: x'",
                    "git switch -c tmp && git switch main && git commit -m 'feat: x'",
                    "git -C . add -A && git commit -m 'feat: x'", "git checkout -- a.py && git commit -m 'feat: x'",
                    "git checkout . && git commit -m 'feat: x'", "git switch nowhere && git commit -m 'feat: x'"):
            self.assertIn("the default branch", self.denied(sly), sly)
        git("switch", "-q", "-c", "add-a")
        self.assertEqual(self.denied("git commit -m 'feat: add a'"), "")
        self.assertIn("land on main", self.denied("git switch main && git commit -m 'feat: x'"))
        self.assertEqual(self.denied("git -C /tmp/elsewhere commit -m 'feat: x'"), "")
        git("switch", "-q", "main")
        self.assertIn("the default branch", self.denied("git -C . commit -m 'feat: x'"))
        self.assertIn("the default branch", self.denied(f"git -C {self.dir} commit -m 'feat: x'"))

    def test_the_default_branch_is_read_from_the_remote_and_the_owner_can_allow_it(self):
        # exception: heraldry.default-branch/commit-on-default
        git = self.repo_with_remote("trunk")
        git("commit", "-q", "--allow-empty", "-m", "init")
        self.assertEqual(self.denied("git commit -m 'feat: x'"), "")              # trunk is not known as the default
        git("update-ref", "refs/remotes/origin/trunk", "HEAD")
        git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        self.assertIn("land on trunk", self.denied("git commit -m 'feat: x'"))
        (self.dir / ".majesty").mkdir()
        (self.dir / ".majesty" / "team.json").write_text('{"commit_on_default": true}')
        self.assertEqual(self.denied("git commit -m 'feat: x'"), "")

    def test_a_repository_without_a_remote_commits_where_it_likes(self):
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.dir, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@e.com", "commit", "-q", "--allow-empty", "-m", "i"],
                       cwd=self.dir, check=True)
        self.assertEqual(self.denied("git commit -m 'feat: x'"), "")

    def test_a_pull_request_waits_for_a_fresh_eyes_review_of_its_commit(self):
        # rule: heraldry.review
        # exception: heraldry.review/team-off
        # exception: heraldry.review/not
        self.dir = self.dir / "my project"  # a path with a space, like many real ones
        self.dir.mkdir()
        self.team_project(guide="")
        subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=a", "commit", "-q", "--allow-empty", "-m", "x"],
                       cwd=self.dir, check=True)
        command = 'gh pr create --title "fix: x" --body "why"'
        self.assertEqual(self.denied(command), "")  # no .majesty folder, no rule
        (self.dir / ".majesty" / "state").mkdir(parents=True)
        for agent in ("claude", "codex", "cursor"):
            self.assertIn("squire review", self.denied(command, agent))
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.dir, capture_output=True, text=True).stdout.strip()
        review = self.dir / ".majesty" / "state" / "review.json"
        review.write_text(json.dumps({"head": head, "findings": []}))
        self.assertEqual(self.denied(command), "")
        self.assertEqual(self.denied("gh pr view 3"), "")
        subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=a", "commit", "-q", "--allow-empty", "-m", "y"],
                       cwd=self.dir, check=True)
        self.assertIn("squire review", self.denied(command))  # a new commit nobody reviewed
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.dir, capture_output=True, text=True).stdout.strip()
        review.write_text(json.dumps({"head": head, "not": "no reviewer can run"}))  # what `squire review --not` writes
        self.assertEqual(self.denied(command), "")
        review.unlink()
        (self.dir / ".majesty" / "team.json").write_text(json.dumps({"review": False}))
        self.assertEqual(self.denied(command), "")

    def test_a_settled_review_covers_later_commits_to_the_files_it_read(self):
        # exception: heraldry.review/settled
        self.team_project(guide="")
        (self.dir / ".majesty" / "state").mkdir(parents=True, exist_ok=True)

        def commit(name):
            with (self.dir / name).open("a") as f:
                f.write("x\n")
            for args in (["add", name], ["-c", "user.email=a@b.c", "-c", "user.name=a", "commit", "-qm", "x"]):
                subprocess.run(["git", *args], cwd=self.dir, check=True)
            return subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.dir, capture_output=True, text=True).stdout.strip()

        command, review = 'gh pr create --title "fix: x" --body "why"', self.dir / ".majesty" / "state" / "review.json"
        commit("start")
        subprocess.run(["git", "branch", "-M", "main"], cwd=self.dir, check=True)
        subprocess.run(["git", "checkout", "-qb", "fix"], cwd=self.dir, check=True)
        read = {"head": commit("a.py"), "settled": True, "files": ["a.py"], "branch": "fix",
                "at": "2100-01-01T00:00:00Z"}
        commit("a.py")
        review.write_text(json.dumps(read))
        self.assertEqual(self.denied(command), "")
        for change in ({"settled": False}, {"files": None}, {"head": "0" * 40}, {"branch": "other"},
                       {"at": "2020-01-01T00:00:00Z"}, {"at": None}):  # an older branch of the same name, or unknown
            review.write_text(json.dumps(dict(read, **change)))
            self.assertIn("squire review", self.denied(command), change)
        review.write_text(json.dumps(read))
        for ref, landed in ((read["head"], True), (read["head"] + "~1", False)):  # that work landed, or not yet
            subprocess.run(["git", "branch", "-f", "main", ref], cwd=self.dir, check=True)
            self.assertEqual(bool(self.denied(command)), landed, ref)
        commit("b.py")  # a file no review read
        self.assertIn("squire review", self.denied(command))

    def test_a_review_covers_the_debt_the_gate_took_off_its_baseline_afterwards(self):
        # The gate runs once, after the last review, so the commit of a smaller baseline always comes after it.
        self.team_project(guide="")
        (self.dir / ".majesty" / "state").mkdir(parents=True, exist_ok=True)
        baseline, review = self.dir / ".majesty" / "baseline.json", self.dir / ".majesty" / "state" / "review.json"
        command = 'gh pr create --title "fix: x" --body "why"'

        def commit(debt, extra=None):
            baseline.write_text(json.dumps({"lint": debt}))
            if extra:
                (self.dir / extra).write_text("x\n")
            for args in (["add", "-f", str(baseline), *([extra] if extra else [])],
                         ["-c", "user.email=a@b.c", "-c", "user.name=a", "commit", "-qm", "x"]):
                subprocess.run(["git", *args], cwd=self.dir, check=True)
            return subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.dir, capture_output=True, text=True).stdout.strip()

        seen = commit({"a": 2, "b": 1})
        for debt, extra, refused in (({"a": 1}, None, False), ({"a": 2, "c": 1}, None, True), ({"a": 1}, "code.py", True)):
            subprocess.run(["git", "reset", "-q", "--hard", seen], cwd=self.dir, check=True)
            commit(debt, extra)
            review.write_text(json.dumps({"head": seen, "settled": False, "files": [], "branch": "fix"}))
            self.assertEqual(bool(self.denied(command)), refused, (debt, extra))

    def test_a_worktree_is_judged_where_the_command_runs(self):
        # From the main checkout, `cd ../app-fix; git commit` was refused as a commit on main,
        # and `W=...; cd $W && gh pr create --head B` as unreviewed, though the worktree's review matched its head.
        main = self.dir / "proj"
        main.mkdir()
        self.dir = main
        git = self.repo_with_remote()
        git("commit", "-q", "--allow-empty", "-m", "init")
        (main / ".majesty" / "state").mkdir(parents=True)
        tree = main.parent / "proj wt"
        git("worktree", "add", "-q", "-b", "add-source", str(tree))
        (tree / ".majesty" / "state").mkdir(parents=True)
        subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=a", "commit", "-q", "--allow-empty", "-m", "x"],
                       cwd=tree, check=True)
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tree, capture_output=True, text=True).stdout.strip()
        (tree / ".majesty" / "state" / "review.json").write_text(json.dumps({"head": head}))
        quoted = shlex.quote(str(tree))
        for agent in ("claude", "codex", "cursor"):
            self.assertIn("the default branch", self.denied("git commit -m 'feat: x'", agent))
            for command in (f"cd {quoted}; git reset -q; git add -A && git commit -q -m 'feat: x'",
                            f"W={quoted}; cd \"$W\" && git commit -m 'feat: x'",
                            f"W={quoted}; git -C \"$W\" commit -m 'feat: x'",
                            "cd '../proj wt' && git commit -m 'feat: x'"):
                self.assertEqual(self.denied(command, agent), "", command)
            pr = 'gh pr create --base main --head add-source --title "feat: x" --body "why"'
            self.assertIn("squire review", self.denied('gh pr create --title "feat: x" --body "why"', agent))
            for command in (f"W={quoted}; git -C $W push -q -u origin add-source; cd $W && {pr}", pr):
                self.assertEqual(self.denied(command, agent), "", command)
        self.assertIn("the default branch", self.denied("cd \"$SOMEWHERE\" && git commit -m 'feat: x'"))
        (tree / ".majesty" / "state" / "review.json").write_text(json.dumps({"head": "old"}))
        self.assertIn("squire review", self.denied(f"cd {quoted} && gh pr create --title 'feat: x' --body why"))
        self.assertIn("squire review", self.denied(pr))


if __name__ == "__main__":
    unittest.main()
