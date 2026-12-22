import json
import os
import signal
import time
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FORGE = REPO / "scripts" / "forge"
EXCALIBUR = REPO / "scripts" / "excalibur"


class ForgeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self._home = tempfile.TemporaryDirectory()  # the tools log to $HOME, which must never be the real one
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.root, check=True)

    def tearDown(self):
        self._tmp.cleanup()
        self._home.cleanup()

    def run_tool(self, tool, *args, env=None):
        env = dict(env if env is not None else os.environ, HOME=self._home.name)
        p = subprocess.run([sys.executable, str(tool), *args], cwd=self.root, capture_output=True, text=True, env=env)
        return p.returncode, p.stdout + p.stderr

    def checks(self):
        data = json.loads((self.root / ".majesty" / "checks.json").read_text())
        return {c["name"]: c["command"] for c in data["checks"]}

    def baseline(self):
        f = self.root / ".majesty" / "baseline.json"
        return json.loads(f.read_text()) if f.exists() else {}

    def write(self, path, text=""):
        f = self.root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        return f

    def set_lint(self, *errors):
        recipe = "; ".join(f"echo '{e}'" for e in errors) + "; exit 4" if errors else "true"
        self.write("Makefile", f"lint:\n\t@{recipe}\ntest:\n\t@echo ok\n")

    def last_line(self, out):
        return out.strip().splitlines()[-1]

    def test_node_project_uses_its_scripts_and_lockfile_runner(self):
        self.write("package.json", json.dumps({"scripts": {"lint": "true", "test": "true", "dev": "z"}}))
        self.write("pnpm-lock.yaml")
        code, out = self.run_tool(FORGE, "init")
        self.assertEqual(code, 0, out)
        checks = self.checks()
        self.assertEqual(checks["lint"], "pnpm run -s lint")
        self.assertEqual(checks["test"], "env CI=1 pnpm run -s test")
        self.assertNotIn("dev", checks)
        self.assertEqual(checks["forge-check"], "forge check")

    def test_python_project(self):
        self.write("pyproject.toml", "[tool.ruff]\n[tool.pytest.ini_options]\n")
        self.write("uv.lock")
        self.run_tool(FORGE, "init")
        checks = self.checks()
        self.assertEqual(checks["lint"], "uv run ruff check .")
        self.assertEqual(checks["test"], "uv run pytest -q")

    def test_finds_projects_in_subfolders(self):
        self.write("portal/web/package.json", json.dumps({"scripts": {"typecheck": "x", "dev": "z"}}))
        self.write("tui/Cargo.toml", "[package]\nname = 'tui'\n")
        code, out = self.run_tool(FORGE, "init")
        self.assertEqual(code, 0, out)
        checks = self.checks()
        self.assertEqual(checks["portal-web-typecheck"], "cd portal/web && npm run -s typecheck")
        self.assertEqual(checks["tui-test"], "cd tui && cargo test -q")

    def test_subfolder_check_really_runs_inside_the_subfolder(self):
        self.write("portal/web/package.json", json.dumps({"scripts": {"test": "x"}}))
        self.run_tool(FORGE, "init")
        bin_dir = self.root / "fakebin"
        self.write("fakebin/npm", '#!/bin/sh\npwd > "$PWD_LOG"\n').chmod(0o755)
        log = self.root / "pwd.log"
        self.run_tool(EXCALIBUR, "run", env={"PATH": f"{bin_dir}:/usr/bin:/bin", "PWD_LOG": str(log)})
        self.assertEqual(Path(log.read_text().strip()).resolve(), (self.root / "portal" / "web").resolve())

    def test_skips_fixtures_examples_ignored_and_hidden_folders(self):
        scripts = json.dumps({"scripts": {"test": "x"}})
        self.write(".gitignore", "gen/\n")
        for folder in ("tests/fixtures/app", "examples/demo", "gen", "node_modules/dep", ".worktrees/old"):
            self.write(f"{folder}/package.json", scripts)
        self.run_tool(FORGE, "init")
        self.assertEqual(list(self.checks()), ["forge-check"])

    def test_workspace_root_already_covers_its_members(self):
        self.write("package.json", json.dumps({"workspaces": ["packages/*"], "scripts": {"test": "x"}}))
        self.write("packages/a/package.json", json.dumps({"scripts": {"test": "x"}}))
        self.write("Cargo.toml", "[workspace]\nmembers = ['crates/a']\n")
        self.write("crates/a/Cargo.toml", "[package]\nname = 'a'\n")
        self.run_tool(FORGE, "init")
        names = " ".join(self.checks())
        self.assertNotIn("packages-a", names)
        self.assertNotIn("crates-a", names)

    def test_makefile_gate_is_split_into_its_parts_and_replaces_guessing(self):
        self.write("Makefile", "lint:\n\t@true\nunit:\n\t@true\ncheck: lint unit\nother:\n\t@true\n")
        self.write("apps/api/pyproject.toml", "[tool.ruff]\n")
        self.run_tool(FORGE, "init")
        checks = self.checks()
        self.assertEqual(list(checks), ["lint", "unit", "forge-check"])
        self.assertEqual(checks["unit"], "make -s unit")

    def test_makefile_lint_beats_the_stack_guess_even_from_an_included_file(self):
        # go.mod at the root, and `lint` (golangci-lint, sqlc drift) lives in mk/20-gates.mk.
        self.write("go.mod", "module x\n")
        self.write("Makefile", "include $(sort $(wildcard mk/*.mk))\n")
        self.write("mk/20-gates.mk", "lint: lint-go\n\nlint-go:\n\t@true\n")
        self.run_tool(FORGE, "init", "--later")
        checks = self.checks()
        self.assertEqual(checks["lint"], "make -s lint")
        self.assertNotIn("vet", checks)  # make lint is the project's own lint
        self.assertEqual(checks["test"], "go test ./...")  # no make test target, so the guess stays

    def test_makefile_gate_with_its_own_recipe_stays_whole(self):
        self.write("Makefile", "prep:\n\t@true\nverify: prep\n\t@true\n")
        self.run_tool(FORGE, "init")
        self.assertEqual(self.checks()["verify"], "make -s verify")

    def test_package_verify_script_is_the_gate(self):
        self.write("package.json", json.dumps({"scripts": {"verify": "true", "lint": "true"}}))
        self.run_tool(FORGE, "init")
        self.assertEqual(list(self.checks()), ["verify", "forge-check"])

    def test_workspace_root_without_scripts_covers_nothing(self):
        self.write("package.json", "{}")
        self.write("pnpm-workspace.yaml", "packages:\n  - apps/web\n")
        self.write("apps/web/package.json", json.dumps({"scripts": {"typecheck": "true"}}))
        self.run_tool(FORGE, "init")
        self.assertIn("apps-web-typecheck", self.checks())

    def test_workspace_member_uses_the_root_lockfile(self):
        self.write("package.json", "{}")
        self.write("pnpm-lock.yaml")
        self.write("pnpm-workspace.yaml", "packages:\n  - apps/web\n")
        self.write("apps/web/package.json", json.dumps({"scripts": {"typecheck": "true"}}))
        self.run_tool(FORGE, "init")
        self.assertEqual(self.checks()["apps-web-typecheck"], "cd apps/web && pnpm run -s typecheck")

    def test_watch_and_interactive_test_scripts_are_not_checks(self):
        self.write("package.json", json.dumps({"scripts": {"test:watch": "x", "test:ui": "x", "test:unit": "true"}}))
        self.run_tool(FORGE, "init")
        self.assertEqual(list(self.checks()), ["test-unit", "forge-check"])

    def init_with_ci(self, makefile, workflow):
        self.write("Makefile", makefile)
        self.write(".github/workflows/ci.yml", workflow)
        return self.run_tool(FORGE, "init")[1]

    GAP_NOTE = "CI also runs these"

    def test_lists_what_ci_runs_that_no_check_covers(self):
        out = self.init_with_ci("test:\n\t@true\n",
                                "steps:\n  - run: npm ci\n  - run: alembic check\n  - name: types\n    run: uv run pyright\n")
        self.assertIn(self.GAP_NOTE, out)
        self.assertIn("  alembic check\n", out)
        self.assertIn("  uv run pyright\n", out)
        self.assertNotIn("npm ci", out)

    def test_reads_each_line_of_a_run_block(self):
        out = self.init_with_ci("test:\n\t@true\n",
                                "steps:\n  - run: |\n      cd api\n      mypy app\n      # ruff check .\n  - uses: x\n")
        self.assertIn("  mypy app\n", out)
        self.assertNotIn("ruff", out)

    def test_a_continued_line_is_shown_without_its_backslash(self):
        out = self.init_with_ci("test:\n\t@true\n", "steps:\n  - run: |\n      mypy app \\\n        --strict\n")
        self.assertIn("  mypy app\n", out)

    def test_the_same_check_launched_differently_is_covered(self):
        self.write("package.json", json.dumps({"scripts": {"lint": "true", "test": "true"}}))
        self.write("pnpm-lock.yaml")
        self.write(".github/workflows/ci.yml", "steps:\n  - run: npm run lint\n  - run: CI=true pnpm test --coverage\n")
        self.assertNotIn(self.GAP_NOTE, self.run_tool(FORGE, "init")[1])

    def test_a_setup_step_is_not_a_check(self):
        out = self.init_with_ci("test:\n\t@true\n", "steps:\n  - run: pnpm exec playwright install --with-deps chromium\n")
        self.assertNotIn(self.GAP_NOTE, out)

    def test_the_shell_test_builtin_is_not_a_check(self):
        out = self.init_with_ci("lint:\n\t@true\n", "steps:\n  - run: test -f build/app\n")
        self.assertNotIn(self.GAP_NOTE, out)

    def test_a_gate_forge_split_into_parts_is_covered(self):
        out = self.init_with_ci("lint:\n\t@true\nunit:\n\t@true\ncheck: lint unit\n", "steps:\n  - run: make check\n")
        self.assertNotIn(self.GAP_NOTE, out)

    def test_an_ordinary_script_named_check_does_not_hide_gaps(self):
        self.write("package.json", json.dumps({"scripts": {"check": "true", "test": "true"}}))
        self.write(".github/workflows/ci.yml", "steps:\n  - run: uv run pyright\n")
        self.assertIn("  uv run pyright\n", self.run_tool(FORGE, "init")[1])

    def test_a_project_without_workflows_prints_no_note(self):
        self.write("Makefile", "test:\n\t@true\n")
        self.assertNotIn(self.GAP_NOTE, self.run_tool(FORGE, "init")[1])

    def init_on_remote(self, owner, login="me", fork=False):
        self.write("Makefile", "test:\n\t@true\n")
        subprocess.run(["git", "remote", "add", "origin", "https://github.com/x/y.git"], cwd=self.root, check=True)
        self.write(".fake/gh", f'''#!/bin/sh
if [ -z "{login}" ]; then exit 1; fi
if [ "$1" = repo ]; then printf '{owner}\\t{str(fork).lower()}\\n'; exit 0; fi
if [ "$1" = api ]; then echo "{login}"; exit 0; fi
exit 1
''').chmod(0o755)
        self.write(".git/info/exclude", ".fake/\n")
        return self.run_tool(FORGE, "init", env={"PATH": f"{self.root / '.fake'}:/usr/bin:/bin"})[1]

    def ignored(self, name):
        return subprocess.run(["git", "check-ignore", "-q", name], cwd=self.root).returncode == 0

    def test_generated_instruction_files_stay_local_on_someone_elses_repository(self):
        out = self.init_on_remote("some-company")
        self.assertTrue((self.root / "AGENTS.md").exists())
        self.assertTrue(self.ignored("AGENTS.md") and self.ignored("CLAUDE.md"), out)
        self.assertNotIn("Review and commit", out)

    def test_the_setup_folder_stays_local_on_someone_elses_repository(self):
        out = self.init_on_remote("some-company")
        self.assertTrue(self.ignored(".majesty/checks.json"), out)
        self.assertNotIn("Commit it", out)

    def test_agent_leftovers_stay_local_on_someone_elses_repository(self):
        self.init_on_remote("some-company")
        for name in ("GEMINI.md", ".agents/skills/x", ".playwright-mcp/page.yml", ".worktrees/old/a.py"):
            self.assertTrue(self.ignored(name), name)

    def test_agent_leftovers_are_not_hidden_on_your_own_repository(self):
        self.init_on_remote("me")
        for name in ("GEMINI.md", ".agents/skills/x", ".playwright-mcp/page.yml", ".worktrees/old/a.py"):
            self.assertFalse(self.ignored(name), name)

    def test_a_setup_folder_the_project_tracks_is_left_alone(self):
        self.write(".majesty/never-commit", "*.mp4\n")
        subprocess.run(["git", "add", ".majesty/never-commit"], cwd=self.root, check=True)
        self.init_on_remote("some-company")
        self.assertNotIn(".majesty", (self.root / ".git/info/exclude").read_text())

    def test_a_fork_on_your_account_is_not_yours(self):
        out = self.init_on_remote("me", fork=True)
        self.assertTrue(self.ignored("AGENTS.md") and self.ignored(".majesty/checks.json"), out)

    def test_the_setup_folder_can_be_committed_on_your_own_repository(self):
        out = self.init_on_remote("me")
        self.assertFalse(self.ignored(".majesty/checks.json"), out)
        self.assertIn("Commit it", out)

    def test_your_own_untracked_instruction_file_stays_local_there_too(self):
        self.write("CLAUDE.md", "my notes\n")
        self.init_on_remote("some-company")
        self.assertTrue(self.ignored("CLAUDE.md"))

    def test_an_instruction_file_the_project_tracks_is_left_alone(self):
        self.write("AGENTS.md", "theirs\n")
        subprocess.run(["git", "add", "AGENTS.md"], cwd=self.root, check=True)
        self.init_on_remote("some-company")
        self.assertNotIn("AGENTS.md", (self.root / ".git/info/exclude").read_text())
        self.assertIn("CLAUDE.md", (self.root / ".git/info/exclude").read_text())

    def test_instruction_files_can_be_committed_on_your_own_repository(self):
        out = self.init_on_remote("me")
        self.assertFalse(self.ignored("AGENTS.md") or self.ignored("CLAUDE.md"), out)
        self.assertIn("Review and commit", out)

    def test_a_repository_with_no_remote_counts_as_yours(self):
        self.write("Makefile", "test:\n\t@true\n")
        self.run_tool(FORGE, "init")
        self.assertFalse(self.ignored("AGENTS.md"))

    def test_an_owner_that_cannot_be_confirmed_stays_local(self):
        self.init_on_remote("", login="")
        self.assertTrue(self.ignored("AGENTS.md") and self.ignored("CLAUDE.md"))

    def test_unknown_stack_reports_not_verified_instead_of_failing(self):
        code, out = self.run_tool(FORGE, "init")
        self.assertEqual(code, 1)
        self.assertIn("no checks", out)
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1)
        self.assertIn("NOT verified", out)
        self.assertIn("no checks yet", out)
        self.assertNotIn("FAILED", out)
        code, out = self.run_tool(EXCALIBUR, "check")
        self.assertEqual(code, 1)
        self.assertIn("waived", out)

    def test_failing_check_at_setup_becomes_known_debt_and_keeps_running(self):
        # exception: excalibur.new-errors/known-debt
        self.set_lint("src/a.py:10: error old")
        code, out = self.run_tool(FORGE, "init")
        self.assertEqual(code, 0, out)
        self.assertIn("known debt", out)
        self.assertIn("lint", self.checks())
        self.assertIn("lint", self.baseline())
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 0, out)
        self.assertTrue(self.last_line(out).startswith("excalibur: verified, known debt in lint"), out)

    def test_a_random_hash_in_a_known_error_does_not_count_as_new(self):
        self.set_lint("FATAL: panic log written to /tmp/next-panic-44a9787c106c2abda5d824e552fffc95.log")
        self.run_tool(FORGE, "init")
        self.set_lint("FATAL: panic log written to /tmp/next-panic-b8e1f3770aa94c21d06fe3149c7d2a60.log")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 0, out)

    def test_a_random_uuid_in_a_known_error_does_not_count_as_new(self):
        self.set_lint("error in run 550e8400-e29b-41d4-a716-446655440000")
        self.run_tool(FORGE, "init")
        self.set_lint("error in run 7c9e6679-7425-40de-944b-e07fc1f90ae7")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 0, out)

    def test_a_word_made_of_hex_letters_stays_a_word(self):
        self.set_lint("error defaced module")
        self.run_tool(FORGE, "init")
        self.set_lint("error effaced module")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)

    def test_a_check_that_fails_once_at_setup_is_not_debt(self):
        self.write(".gitignore", "seen\n")
        self.write("Makefile", "test:\n\t@test -e seen || { touch seen; echo 'error fetching font'; exit 1; }\n")
        out = self.run_tool(FORGE, "init")[1]
        self.assertIn("failed once and then passed", out)
        self.assertEqual(self.baseline(), {})
        self.assertEqual(self.run_tool(EXCALIBUR, "run")[0], 0)

    def test_moved_lines_do_not_count_as_new_errors(self):
        # rule: excalibur.new-errors
        self.set_lint("src/a.py:10: error old")
        self.run_tool(FORGE, "init")
        self.set_lint("src/a.py:99: error old")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 0, out)

    def test_new_error_on_top_of_debt_blocks_and_shows_only_the_new_one(self):
        self.set_lint("src/a.py:10: error old")
        self.run_tool(FORGE, "init")
        before = self.baseline()
        self.set_lint("src/a.py:10: error old", "src/b.py:3: error fresh")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("error fresh", out)
        self.assertNotIn("error old", out)
        self.assertIn("FAILED: lint", out)
        self.assertEqual(self.baseline(), before)

    def test_one_more_copy_of_a_known_error_counts_as_new(self):
        self.set_lint("error same thing")
        self.run_tool(FORGE, "init")
        self.set_lint("error same thing", "error same thing")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)

    def test_debt_goes_down_by_itself_and_cannot_come_back(self):
        self.set_lint("src/a.py:1: error one", "src/b.py:2: error two")
        self.run_tool(FORGE, "init")
        self.set_lint("src/a.py:1: error one")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 0, out)
        self.assertIn("known debt went down in lint", out)
        self.assertEqual(code, self.run_tool(EXCALIBUR, "check")[0], "shrinking the debt must not make the run stale")
        self.set_lint("src/a.py:1: error one", "src/b.py:2: error two")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("error two", out)

    def test_paid_debt_makes_it_an_ordinary_check(self):
        self.set_lint("src/a.py:1: error old")
        self.run_tool(FORGE, "init")
        self.set_lint()
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 0, out)
        self.assertNotIn("lint", self.baseline())
        self.set_lint("src/a.py:1: error old")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: lint (exit 2)", out)

    def test_accept_records_new_errors_and_the_gate_reports_it_once(self):
        self.set_lint("src/a.py:1: error old")
        self.run_tool(FORGE, "init")
        self.run_tool(EXCALIBUR, "run")
        self.set_lint("src/a.py:1: error old", "src/b.py:2: error fresh")
        code, out = self.run_tool(FORGE, "accept", "lint")
        self.assertEqual(code, 0, out)
        self.assertIn("1 more known", out)
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 0, out)
        self.assertIn("known debt grew in lint", out)
        self.assertNotIn("grew", self.run_tool(EXCALIBUR, "run")[1])

    def set_test(self, *output):
        recipe = "; ".join(f"echo '{line}'" for line in output) + "; exit 4"
        self.write("Makefile", f"test:\n\t@{recipe}\n")

    def test_tool_missing_behind_a_wrapper_is_not_debt_and_not_a_pass(self):
        self.write("Makefile", "test:\n\t@echo 'sh: 1: biome: not found'; exit 1\n")
        out = self.run_tool(FORGE, "init")[1]
        self.assertNotIn("known debt", out)
        self.assertEqual(self.baseline(), {})
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("MISSING: test", out)
        self.assertIn("NOT verified (tools not installed for test)", out)

    def test_uninstalled_dependencies_are_not_debt(self):
        self.write("Makefile", "test:\n\t@echo 'WARN Local package.json exists, but node_modules missing, did you mean to install?'; exit 1\n")
        self.run_tool(FORGE, "init")
        self.assertEqual(self.baseline(), {})

    def test_a_broken_import_in_a_clean_check_still_fails(self):
        self.write("Makefile", "test:\n\t@true\n")
        self.run_tool(FORGE, "init")
        self.write("Makefile", "test:\n\t@echo 'Error: Cannot find module ./gone'; exit 1\n")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: test", out)

    def test_agents_md_ignores_comments_in_code_blocks(self):
        self.write("README.md", "## Install\n\n```bash\n# yt-dlp (keep it fresh)\n```\n")
        self.write("Makefile", "test:\n\t@true\n")
        self.run_tool(FORGE, "init")
        self.assertNotIn("yt-dlp", (self.root / "AGENTS.md").read_text())

    def test_agents_md_reads_a_centered_html_title(self):
        self.write("README.md", '<h1 align="center">Lantern</h1>\n\n```bash\n# not this\n```\n')
        self.write("Makefile", "test:\n\t@true\n")
        self.run_tool(FORGE, "init")
        self.assertIn("Lantern. Read README.md", (self.root / "AGENTS.md").read_text())

    def test_tests_that_cannot_run_are_not_verified_rather_than_debt(self):
        self.set_test("error: could not compile app")
        out = self.run_tool(FORGE, "init")[1]
        self.assertIn("cannot run at all", out)
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("NOT verified (tests cannot run for test)", out)
        self.assertNotIn("FAILED", out)
        self.assertIn("waived", self.run_tool(EXCALIBUR, "check")[1])

    def test_a_new_error_still_blocks_when_tests_cannot_run(self):
        self.set_test("error: could not compile app")
        self.run_tool(FORGE, "init")
        self.set_test("error: could not compile app", "src/a.rs:1: error fresh")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: test", out)

    def test_ordinary_failing_tests_stay_debt(self):
        self.write("Makefile", "lint:\n\t@true\ntest:\n\t@echo 'FAILED tests/test_a.py::test_one'; exit 4\n")
        self.run_tool(FORGE, "init")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 0, out)
        self.assertIn("known debt in test", out)

    def test_nothing_is_verified_when_no_check_passed(self):
        self.set_test("Could not connect to the database")
        self.run_tool(FORGE, "init")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.last_line(out), "excalibur: NOT verified (no check passed, only known debt in test)")
        self.assertNotIn("FAILED", out)
        self.assertIn("waived", self.run_tool(EXCALIBUR, "check")[1])

    def test_a_new_error_still_blocks_when_no_check_passed(self):
        self.set_test("Could not connect to the database")
        self.run_tool(FORGE, "init")
        self.set_test("Could not connect to the database", "src/a.py:1: error fresh")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: test", out)

    def test_debt_still_goes_down_when_no_check_passed(self):
        self.set_test("src/a.py:1: error one", "src/b.py:2: error two")
        self.run_tool(FORGE, "init")
        before = sum(self.baseline()["test"].values())
        self.set_test("src/a.py:1: error one")
        self.run_tool(EXCALIBUR, "run")
        self.assertEqual(sum(self.baseline()["test"].values()), before - 1)

    def test_a_passing_setup_check_does_not_count_as_a_pass(self):
        self.set_test("Could not connect to the database")
        self.run_tool(FORGE, "init")
        self.assertIn("forge-check", self.checks())
        self.assertIn("no check passed", self.last_line(self.run_tool(EXCALIBUR, "run")[1]))

    def test_lint_that_reports_could_not_compile_stays_debt(self):
        self.set_lint("error: could not compile app")
        self.run_tool(FORGE, "init")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 0, out)
        self.assertIn("known debt in lint", out)

    def test_mass_rewording_says_the_baseline_looks_outdated(self):
        self.set_lint("a.py:1: error alpha", "b.py:2: error beta", "c.py:3: error gamma", "d.py:4: error delta")
        self.run_tool(FORGE, "init")
        self.set_lint("a.py:1: problem one error", "b.py:2: problem two error", "c.py:3: problem three error",
                      "d.py:4: problem four error")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("looks outdated", out)
        self.assertIn("Ask the user", out)

    def test_one_new_error_does_not_claim_the_baseline_is_outdated(self):
        self.set_lint("a.py:1: error alpha", "b.py:2: error beta", "c.py:3: error gamma", "d.py:4: error delta")
        self.run_tool(FORGE, "init")
        self.set_lint("a.py:1: error alpha", "b.py:2: error beta", "c.py:3: error gamma", "d.py:4: error delta",
                      "e.py:5: error fresh")
        out = self.run_tool(EXCALIBUR, "run")[1]
        self.assertIn("error fresh", out)
        self.assertNotIn("outdated", out)

    def test_killed_run_fails_and_leaves_the_debt_alone(self):
        self.set_lint("a.py:1: error alpha", "b.py:2: error beta")
        self.run_tool(FORGE, "init")
        before = self.baseline()
        f = self.root / ".majesty" / "checks.json"
        data = json.loads(f.read_text())
        next(c for c in data["checks"] if c["name"] == "lint")["command"] = "echo 'a.py:1: error alpha'; kill -9 $$"
        f.write_text(json.dumps(data))
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: lint", out)
        self.assertEqual(self.baseline(), before)

    def test_debt_lists_each_check_and_how_to_see_it(self):
        self.write("Makefile", "test:\n\t@true\n")
        self.run_tool(FORGE, "init")
        self.assertIn("no known debt", self.run_tool(FORGE, "debt")[1])
        self.set_lint("src/a.py:1: error old")
        self.run_tool(FORGE, "init", "--force")
        out = self.run_tool(FORGE, "debt")[1]
        self.assertIn("lint: 2 lines", out)
        self.assertIn("make -s lint", out)

    def test_init_keeps_a_check_whose_tool_is_missing(self):
        self.write("package.json", json.dumps({"scripts": {"test": "definitely-not-installed"}}))
        self.run_tool(FORGE, "init")
        self.assertEqual(self.checks()["test"], "env CI=1 npm run -s test")
        self.assertNotIn("test", self.baseline())

    def test_forge_check_failing_at_setup_is_known_debt(self):
        self.write("Makefile", "test:\n\t@echo ok\n")
        self.write("tasks/todo.md", "- [x] done item\n" * 2000)
        self.run_tool(FORGE, "init")
        self.assertIn("forge-check", self.baseline())
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 0, out)

    def add_check(self, name, command):
        f = self.root / ".majesty" / "checks.json"
        data = json.loads(f.read_text())
        data["checks"].insert(0, {"name": name, "command": command})
        f.write_text(json.dumps(data))

    def test_later_writes_the_setup_at_once_and_tries_nothing(self):
        self.write("Makefile", "test:\n\t@echo ran >> ran.log\n")
        code, out = self.run_tool(FORGE, "init", "--later")
        self.assertEqual(code, 0, out)
        self.assertIn("none tried yet", out)
        self.assertFalse((self.root / "ran.log").exists())
        marks = {c["name"]: c.get("untried", False) for c in json.loads((self.root / ".majesty/checks.json").read_text())["checks"]}
        self.assertEqual(marks, {"test": True, "forge-check": False})
        self.assertTrue((self.root / "AGENTS.md").exists())

    def test_init_names_each_check_and_its_time_and_leaves_no_mark(self):
        self.write("Makefile", "lint:\n\t@true\ntest:\n\t@true\n")
        out = self.run_tool(FORGE, "init")[1]
        self.assertRegex(out, r"\[1/2\] lint \(make -s lint\) \.\.\. passed in \d+s")
        self.assertRegex(out, r"\[2/2\] test .* passed in \d+s")
        self.assertNotIn("untried", (self.root / ".majesty/checks.json").read_text())

    def test_the_first_gate_run_tries_a_passing_check_and_verifies(self):
        self.write("Makefile", "test:\n\t@true\n")
        self.run_tool(FORGE, "init", "--later")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 0, out)
        self.assertNotIn("untried", (self.root / ".majesty/checks.json").read_text())
        self.assertEqual(self.run_tool(EXCALIBUR, "check")[0], 0)

    def test_the_first_gate_run_records_an_untried_failure_as_debt_and_does_not_verify(self):
        self.write("Makefile", "lint:\n\t@echo 'error: old mess'; exit 1\ntest:\n\t@true\n")
        self.run_tool(FORGE, "init", "--later")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("NOT verified (first try recorded known debt, run again, for lint (2 lines))", out)
        self.assertNotIn("untried", (self.root / ".majesty/checks.json").read_text())
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 0, out)
        self.assertIn("known debt in lint", out)
        self.write("Makefile", "lint:\n\t@echo 'error: old mess'; echo 'error: new one'; exit 1\ntest:\n\t@true\n")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: lint (1 line new", out)

    def test_ctrl_c_keeps_the_setup_and_leaves_the_rest_untried(self):
        self.write("Makefile", "lint:\n\t@true\ntest:\n\t@echo $$$$ > started; exec sleep 60\n")
        # A shell's background job ignores SIGINT and its children inherit that, as under ./verify.
        p = subprocess.Popen([sys.executable, str(FORGE), "init"], cwd=self.root, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True,
                             preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
        for _ in range(200):
            if (self.root / "started").exists() and (self.root / "started").read_text().strip():
                break
            time.sleep(0.05)
        check_pid = int((self.root / "started").read_text())
        p.send_signal(signal.SIGINT)
        out = p.communicate(timeout=30)[0]
        self.assertIn("stopped at test", out)
        marks = {c["name"]: c.get("untried", False) for c in json.loads((self.root / ".majesty/checks.json").read_text())["checks"]}
        self.assertEqual(marks, {"lint": False, "test": True, "forge-check": False})
        self.assertTrue((self.root / "AGENTS.md").exists())
        for _ in range(40):  # the check has its own session, so forge must kill it
            if not Path(f"/proc/{check_pid}/cmdline").exists():
                break
            time.sleep(0.05)
        self.assertFalse(Path(f"/proc/{check_pid}/cmdline").exists(), "the check kept running after Ctrl-C")

    def init_with_a_passing_check(self):
        self.write("Makefile", "test:\n\t@echo ok\n")
        self.run_tool(FORGE, "init")

    def test_missing_tool_is_named_and_is_not_a_pass_or_a_failure(self):
        self.init_with_a_passing_check()
        self.add_check("ghost", "definitely-not-installed --flag")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("MISSING: ghost", out)
        self.assertIn("NOT verified (tools not installed for ghost)", out)
        self.assertNotIn("FAILED", out)

    def test_real_failure_wins_over_a_missing_tool(self):
        self.init_with_a_passing_check()
        self.add_check("ghost", "definitely-not-installed")
        self.add_check("broken", "false")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: broken", out)

    def test_checks_find_tools_in_the_project_venv(self):
        self.init_with_a_passing_check()
        self.add_check("ghost", "ghost-tool")
        self.write(".venv/bin/ghost-tool", "#!/bin/sh\nexit 0\n").chmod(0o755)
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 0, out)

    def test_named_test_scripts_count_when_there_is_no_plain_test_script(self):
        self.write("package.json", json.dumps({"scripts": {"test:retrieval": "x", "tracker": "y"}}))
        code, out = self.run_tool(FORGE, "init")
        self.assertEqual(code, 0, out)
        checks = self.checks()
        self.assertEqual(checks["test-retrieval"], "env CI=1 npm run -s test:retrieval")
        self.assertNotIn("tracker", checks)

    def test_init_does_not_overwrite_without_force(self):
        verify = self.write(".majesty/verify", "mine")
        code, out = self.run_tool(FORGE, "init")
        self.assertEqual(code, 1)
        self.assertEqual(verify.read_text(), "mine")
        self.assertFalse((self.root / ".majesty" / "checks.json").exists())

    def test_force_replaces_an_older_verify_file(self):
        verify = self.write(".majesty/verify", "mine")
        self.write("Makefile", "test:\n\t@true\n")
        self.run_tool(FORGE, "init", "--force")
        self.assertFalse(verify.exists())
        self.assertIn("test", self.checks())

    def test_gate_is_quiet_on_pass_and_names_the_failing_check(self):
        self.write("Makefile", "lint:\n\t@echo lint-noise\ntest:\n\t@echo all good\n")
        self.run_tool(FORGE, "init")
        self.write("Makefile", "lint:\n\t@echo lint-noise\ntest:\n\t@echo boom; exit 4\n")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 1, out)
        self.assertIn("boom", out)
        self.assertIn("FAILED: test (exit 2)", out)  # make reports exit 2 for a failed recipe
        self.assertNotIn("lint-noise", out)
        self.write("Makefile", "lint:\n\t@echo lint-noise\ntest:\n\t@echo all good\n")
        code, out = self.run_tool(EXCALIBUR, "run")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.strip().count("\n"), 0, out)  # one line on success

    def test_check_flags_oversized_instruction_files(self):
        (self.root / "Makefile").write_text("test:\n\t@true\n")
        self.run_tool(FORGE, "init")
        (self.root / "AGENTS.md").write_text("x" * 9000)
        code, out = self.run_tool(FORGE, "check")
        self.assertEqual(code, 1)
        self.assertIn("AGENTS.md is 9,000 bytes", out)
        (self.root / "AGENTS.md").write_text("short")
        code, out = self.run_tool(FORGE, "check")
        self.assertEqual(code, 0, out)

    def test_the_users_preferences_decide_the_personal_rules_in_agents_md(self):
        (self.root / "Makefile").write_text("test:\n\t@true\n")
        self.run_tool(FORGE, "init")
        text = (self.root / "AGENTS.md").read_text()
        self.assertIn("AI attribution", text)
        self.assertIn("long dashes", text)
        (self.root / "AGENTS.md").unlink()
        (self.root / "CLAUDE.md").unlink()
        prefs = Path(self._home.name) / ".majesty" / "preferences.json"
        prefs.parent.mkdir(exist_ok=True)
        prefs.write_text('{"attribution": "allow", "writing_rules": false}')
        self.run_tool(FORGE, "init", "--force")
        text = (self.root / "AGENTS.md").read_text()
        self.assertNotIn("AI attribution", text)
        self.assertNotIn("long dashes", text)
        self.assertIn("Never append status", text)

    def test_init_installs_the_attribution_hook_and_check_requires_it(self):
        (self.root / "Makefile").write_text("test:\n\t@true\n")
        self.run_tool(FORGE, "init")
        self.assertIn("heraldry strip", (self.root / ".git/hooks/commit-msg").read_text())
        self.assertEqual(self.run_tool(FORGE, "check")[0], 0)
        (self.root / ".git/hooks/commit-msg").unlink()
        code, out = self.run_tool(FORGE, "check")
        self.assertEqual(code, 1)
        self.assertIn("commit-msg hook", out)

    def test_check_includes_the_docs_traceability(self):
        (self.root / "Makefile").write_text("test:\n\t@true\n")
        self.run_tool(FORGE, "init")
        (self.root / "docs").mkdir()
        (self.root / "docs" / "documentation-map.md").write_text("# Map\n\nSee FR-001.\n")
        code, out = self.run_tool(FORGE, "check")
        self.assertEqual(code, 1)
        self.assertIn("docs. documentation-map.md references FR-001", out)

    def test_check_budgets_the_todo_file(self):
        (self.root / "Makefile").write_text("test:\n\t@true\n")
        self.run_tool(FORGE, "init")
        (self.root / "tasks").mkdir()
        (self.root / "tasks" / "todo.md").write_text("- [x] done item\n" * 2000)
        code, out = self.run_tool(FORGE, "check")
        self.assertEqual(code, 1)
        self.assertIn("regent archive", out)
        # open work over the budget keeps its structure: only finished work counts
        for open_work in ("# List\n\n## Open\n\n" + "- [ ] open item, details here\n" * 700,
                          "# List\n\n```md\n- [x] an example\n```\n" + "- [ ] open item, details here\n" * 700):
            (self.root / "tasks" / "todo.md").write_text(open_work)
            code, out = self.run_tool(FORGE, "check")
            self.assertNotIn("tasks/todo.md is", out)
        (self.root / "tasks" / "todo.md").write_text("# List\n\n```sh\nmake\n" + "- [x] done item\n" * 2000)
        code, out = self.run_tool(FORGE, "check")
        self.assertIn("left open", out)

    def test_init_excludes_tasks_and_writes_a_short_agents_md(self):
        (self.root / "Makefile").write_text("test:\n\t@true\n")
        (self.root / "tasks").mkdir()
        (self.root / "tasks" / "todo.md").write_text("- [ ] T01: start\n")
        code, out = self.run_tool(FORGE, "check")
        self.assertIn("tasks/ is neither ignored nor tracked", out)
        self.run_tool(FORGE, "init")
        self.assertIn("tasks/", (self.root / ".git" / "info" / "exclude").read_text())
        agents = (self.root / "AGENTS.md").read_text()
        self.assertIn("`make -s test` runs the test check.", agents)
        self.assertIn("regent brief", agents)
        self.assertLess(len(agents.encode()), 8192)
        self.assertEqual((self.root / "CLAUDE.md").read_text(), "@AGENTS.md\n")
        code, out = self.run_tool(FORGE, "check")
        self.assertEqual(code, 0, out)

    def test_init_leaves_existing_instructions_and_tracked_tasks_alone(self):
        (self.root / "AGENTS.md").write_text("mine\n")
        (self.root / "tasks").mkdir()
        (self.root / "tasks" / "notes.md").write_text("shared\n")
        subprocess.run(["git", "add", "tasks"], cwd=self.root, check=True)
        self.run_tool(FORGE, "init")
        self.assertEqual((self.root / "AGENTS.md").read_text(), "mine\n")
        self.assertNotIn("tasks/", (self.root / ".git" / "info" / "exclude").read_text())

    def test_check_fails_on_a_task_done_before_its_dependency(self):
        (self.root / "Makefile").write_text("test:\n\t@true\n")
        self.run_tool(FORGE, "init")
        (self.root / "tasks").mkdir(exist_ok=True)
        (self.root / "tasks" / "todo.md").write_text("- [ ] T01: base\n- [x] T02: top. Depends on T01.\n")
        code, out = self.run_tool(FORGE, "check")
        self.assertEqual(code, 1)
        self.assertIn("tasks. T02 is checked but depends on T01", out)

    def test_check_requires_a_verify_command(self):
        code, out = self.run_tool(FORGE, "check")
        self.assertEqual(code, 1)
        self.assertIn("no verify command", out)


if __name__ == "__main__":
    unittest.main()
