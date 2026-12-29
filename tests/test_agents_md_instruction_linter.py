import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from agents_md_instruction_linter import InstructionLintError, estimate_tokens, lint_agents_markdown
from agents_md_instruction_linter.cli import main


class TestAgentsMdInstructionLinter(unittest.TestCase):
    def test_clean_instruction_file_passes(self):
        md = (
            "# AGENTS.md\n\n"
            "## Workflow\n"
            "Always run `pytest` via `uv run pytest`.\n"
            "See `src/main.py` for entrypoint details.\n"
        )
        rep = lint_agents_markdown(md, repo_files=["src/main.py", "pyproject.toml"])
        self.assertTrue(rep.valid)
        self.assertEqual(rep.error_count, 0)
        self.assertGreater(rep.total_tokens, 5)

    def test_detects_polarity_and_ecosystem_contradictions(self):
        md = (
            "# AGENTS.md\n"
            "Always use `pnpm` for installs.\n"
            "Never use `pnpm` in automated runs; use `npm` instead.\n"
        )
        rep = lint_agents_markdown(md)
        self.assertFalse(rep.valid)
        codes = {f.code for f in rep.findings}
        self.assertIn("DIRECTIVE_POLARITY_CONFLICT", codes)
        self.assertIn("ECOSYSTEM_TOOL_CONFLICT", codes)

    def test_detects_broken_paths_and_unverified_commands(self):
        md = (
            "# AGENTS.md\n"
            "Read `src/ghost.py` and [doc](docs/missing.md).\n"
            "```bash\n"
            "npm run nonexistent\n"
            "python tools/missing_script.py\n"
            "```\n"
        )
        rep = lint_agents_markdown(
            md,
            repo_files=["src/real.py"],
            available_scripts=["build"],
        )
        self.assertFalse(rep.valid)
        codes = {f.code for f in rep.findings}
        self.assertIn("BROKEN_PATH_REFERENCE", codes)
        self.assertIn("UNVERIFIED_PACKAGE_SCRIPT", codes)
        self.assertIn("UNVERIFIED_COMMAND_PATH", codes)

    def test_detects_token_bloat_and_duplicate_paragraphs(self):
        para = "Always verify every schema change with deterministic unit tests before opening a pull request."
        md = f"# AGENTS.md\n\n## Sec1\n{para}\n\n## Sec2\n{para}\n"
        rep = lint_agents_markdown(md, token_budget=15, max_section_tokens=10)
        codes = {f.code for f in rep.findings}
        self.assertIn("DUPLICATE_DIRECTIVE_BLOCK", codes)
        self.assertIn("TOTAL_TOKEN_BUDGET_EXCEEDED", codes)
        self.assertIn("SECTION_TOKEN_BLOAT", codes)
        self.assertGreater(estimate_tokens(md), 15)

    def test_invalid_inputs_raise_error(self):
        with self.assertRaises(InstructionLintError):
            lint_agents_markdown("   ")
        with self.assertRaises(InstructionLintError):
            lint_agents_markdown("# Hi", token_budget=0)

    def test_cli_demo_and_input_modes(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--demo", "--json"])
        self.assertEqual(rc, 0)
        demo_out = json.loads(buf.getvalue())
        self.assertFalse(demo_out["valid"])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("x = 1\n", encoding="utf-8")
            md_path = root / "AGENTS.md"
            md_path.write_text("# AGENTS\nCheck `app.py` before edits.\n", encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                rc2 = main(["--input", str(md_path), "--repo-root", str(root), "--json"])
            self.assertEqual(rc2, 0)
            self.assertTrue(json.loads(out.getvalue())["valid"])


if __name__ == "__main__":
    unittest.main()
