"""CLI entrypoint for agents-md-instruction-linter."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .core import InstructionLintError, lint_agents_markdown


def _demo_payload() -> Dict[str, Any]:
    md = (
        "# AGENTS.md\n\n"
        "## Setup\n"
        "Always use `pnpm install` and run `pnpm run test:unit`.\n"
        "Inspect `src/core/auth.py` before modifying tokens.\n\n"
        "## CI Rules\n"
        "Never use `pnpm` in CI; always run `npm test` instead.\n"
        "```bash\n"
        "python scripts/nonexistent_check.py\n"
        "```\n"
    )
    return {
        "content": md,
        "repo_files": ["package.json", "src/app.py"],
        "available_scripts": ["build", "lint"],
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agents-md-instruction-linter",
        description="Lint AGENTS.md / CLAUDE.md files for contradictions, broken paths, commands, and token bloat.",
    )
    parser.add_argument("--demo", action="store_true", help="Run built-in instruction lint demo")
    parser.add_argument("--input", type=str, help="Path to AGENTS.md/CLAUDE.md or JSON bundle")
    parser.add_argument("--repo-root", type=str, help="Optional repo root directory for path verification")
    parser.add_argument("--token-budget", type=int, default=2500, help="Max token budget before warning")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    if args.demo:
        d = _demo_payload()
        rep = lint_agents_markdown(
            d["content"],
            repo_files=d["repo_files"],
            available_scripts=d["available_scripts"],
            token_budget=args.token_budget,
        ).to_dict()
        if args.json:
            print(json.dumps({"demo": True, **rep}, indent=2))
        else:
            print(f"demo valid={rep['valid']} errors={rep['error_count']} warnings={rep['warning_count']}")
        return 0

    if not args.input:
        parser.error("Provide --input <path> or --demo")

    try:
        in_path = Path(args.input)
        raw_text = in_path.read_text(encoding="utf-8")
        if in_path.suffix.lower() == ".json":
            data = json.loads(raw_text)
            rep_obj = lint_agents_markdown(
                data["content"],
                repo_files=data.get("repo_files"),
                repo_root=args.repo_root or data.get("repo_root"),
                available_scripts=data.get("available_scripts"),
                make_targets=data.get("make_targets"),
                token_budget=args.token_budget,
            )
        else:
            rep_obj = lint_agents_markdown(
                raw_text,
                repo_root=args.repo_root,
                token_budget=args.token_budget,
            )
    except (OSError, KeyError, json.JSONDecodeError, InstructionLintError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2

    out = rep_obj.to_dict()
    if args.json:
        print(json.dumps(out, indent=2))
    else:
        print(f"valid={out['valid']} tokens={out['total_tokens']} errors={out['error_count']} warnings={out['warning_count']}")
    return 0 if rep_obj.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
