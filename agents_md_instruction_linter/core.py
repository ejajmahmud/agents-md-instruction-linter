"""Core markdown analyzer for AGENTS.md / CLAUDE.md contradictions, paths, commands, and bloat."""
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple


HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
FENCE_RE = re.compile(r"^```([A-Za-z0-9_-]*)\s*$")
MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
BACKTICK_RE = re.compile(r"`([^`\n]+)`")

TOOL_GROUPS: Dict[str, Tuple[str, ...]] = {
    "js_pkg_manager": ("npm", "pnpm", "yarn", "bun"),
    "py_env_manager": ("uv", "poetry", "pipenv", "conda", "pip"),
    "py_test_runner": ("pytest", "unittest", "nose2"),
    "py_formatter": ("ruff", "black", "yapf", "autopep8"),
    "js_test_runner": ("vitest", "jest", "mocha", "ava"),
}

DANGEROUS_CMD_PATTERNS: Tuple[Tuple[str, str], ...] = (
    (r"\brm\s+-rf\s+[/~*]", "DANGEROUS_RM_RF"),
    (r"--no-verify\b", "UNSAFE_NO_VERIFY"),
    (r"\bgit\s+push\s+--force\b|\bgit\s+push\s+-f\b", "UNSAFE_FORCE_PUSH"),
    (r"\bcurl\b[^|\n]*\|\s*(?:bash|sh)\b", "UNSAFE_PIPE_TO_SHELL"),
)

KNOWN_FILE_EXTS = (
    ".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".yaml", ".yml",
    ".toml", ".md", ".sh", ".ps1", ".sql", ".go", ".rs", ".ini", ".cfg",
)


class InstructionLintError(ValueError):
    """Raised when instruction file inputs or configuration are invalid."""


@dataclass(frozen=True)
class InstructionFinding:
    """Single lint finding inside an AGENTS.md / CLAUDE.md document."""

    code: str
    severity: str  # error | warning
    line: int
    section: str
    message: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "line": self.line,
            "section": self.section,
            "message": self.message,
        }


@dataclass(frozen=True)
class SectionMetrics:
    """Token and line breakdown per markdown heading section."""

    heading: str
    line: int
    token_estimate: int
    line_count: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "heading": self.heading,
            "line": self.line,
            "token_estimate": self.token_estimate,
            "line_count": self.line_count,
        }


@dataclass(frozen=True)
class InstructionLintReport:
    """Complete audit report for an AGENTS.md / CLAUDE.md instruction file."""

    valid: bool
    total_tokens: int
    token_budget: int
    error_count: int
    warning_count: int
    sections: Tuple[SectionMetrics, ...]
    findings: Tuple[InstructionFinding, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "total_tokens": self.total_tokens,
            "token_budget": self.token_budget,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "sections": [s.to_dict() for s in self.sections],
            "findings": [f.to_dict() for f in self.findings],
        }


def estimate_tokens(text: str) -> int:
    """Deterministic subword-approximated token estimator for markdown text."""
    if not text:
        return 0
    words = len(re.findall(r"\S+", text))
    chars_est = math.ceil(len(text) / 4.0)
    return max(words, int(round(0.6 * words + 0.4 * chars_est)))


def _norm_repo_path(p: str) -> str:
    cleaned = p.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.rstrip("/")


def _looks_like_repo_path(token: str) -> bool:
    t = token.strip()
    if not t or " " in t or "://" in t or t.startswith(("-", "$", "#", "http", "mailto:")):
        return False
    if "*" in t or "{" in t or "<" in t or ">" in t:
        return False
    if t.startswith("/") and not t.startswith("/dev/"):
        return False
    if "/" in t:
        return not t.endswith("/") or len(t) > 2
    return any(t.endswith(ext) for ext in KNOWN_FILE_EXTS)


def _extract_repo_tree(repo_files: Optional[Iterable[str]], repo_root: Optional[str]) -> Optional[Set[str]]:
    if repo_files is not None:
        normalized: Set[str] = set()
        for f in repo_files:
            nf = _norm_repo_path(str(f))
            if nf:
                normalized.add(nf)
                parts = nf.split("/")
                for k in range(1, len(parts)):
                    normalized.add("/".join(parts[:k]))
        return normalized
    if repo_root is not None:
        root = Path(repo_root)
        if not root.exists() or not root.is_dir():
            raise InstructionLintError(f"repo_root does not exist or is not a directory: {repo_root!r}")
        normalized = set()
        for p in root.rglob("*"):
            rel = _norm_repo_path(str(p.relative_to(root)))
            if rel and not rel.startswith(".git"):
                normalized.add(rel)
        return normalized
    return None


def _detect_polarity(line_lower: str) -> Optional[str]:
    if re.search(r"\b(never|do not|don't|avoid|forbid|prohibit|must not)\b", line_lower):
        return "forbid"
    if re.search(r"\b(always|must|use|prefer|run|require)\b", line_lower):
        return "prefer"
    return None


