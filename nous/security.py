"""Credential scanning for Nous. Standalone — no dependencies on other nous modules."""

import re
from pathlib import Path


SECRET_PATTERNS = [
    ("AWS Access Key", r"AKIA[0-9A-Z]{16}"),
    ("AWS Secret Key", r"(?i)aws_secret_access_key\s*[=:]\s*\S+"),
    ("GitHub Token", r"gh[pousr]_[A-Za-z0-9_]{36,}"),
    ("GitLab Token", r"glpat-[A-Za-z0-9\-]{20,}"),
    ("Google API Key", r"AIza[0-9A-Za-z\-_]{35}"),
    ("Google OAuth Secret", r"GOCSPX-[A-Za-z0-9\-_]{28,}"),
    ("Slack Token", r"xox[bporas]-[A-Za-z0-9\-]+"),
    ("Private Key Header", r"-----BEGIN\s+(RSA|EC|DSA|OPENSSH|PGP)\s+PRIVATE\s+KEY-----"),
    ("Generic Token Assignment", r"(?i)(token|secret|password|api_key|apikey)\s*[=:]\s*['\"][A-Za-z0-9+/=\-_]{20,}['\"]"),
    ("URL Credentials", r"://[^/\s:]+:[^/\s@]+@"),
    ("OpenAI API Key", r"sk-[A-Za-z0-9]{20,}"),
    ("Hugging Face Token", r"hf_[A-Za-z0-9]{20,}"),
    ("Red Hat Registry Token", r"(?i)registry\.redhat\.io.*token\s*[=:]\s*\S+"),
    ("Bearer Token Header", r"(?i)authorization:\s*bearer\s+[A-Za-z0-9\-._~+/]+=*"),
    ("Base64 Encoded Secret", r"(?i)(password|secret|token)\s*[=:]\s*[A-Za-z0-9+/]{40,}={0,2}"),
]

_COMPILED = [(name, re.compile(pattern)) for name, pattern in SECRET_PATTERNS]


def scan_for_secrets(text: str) -> list[tuple[str, int, str]]:
    """Scan text for credential patterns.

    Returns list of (pattern_name, line_number, matched_snippet).
    """
    findings = []
    for i, line in enumerate(text.splitlines(), 1):
        for name, regex in _COMPILED:
            match = regex.search(line)
            if match:
                snippet = match.group(0)
                if len(snippet) > 60:
                    snippet = snippet[:57] + "..."
                findings.append((name, i, snippet))
    return findings


def scan_file(filepath: Path) -> list[tuple[Path, str, int, str]]:
    """Scan a single file for secrets.

    Returns list of (filepath, pattern_name, line_number, snippet).
    """
    try:
        text = filepath.read_text(encoding="utf-8")
    except Exception:
        return []
    return [(filepath, name, line, snippet) for name, line, snippet in scan_for_secrets(text)]


def run_check(root: Path) -> list[tuple[Path, str, int, str]]:
    """Audit all markdown docs under standard brain directories for credentials.

    Returns all findings. Caller decides how to display/exit.
    """
    all_findings = []
    scan_dirs = ["projects", "tasks", "research", "reviews", "shared"]

    for dirname in scan_dirs:
        scan_dir = root / dirname
        if not scan_dir.is_dir():
            continue
        for md_file in scan_dir.rglob("*.md"):
            all_findings.extend(scan_file(md_file))

    return all_findings
