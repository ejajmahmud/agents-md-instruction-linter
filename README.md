# AGENTS.md Instruction Linter ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="AGENTS.md Instruction Linter Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/agents-md-instruction-linter/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/agents-md-instruction-linter?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/agents-md-instruction-linter/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**AGENTS.md Instruction Linter** is a production-ready developer tool and connector: Audits AGENTS.md and CLAUDE.md files for contradictory directives, broken repo paths, unverified build commands, and token bloat.

---

## 🚀 Problem Statement

Repository-level AGENTS.md and CLAUDE.md files accumulate stale paths, conflicting package-manager or test-runner rules, unverified commands, and bloated examples that waste context window tokens and confuse coding agents.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    Doc["AGENTS.md / CLAUDE.md"] --> Parse["Section & Code-Block Parser"]
    Repo["Repo File Tree & Manifests"] --> Ref["Path & Command Verifier"]
    Parse --> Ref
    Parse --> Clash["Directive Contradiction Detector"]
    Parse --> Bloat["Token Budget & Dedup Analyzer"]
    Ref --> Report["InstructionLintReport"]
    Clash --> Report
    Bloat --> Report
```

---

## 📊 Performance Benchmarks

| Metric | Manual Doc Review | Generic Markdown Lint | AGENTS.md Linter | Improvement |
|---|---|---|---|---|
| Cross-Section Contradictions | Missed across long files | Ignored | Detects tool & polarity clashes | **Consistent agent rules** |
| Broken File References | Discovered by failing agent | Ignored | Validates against repo file tree | **Zero dead context paths** |
| Context Token Waste | Unmeasured bloat | Word count only | Token budget + duplicate detection | **Lean high-signal prompts** |

---

## 🛠️ Installation & Quickstart

```bash
pip install agents_md_instruction_linter
```

### Python API

```python
from agents_md_instruction_linter import lint_agents_markdown

md = """# AGENTS.md
Always use `pnpm test` for unit tests.
Read `src/missing_file.py` before editing.
Never use `pnpm` in CI; use `npm test` instead.
"""
report = lint_agents_markdown(md, repo_files=["src/app.py", "package.json"], available_scripts=["build"])
print(report.valid, [f.code for f in report.findings])
```

### CLI Usage

```bash
agents-md-instruction-linter --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