def lint_agents_markdown(
    content: str,
    repo_files: Optional[Iterable[str]] = None,
    repo_root: Optional[str] = None,
    available_scripts: Optional[Sequence[str]] = None,
    make_targets: Optional[Sequence[str]] = None,
    token_budget: int = 2500,
    max_section_tokens: int = 900,
) -> InstructionLintReport:
    """Audit AGENTS.md / CLAUDE.md text for contradictions, broken paths, bad commands, and bloat."""
    if not isinstance(content, str) or not content.strip():
        raise InstructionLintError("Instruction markdown content must be a non-empty string")
    if token_budget <= 0 or max_section_tokens <= 0:
        raise InstructionLintError("token_budget and max_section_tokens must be > 0")

    known_paths = _extract_repo_tree(repo_files, repo_root)
    known_scripts = {s.strip() for s in (available_scripts or []) if s.strip()} if available_scripts is not None else None
    known_targets = {t.strip() for t in (make_targets or []) if t.strip()} if make_targets is not None else None

    lines = content.splitlines()
    findings: List[InstructionFinding] = []
    sections: List[SectionMetrics] = []

    curr_heading = "(root)"
    curr_heading_line = 1
    curr_lines: List[str] = []

    in_fence = False
    fence_lang = ""
    fence_lines: List[Tuple[int, str]] = []

    # Track directive tool usage & polarity for contradiction analysis
    group_uses: Dict[str, Dict[str, List[Tuple[int, str, str]]]] = {}
    tool_polarities: Dict[str, Dict[str, List[Tuple[int, str]]]] = {}
    seen_paragraphs: Dict[str, int] = {}
    para_buf: List[str] = []
    para_start = 1

    def flush_section() -> None:
        sec_text = "\n".join(curr_lines)
        tok = estimate_tokens(sec_text)
        sections.append(SectionMetrics(curr_heading, curr_heading_line, tok, len(curr_lines)))
        if tok > max_section_tokens:
            findings.append(
                InstructionFinding(
                    "SECTION_TOKEN_BLOAT",
                    "warning",
                    curr_heading_line,
                    curr_heading,
                    f"Section '{curr_heading}' uses ~{tok} tokens (exceeds {max_section_tokens})",
                )
            )

    def flush_paragraph() -> None:
        nonlocal para_buf
        if not para_buf:
            return
        norm_p = re.sub(r"\s+", " ", " ".join(para_buf)).strip().lower()
        if len(norm_p) >= 60:
            if norm_p in seen_paragraphs:
                findings.append(
                    InstructionFinding(
                        "DUPLICATE_DIRECTIVE_BLOCK",
                        "warning",
                        para_start,
                        curr_heading,
                        f"Paragraph duplicates content from line {seen_paragraphs[norm_p]}",
                    )
                )
            else:
                seen_paragraphs[norm_p] = para_start
        para_buf = []

    def check_command_line(lineno: int, cmd: str) -> None:
        stripped = cmd.strip()
        if not stripped or stripped.startswith("#"):
            return
        for pat, code in DANGEROUS_CMD_PATTERNS:
            if re.search(pat, stripped, re.IGNORECASE):
                findings.append(
                    InstructionFinding(
                        code,
                        "error",
                        lineno,
                        curr_heading,
                        f"Dangerous unguarded command directive: {stripped!r}",
                    )
                )
        if known_scripts is not None:
            m_pkg = re.match(r"^(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?([A-Za-z0-9:_-]+)", stripped)
            if m_pkg:
                script = m_pkg.group(1)
                builtin_cmds = {"install", "ci", "add", "remove", "init", "exec", "dlx", "run", "test"}
                # Validate 'run <script>' strictly, or non-builtin subcommand
                if stripped.split()[1] == "run" or script not in builtin_cmds:
                    if script not in known_scripts:
                        findings.append(
                            InstructionFinding(
                                "UNVERIFIED_PACKAGE_SCRIPT",
                                "error",
                                lineno,
                                curr_heading,
                                f"Command references script '{script}' not found in available_scripts",
                            )
                        )
        if known_targets is not None:
            m_make = re.match(r"^make\s+([A-Za-z0-9_.-]+)", stripped)
            if m_make:
                tgt = m_make.group(1)
                if tgt not in known_targets:
                    findings.append(
                        InstructionFinding(
                            "UNVERIFIED_MAKE_TARGET",
                            "error",
                            lineno,
                            curr_heading,
                            f"Command references Makefile target '{tgt}' not in make_targets",
                        )
                    )
        if known_paths is not None:
            m_script = re.match(r"^(?:python3?|bash|sh|node|tsx)\s+([^\s;|&]+)", stripped)
            if m_script:
                candidate = _norm_repo_path(m_script.group(1).strip("'\""))
                if _looks_like_repo_path(candidate) and candidate not in known_paths:
                    findings.append(
                        InstructionFinding(
                            "UNVERIFIED_COMMAND_PATH",
                            "error",
                            lineno,
                            curr_heading,
                            f"Command invokes missing script path '{candidate}'",
                        )
                    )

    for idx, raw_line in enumerate(lines, start=1):
        fence_match = FENCE_RE.match(raw_line.strip())
        if fence_match:
            if not in_fence:
                flush_paragraph()
                in_fence = True
                fence_lang = fence_match.group(1).lower()
                fence_lines = []
            else:
                if fence_lang in {"", "bash", "sh", "zsh", "shell", "powershell", "ps1"}:
                    for fline_no, fline_txt in fence_lines:
                        check_command_line(fline_no, fline_txt)
                in_fence = False
                fence_lang = ""
                fence_lines = []
            curr_lines.append(raw_line)
            continue

        if in_fence:
            fence_lines.append((idx, raw_line))
            curr_lines.append(raw_line)
            continue

        h_match = HEADING_RE.match(raw_line)
        if h_match:
            flush_paragraph()
            if curr_lines:
                flush_section()
            curr_heading = h_match.group(2).strip()
            curr_heading_line = idx
            curr_lines = [raw_line]
            continue

        curr_lines.append(raw_line)
        if not raw_line.strip():
            flush_paragraph()
        else:
            if not para_buf:
                para_start = idx
            para_buf.append(raw_line.strip())

        # Check path references in markdown links and backticks
        if known_paths is not None:
            candidates: List[str] = []
            for link in MD_LINK_RE.findall(raw_line):
                candidates.append(link.split("#")[0].split("?")[0])
            for bt in BACKTICK_RE.findall(raw_line):
                first_tok = bt.strip().split()[0] if bt.strip() else ""
                if _looks_like_repo_path(bt):
                    candidates.append(bt)
                elif first_tok in {"python", "python3", "bash", "sh", "node", "npm", "pnpm", "yarn", "bun", "make"}:
                    check_command_line(idx, bt)
            for cand in candidates:
                if _looks_like_repo_path(cand):
                    norm_c = _norm_repo_path(cand)
                    if norm_c not in known_paths:
                        findings.append(
                            InstructionFinding(
                                "BROKEN_PATH_REFERENCE",
                                "error",
                                idx,
                                curr_heading,
                                f"Referenced repo path '{norm_c}' does not exist",
                            )
                        )
        else:
            for bt in BACKTICK_RE.findall(raw_line):
                first_tok = bt.strip().split()[0] if bt.strip() else ""
                if first_tok in {"python", "python3", "bash", "sh", "node", "npm", "pnpm", "yarn", "bun", "make", "rm", "git", "curl"}:
                    check_command_line(idx, bt)

        # Directive polarity and ecosystem tracking (clause-level so "Never use X; use Y" splits cleanly)
        for clause in re.split(r"[;.]\s*", raw_line):
            low = clause.lower()
            pol = _detect_polarity(low)
            if pol is None:
                continue
            for grp, tools in TOOL_GROUPS.items():
                for tool in tools:
                    if re.search(rf"\b{re.escape(tool)}\b", low):
                        if pol == "prefer":
                            group_uses.setdefault(grp, {}).setdefault(tool, []).append((idx, curr_heading, raw_line.strip()))
                        tool_polarities.setdefault(tool, {}).setdefault(pol, []).append((idx, curr_heading))

    flush_paragraph()
    if curr_lines:
        flush_section()

    # Cross-section contradictions: same tool both preferred and forbidden
    for tool, pol_map in sorted(tool_polarities.items()):
        if "prefer" in pol_map and "forbid" in pol_map:
            p_line, p_sec = pol_map["prefer"][0]
            f_line, f_sec = pol_map["forbid"][0]
            findings.append(
                InstructionFinding(
                    "DIRECTIVE_POLARITY_CONFLICT",
                    "error",
                    f_line,
                    f_sec,
                    f"Tool '{tool}' is required/preferred at line {p_line} ({p_sec}) but forbidden at line {f_line} ({f_sec})",
                )
            )

    # Ecosystem contradiction: two mutually exclusive tools both preferred in same category
    for grp, tool_map in sorted(group_uses.items()):
        if len(tool_map) > 1:
            tools_str = ", ".join(sorted(tool_map.keys()))
            first_tool = sorted(tool_map.keys())[0]
            line_no, sec, _ = tool_map[first_tool][0]
            findings.append(
                InstructionFinding(
                    "ECOSYSTEM_TOOL_CONFLICT",
                    "error",
                    line_no,
                    sec,
                    f"Conflicting {grp} tools preferred across directives: {tools_str}",
                )
            )

    total_tokens = estimate_tokens(content)
    if total_tokens > token_budget:
        findings.append(
            InstructionFinding(
                "TOTAL_TOKEN_BUDGET_EXCEEDED",
                "warning",
                1,
                "(document)",
                f"Total estimated tokens (~{total_tokens}) exceeds budget ({token_budget})",
            )
        )

    findings.sort(key=lambda f: (f.line, f.code))
    error_count = sum(1 for f in findings if f.severity == "error")
    warning_count = sum(1 for f in findings if f.severity == "warning")
    return InstructionLintReport(
        valid=(error_count == 0),
        total_tokens=total_tokens,
        token_budget=token_budget,
        error_count=error_count,
        warning_count=warning_count,
        sections=tuple(sections),
        findings=tuple(findings),
    )
