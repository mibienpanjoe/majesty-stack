import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CORONATION = REPO / "scripts" / "coronation"
SKILLS = sorted(d.name for d in (REPO / "skills").iterdir() if (d / "SKILL.md").is_file())
REALMS = [".claude/skills", ".agents/skills"]


class CoronationTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def run_cmd(self, *args):
        env = dict(os.environ, HOME=str(self.home), GIT_ALLOW_PROTOCOL="file")  # keeps status off the network
        p = subprocess.run([sys.executable, str(CORONATION), *args], env=env,
                           capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def clone_with_upstream(self):
        """A clone of a local upstream, holding this coronation, and a second clone that can push to it."""
        def git(cwd, *a):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True, capture_output=True)
        upstream, source, clone = self.home / "upstream.git", self.home / "source", self.home / "clone"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(upstream)], check=True)
        (source / "scripts").mkdir(parents=True)
        for name in ("coronation", "realms.py", "hookconf.py"):  # realms holds the ownership rule land uses
            shutil.copy(REPO / "scripts" / name, source / "scripts" / name)
        (source / ".gitignore").write_text("__pycache__/\n")
        git(source, "init", "-q", "-b", "main")
        git(source, "add", ".")
        git(source, "commit", "-qm", "first")
        git(source, "remote", "add", "origin", str(upstream))
        git(source, "push", "-q", "origin", "main")
        git(self.home, "clone", "-q", str(upstream), str(clone))
        return clone, source, upstream, git

    def status_of(self, clone, **extra):
        env = dict(os.environ, HOME=str(self.home), GIT_ALLOW_PROTOCOL="file", **extra)
        p = subprocess.run([sys.executable, str(clone / "scripts" / "coronation"), "status"], env=env,
                           capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def clone_line(self, out):
        return next(line for line in out.splitlines() if line.startswith("clone"))

    def land_setup(self, gate_exit=0, checks_exit=0, checks_text="verify\tpass\t1m\thttps://ci", merge_exit=0, pending_once=False, owner="me", fork=False, annotation=""):
        """A pushed feature branch in `source`, the install in `clone`, and a fake gh that logs what it was asked."""
        clone, source, upstream, git = self.clone_with_upstream()
        fake_gate = source / "scripts" / "excalibur"
        fake_gate.write_text('#!/bin/sh\necho ran >> "$HOME/gate.log"\necho "excalibur: fake result"\nexit %d\n' % gate_exit)
        fake_gate.chmod(0o755)
        git(source, "add", ".")
        git(source, "commit", "-qm", "gate")
        git(source, "push", "-q", "origin", "main")
        git(clone, "pull", "-q", "--ff-only")
        git(source, "switch", "-q", "-c", "feature")
        git(source, "commit", "-q", "--allow-empty", "-m", "work")
        git(source, "push", "-q", "-u", "origin", "feature")
        merger = self.home / "merger"
        git(self.home, "clone", "-q", str(upstream), str(merger))
        fake = self.home / "fakebin"
        fake.mkdir()
        gh = fake / "gh"
        gh.write_text(f"""#!/bin/sh
if [ "$1" = repo ]; then printf '{owner}\\t{str(fork).lower()}\\n'; exit 0; fi
case "$2" in *annotations) echo "{annotation}"; exit 0;; esac
if [ "$1" = api ]; then echo me; exit 0; fi
echo "$2" >> "$HOME/gh.log"
if [ "$3" = --watch ]; then echo "unknown flag: --watch"; exit 1; fi
if [ {int(pending_once)} -eq 1 ] && [ "$2" = checks ] && [ ! -e "$HOME/seen" ]; then
  touch "$HOME/seen"; printf 'verify\\tpending\\t0\\thttps://ci\\n'; exit 8
fi
if [ "$2" = checks ]; then echo "{checks_text}"; exit {checks_exit}; fi
if [ {merge_exit} -ne 0 ]; then echo "merge refused"; exit {merge_exit}; fi
git -C {merger} -c user.name=t -c user.email=t@t commit -q --allow-empty -m merged
git -C {merger} push -q origin HEAD:main
""")
        gh.chmod(0o755)
        (self.home / ".local" / "bin").mkdir(parents=True)
        (self.home / ".local" / "bin" / "coronation").symlink_to(clone / "scripts" / "coronation")
        return clone, source, upstream, git

    def land(self, source, *args):
        env = dict(os.environ, HOME=str(self.home), GIT_ALLOW_PROTOCOL="file",
                   PATH=f"{self.home / 'fakebin'}:{os.environ['PATH']}")
        p = subprocess.run([str(source / "scripts" / "coronation"), "land", "--ci-wait", "0", *args], cwd=source, env=env,
                           capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def asked(self):
        log = self.home / "gh.log"
        return log.read_text().split() if log.exists() else []

    def head(self, repo, ref="HEAD"):
        return subprocess.run(["git", "-C", str(repo), "rev-parse", ref], capture_output=True, text=True).stdout.strip()

    def other_clone_installed(self):
        """~/.local/bin's commands run another majesty clone, as when this one is a dev checkout."""
        other = self.home / "installed" / "scripts"
        other.mkdir(parents=True)
        bin_dir = self.home / ".local" / "bin"
        bin_dir.mkdir(parents=True)
        for name in ("coronation", "excalibur", "stronghold"):     # stronghold is a retired command
            (other / name).write_text("#!/bin/sh\n")
            (bin_dir / name).symlink_to(other / name)
        (self.home / ".claude" / "skills").mkdir(parents=True)
        for name in ("excalibur", "gone-skill"):                    # a skill of both, one this clone dropped
            (other.parent / "skills" / name).mkdir(parents=True)
            (self.home / ".claude" / "skills" / name).symlink_to(other.parent / "skills" / name)
        (other.parent / "docs" / "notes").mkdir(parents=True)       # the user's own link into that clone
        (self.home / ".claude" / "skills" / "notes").symlink_to(other.parent / "docs" / "notes")
        (self.home / ".gemini" / "skills").mkdir(parents=True)     # outside the realms
        (self.home / ".gemini" / "skills" / "excalibur").symlink_to(other.parent / "skills" / "excalibur")
        return other.parent, bin_dir

    def test_install_from_a_clone_that_is_not_the_installed_one_changes_nothing(self):
        other, bin_dir = self.other_clone_installed()
        code, out = self.run_cmd("install")
        self.assertEqual(code, 1, out)
        self.assertIn("pull --ff-only", out)
        self.assertFalse((self.home / ".claude" / "settings.json").exists())   # hooks untouched
        self.assertEqual(os.readlink(self.home / ".claude" / "skills" / "excalibur"), str(other / "skills" / "excalibur"))
        self.assertEqual(os.readlink(bin_dir / "excalibur"), str(other / "scripts" / "excalibur"))

    def test_install_move_points_hooks_and_commands_at_this_clone(self):
        other, bin_dir = self.other_clone_installed()
        code, out = self.run_cmd("install", "--move")
        self.assertEqual(code, 0, out)
        self.assertEqual(Path(os.readlink(bin_dir / "excalibur")).resolve(), (REPO / "scripts" / "excalibur").resolve())
        settings = (self.home / ".claude" / "settings.json").read_text()
        self.assertIn(str(REPO / "scripts" / "excalibur"), settings)
        skills = self.home / ".claude" / "skills"
        self.assertEqual(Path(os.readlink(skills / "excalibur")).resolve(), (REPO / "skills" / "excalibur").resolve())
        self.assertFalse((skills / "gone-skill").is_symlink())
        self.assertFalse((bin_dir / "stronghold").is_symlink())
        self.assertTrue((skills / "notes").is_symlink())
        self.assertFalse((self.home / ".gemini" / "skills" / "excalibur").is_symlink())

    def test_a_move_is_whole(self):
        self.other_clone_installed()
        for extra in (("--no-hooks",), ("--realm", "claude")):
            code, out = self.run_cmd("install", "--move", *extra)
            self.assertEqual(code, 1, out)
            self.assertIn("does not go with", out)

    def test_land_merges_by_itself_on_your_own_repository(self):
        _, source, _, _ = self.land_setup()
        code, out = self.land(source)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.asked(), ["checks", "merge"])

    def test_land_leaves_the_pr_open_when_the_owner_is_unknown(self):
        _, source, _, _ = self.land_setup(owner="")
        code, out = self.land(source)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.asked(), ["checks"])

    def test_land_leaves_the_pr_open_on_a_fork_of_someone_elses_repository(self):
        _, source, _, _ = self.land_setup(fork=True)
        code, out = self.land(source)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.asked(), ["checks"])

    def test_merge_flag_merges_on_someone_elses_repository(self):
        _, source, _, _ = self.land_setup(owner="some-company")
        code, out = self.land(source, "--merge")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.asked(), ["checks", "merge"])

    def test_land_leaves_the_pr_open_on_someone_elses_repository(self):
        clone, source, upstream, _ = self.land_setup(owner="some-company")
        before = self.head(upstream, "main")
        code, out = self.land(source)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.asked(), ["checks"])
        self.assertIn("left open for review", out)
        self.assertEqual(self.head(upstream, "main"), before)
        self.assertFalse((self.home / "gate.log").exists())

    def test_land_merges_after_ci_then_updates_both_clones_and_runs_the_gate(self):
        clone, source, upstream, _ = self.land_setup()
        code, out = self.land(source, "--merge")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.asked(), ["checks", "merge"])
        main = self.head(upstream, "main")
        self.assertEqual((self.head(source), self.head(clone)), (main, main))
        self.assertEqual(subprocess.run(["git", "-C", str(source), "branch", "--show-current"],
                                        capture_output=True, text=True).stdout.strip(), "main")
        self.assertEqual((self.home / "gate.log").read_text().split(), ["ran"])
        self.assertIn("excalibur: fake result", out)

    def test_land_does_not_merge_when_ci_fails(self):
        _, source, _, _ = self.land_setup(checks_exit=1, checks_text="verify\tfail\t1m\thttps://ci")
        code, out = self.land(source)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.asked(), ["checks"])
        self.assertIn("nothing merged", out)

    JOB = "verify\tfail\t3s\thttps://github.com/me/proj/actions/runs/48910559036/job/150424517141"
    BILLING = "The job was not started because recent account payments have failed or your spending limit needs to be increased."

    def test_ci_that_billing_kept_from_starting_lands_on_the_gates_own_proof(self):
        # Every check failed in 3s with this annotation, and agents read it as a test failure.
        _, source, _, _ = self.land_setup(checks_exit=1, checks_text=self.JOB, annotation=self.BILLING)
        code, out = self.land(source)
        self.assertEqual(code, 0, out)
        self.assertIn("CI never started (GitHub Actions billing), and the gate verified these exact files", out)
        self.assertEqual(self.asked(), ["checks", "merge"])

    def test_ci_billing_kept_from_starting_lands_nothing_without_the_gate(self):
        _, source, _, _ = self.land_setup(gate_exit=1, checks_exit=1, checks_text=self.JOB, annotation=self.BILLING)
        code, out = self.land(source)
        self.assertEqual(code, 1, out)
        self.assertIn("GitHub Actions billing is blocked", out)
        self.assertEqual(self.asked(), ["checks"])

    def test_a_job_that_ran_and_failed_is_a_failure(self):
        _, source, _, _ = self.land_setup(checks_exit=1, checks_text=self.JOB, annotation="Process completed with exit code 1.")
        code, out = self.land(source)
        self.assertEqual(code, 1, out)
        self.assertIn("CI did not pass", out)

    def test_land_does_not_treat_no_checks_as_a_pass(self):
        _, source, _, _ = self.land_setup(checks_exit=1, checks_text="no checks reported on the feature branch")
        code, out = self.land(source)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.asked(), ["checks"])
        self.assertIn("no CI checks", out)

    def test_land_waits_while_ci_is_pending(self):
        _, source, _, _ = self.land_setup(pending_once=True)
        code, out = self.land(source, "--merge")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.asked(), ["checks", "checks", "merge"])

    def test_land_gives_up_on_ci_that_never_finishes(self):
        _, source, _, _ = self.land_setup(checks_exit=8, checks_text="verify\tpending\t0\thttps://ci")
        code, out = self.land(source, "--ci-timeout", "0")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.asked(), ["checks"])
        self.assertIn("still running", out)

    def test_land_treats_a_failure_beside_a_pass_as_a_failure(self):
        _, source, _, _ = self.land_setup(checks_text="a\tpass\t1m\tu\nb\tfail\t1m\tu")
        code, out = self.land(source)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.asked(), ["checks"])

    def test_land_refuses_uncommitted_work(self):
        _, source, _, _ = self.land_setup()
        (source / "new.txt").write_text("x")
        code, out = self.land(source)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.asked(), [])
        self.assertIn("uncommitted", out)

    def test_land_refuses_commits_the_pr_does_not_have(self):
        _, source, _, git = self.land_setup()
        git(source, "commit", "-q", "--allow-empty", "-m", "not pushed")
        code, out = self.land(source)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.asked(), [])
        self.assertIn("not pushed", out)

    def test_land_stops_when_the_merge_is_refused(self):
        clone, source, _, _ = self.land_setup(merge_exit=1)
        before = self.head(clone)
        code, out = self.land(source, "--merge")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.head(clone), before)
        self.assertFalse((self.home / "gate.log").exists())

    def test_land_says_the_merge_happened_when_the_gate_then_fails(self):
        _, source, _, _ = self.land_setup(gate_exit=1)
        code, out = self.land(source, "--merge")
        self.assertEqual(code, 1, out)
        self.assertIn("merged", out)
        self.assertIn("gate did not pass", out)

    def test_status_says_when_the_clone_is_up_to_date(self):
        clone = self.clone_with_upstream()[0]
        self.assertIn("up to date with origin/main", self.clone_line(self.status_of(clone)[1]))

    def test_status_counts_commits_the_clone_is_missing(self):
        clone, source, _, git = self.clone_with_upstream()
        for message in ("second", "third"):
            git(source, "commit", "-q", "--allow-empty", "-m", message)
        git(source, "push", "-q", "origin", "main")
        line = self.clone_line(self.status_of(clone)[1])
        self.assertIn("2 commits behind origin/main", line)
        self.assertIn("pull --ff-only", line)

    def test_a_clone_falling_behind_does_not_change_the_exit_code(self):
        clone, source, _, git = self.clone_with_upstream()
        before = self.status_of(clone)[0]
        git(source, "commit", "-q", "--allow-empty", "-m", "second")
        git(source, "push", "-q", "origin", "main")
        self.assertEqual(self.status_of(clone)[0], before)

    def test_status_does_not_claim_up_to_date_when_origin_cannot_be_reached(self):
        clone, _, upstream, _ = self.clone_with_upstream()
        upstream.rename(upstream.with_name("gone.git"))
        line = self.clone_line(self.status_of(clone)[1])
        self.assertIn("could not reach origin", line)
        self.assertNotIn("up to date", line)

    def test_status_from_another_clone_reports_the_installed_one(self):
        clone, source, _, git = self.clone_with_upstream()
        for d in (source, clone):  # one skill, so links into the wrong checkout would show as a conflict
            (d / "skills" / "regent").mkdir(parents=True)
            (d / "skills" / "regent" / "SKILL.md").write_text("---\nname: regent\n---\n")
        env = dict(os.environ, HOME=str(self.home), GIT_ALLOW_PROTOCOL="file")
        subprocess.run([sys.executable, str(clone / "scripts" / "coronation"), "install"], env=env, check=True,
                       capture_output=True)
        code, out = self.status_of(source)
        self.assertTrue(out.startswith("this clone is not the installed one, so this is the status of ~/clone"), out)
        self.assertNotIn("conflict", out)
        self.assertIn("1/1 linked", out)
        self.assertIn("~/clone", self.clone_line(out))

    def linked(self, realm, name):
        link = self.home / realm / name
        return link.is_symlink() and Path(os.readlink(link)) == (REPO / "skills" / name)

    def test_install_links_every_skill_into_every_realm(self):
        code, out = self.run_cmd("install")
        self.assertEqual(code, 0, out)
        for realm in REALMS:
            for name in SKILLS:
                self.assertTrue(self.linked(realm, name), f"{realm}/{name}\n{out}")
        code, out = self.run_cmd("status")
        self.assertEqual(code, 0, out)

    def test_second_install_changes_nothing(self):
        self.run_cmd("install")
        code, out = self.run_cmd("install")
        self.assertEqual(code, 0, out)
        self.assertNotIn("+ ", out)
        self.assertNotIn("~ ", out)

    def test_foreign_folder_is_reported_and_left_alone(self):
        name = SKILLS[0]
        foreign = self.home / ".claude/skills" / name
        foreign.mkdir(parents=True)
        (foreign / "SKILL.md").write_text("mine")
        code, out = self.run_cmd("install")
        self.assertEqual(code, 1, out)
        self.assertIn("conflict", out)
        self.assertEqual((foreign / "SKILL.md").read_text(), "mine")
        self.assertTrue(self.linked(".agents/skills", name))

    def test_stale_link_into_repo_is_pruned(self):
        stale = self.home / ".agents/skills/ghost"
        stale.parent.mkdir(parents=True)
        stale.symlink_to(REPO / "skills" / "ghost")
        code, out = self.run_cmd("install")
        self.assertEqual(code, 0, out)
        self.assertFalse(stale.is_symlink(), out)

    def test_uninstall_removes_only_majesty_links(self):
        self.run_cmd("install")
        other = self.home / ".claude/skills/someone-elses"
        other.symlink_to(self.home)
        code, out = self.run_cmd("uninstall")
        self.assertEqual(code, 0, out)
        for realm in REALMS:
            for name in SKILLS:
                self.assertFalse((self.home / realm / name).is_symlink())
        self.assertTrue(other.is_symlink())

    def test_links_outside_realms_are_removed(self):
        name = SKILLS[0]
        outside = self.home / ".gemini/skills" / name
        outside.parent.mkdir(parents=True)
        outside.symlink_to(REPO / "skills" / name)
        code, out = self.run_cmd("status")
        self.assertEqual(code, 1, out)
        self.assertIn("outside the realms", out)
        code, out = self.run_cmd("install")
        self.assertEqual(code, 0, out)
        self.assertFalse(outside.is_symlink(), out)
        code, out = self.run_cmd("status")
        self.assertEqual(code, 0, out)

    def test_dry_run_writes_nothing(self):
        code, out = self.run_cmd("install", "--dry-run")
        self.assertEqual(code, 0, out)
        for realm in REALMS:
            self.assertFalse((self.home / realm).exists(), out)

    def test_commands_are_linked_into_local_bin(self):
        code, out = self.run_cmd("install")
        self.assertEqual(code, 0, out)
        for name in ["excalibur", "heraldry", "warden", "forge", "scribe", "regent", "hoard", "lorekeeper", "squire", "coronation"]:
            link = self.home / ".local/bin" / name
            self.assertEqual(Path(os.readlink(link)), REPO / "scripts" / name)

    def test_links_to_retired_commands_are_removed_and_other_files_are_not(self):
        bin_dir = self.home / ".local/bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "muster").symlink_to(REPO / "scripts" / "muster")  # dangling since the script was removed
        (bin_dir / "bard").write_text("someone else's program\n")
        (bin_dir / "scroll").symlink_to("/usr/bin/true")
        code, out = self.run_cmd("install")
        self.assertEqual(code, 0, out)
        self.assertFalse((bin_dir / "muster").is_symlink())
        self.assertIn("bin/muster (retired)", out)
        self.assertEqual((bin_dir / "bard").read_text(), "someone else's program\n")
        self.assertTrue((bin_dir / "scroll").is_symlink())

    def test_hooks_merge_into_existing_claude_settings(self):
        settings = self.home / ".claude/settings.json"
        settings.parent.mkdir(parents=True)
        original = {"model": "opus", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "notify-me"}]}]}}
        settings.write_text(json.dumps(original))
        for _ in range(2):  # twice: no duplicates
            code, out = self.run_cmd("install")
            self.assertEqual(code, 0, out)
        data = json.loads(settings.read_text())
        self.assertEqual(data["model"], "opus")
        stop_cmds = [h["command"] for g in data["hooks"]["Stop"] for h in g["hooks"]]
        self.assertIn("notify-me", stop_cmds)
        self.assertEqual(sum("excalibur hook claude stop" in c for c in stop_cmds), 1)
        self.assertEqual(sum("excalibur hook claude session-start" in h["command"]
                             for g in data["hooks"]["SessionStart"] for h in g["hooks"]), 1)
        self.assertEqual(json.loads((self.home / ".claude/settings.json.majesty-bak").read_text()), original)
        code, out = self.run_cmd("status")
        self.assertEqual(code, 0, out)
        self.run_cmd("uninstall")
        data = json.loads(settings.read_text())
        self.assertEqual(data["hooks"], {"Stop": [{"hooks": [{"type": "command", "command": "notify-me"}]}]})

    def test_claude_gets_the_attribution_guard_and_attribution_off(self):
        (self.home / ".claude").mkdir()
        self.run_cmd("install")
        data = json.loads((self.home / ".claude/settings.json").read_text())
        pre = data["hooks"]["PreToolUse"]
        self.assertEqual(pre[0]["matcher"], "Bash")
        self.assertIn("heraldry hook claude pre-tool", pre[0]["hooks"][0]["command"])
        start = [h["command"] for g in data["hooks"]["SessionStart"] for h in g["hooks"]]
        self.assertEqual(sum("excalibur hook claude session-start" in c for c in start), 1)
        self.assertEqual(sum("regent hook claude session-start" in c for c in start), 1)
        self.assertEqual(data["attribution"], {"commit": "", "pr": "", "sessionUrl": False})
        code, out = self.run_cmd("status")
        self.assertEqual(code, 0, out)
        self.assertIn("attrib  claude ~/.claude/settings.json: off", out)

    def test_a_user_who_allows_attribution_keeps_claudes_own_setting(self):
        (self.home / ".claude").mkdir()
        (self.home / ".majesty").mkdir()
        (self.home / ".majesty/preferences.json").write_text('{"attribution": "allow"}')
        self.run_cmd("install")
        self.assertNotIn("attribution", json.loads((self.home / ".claude/settings.json").read_text()))
        self.assertEqual(self.run_cmd("status")[0], 0)

    def test_invalid_settings_json_is_left_alone(self):
        settings = self.home / ".claude/settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text("{ not json")
        code, out = self.run_cmd("install")
        self.assertEqual(code, 1, out)
        self.assertIn("not valid JSON", out)
        self.assertEqual(settings.read_text(), "{ not json")

    def test_cursor_and_codex_hook_formats(self):
        (self.home / ".cursor").mkdir()
        (self.home / ".codex").mkdir()
        self.run_cmd("install")
        cursor = json.loads((self.home / ".cursor/hooks.json").read_text())
        self.assertEqual(cursor["version"], 1)
        self.assertIn("heraldry hook cursor pre-tool", cursor["hooks"]["beforeShellExecution"][0]["command"])
        self.assertIn("excalibur hook cursor stop", cursor["hooks"]["stop"][0]["command"])
        self.assertIn("excalibur hook cursor session-start", cursor["hooks"]["sessionStart"][0]["command"])
        ends = [e["command"] for e in cursor["hooks"]["sessionEnd"]]
        self.assertTrue(any("excalibur hook cursor session-end" in c for c in ends), ends)
        self.assertTrue(any("regent hook cursor session-end" in c for c in ends), ends)
        codex = json.loads((self.home / ".codex/hooks.json").read_text())
        self.assertIn("excalibur hook codex stop", codex["hooks"]["Stop"][0]["hooks"][0]["command"])

    def test_antigravity_hook_format_merges_and_uninstalls(self):
        hooks_path = self.home / ".gemini/config/hooks.json"
        hooks_path.parent.mkdir(parents=True)
        original = {"lint-checker": {"PostToolUse": [{"matcher": "run_command", "hooks": [{"type": "command", "command": "lint"}]}]}}
        hooks_path.write_text(json.dumps(original))
        for _ in range(2):
            code, out = self.run_cmd("install")
            self.assertEqual(code, 0, out)
        data = json.loads(hooks_path.read_text())
        self.assertEqual(data["lint-checker"], original["lint-checker"])
        maj = data["majesty"]
        self.assertEqual([h["command"].split()[-2:] for h in maj["SessionStart"]],
                         [["antigravity", "session-start"], ["antigravity", "session-start"]])
        self.assertEqual(len(maj["PreInvocation"]), 1)
        self.assertIn("excalibur hook antigravity prompt", maj["PreInvocation"][0]["command"])
        self.assertEqual(maj["PreToolUse"][0]["matcher"], "run_command")
        self.assertIn("heraldry hook antigravity pre-tool", maj["PreToolUse"][0]["hooks"][0]["command"])
        self.assertEqual(len(maj["Stop"]), 2)
        self.assertIn("excalibur hook antigravity stop", maj["Stop"][0]["command"])
        self.assertIn("regent hook antigravity stop", maj["Stop"][1]["command"])
        code, out = self.run_cmd("status")
        self.assertEqual(code, 0, out)
        self.assertIn("antigravity ~/.gemini/config/hooks.json: installed", out)
        self.run_cmd("uninstall")
        self.assertEqual(json.loads(hooks_path.read_text()), original)

    def test_antigravity_cli_dir_alone_triggers_hook_install(self):
        (self.home / ".gemini/antigravity-cli").mkdir(parents=True)
        code, out = self.run_cmd("install")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.home / ".gemini/config/hooks.json").is_file())

    def test_hooks_skip_agents_that_are_not_installed(self):
        self.run_cmd("install")
        self.assertFalse((self.home / ".codex/hooks.json").exists())

    def test_no_hooks_flag(self):
        (self.home / ".cursor").mkdir()
        self.run_cmd("install", "--no-hooks")
        self.assertFalse((self.home / ".cursor/hooks.json").exists())

    def test_retire_legacy_unlinks_and_backs_up(self):
        real = self.home / ".cursor/skills/no-false-verification"
        real.mkdir(parents=True)
        (real / "SKILL.md").write_text("old")
        link = self.home / ".claude/skills/no-false-verification"
        link.parent.mkdir(parents=True)
        link.symlink_to(real)
        code, out = self.run_cmd("retire-legacy")
        self.assertEqual(code, 0, out)
        self.assertFalse(link.is_symlink() or link.exists())
        self.assertFalse(real.exists())
        backups = list((self.home / ".local/share/majesty/retired").glob("*/*/no-false-verification/SKILL.md"))
        self.assertEqual(len(backups), 1, out)
        self.assertEqual(backups[0].read_text(), "old")
        self.run_cmd("install")
        code, out = self.run_cmd("status")
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
