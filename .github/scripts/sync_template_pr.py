#!/usr/bin/env python3
"""Create a GitHub-signed commit, open a PR, and enable auto-merge for template sync.

Notes/Architectural Intent:
    ``TheTrueSCU/hexastack-template`` enforces ``required_signatures: true`` on ``main``.
    Commits created locally by ``peter-evans/create-pull-request`` are unsigned and
    therefore blocked by branch protection. This script uses GitHub's GraphQL
    ``createCommitOnBranch`` mutation via ``gh`` so commits are cryptographically
    signed by GitHub without requiring a separate GPG signing key secret, then opens
    (or reuses) the sync PR and enables squash auto-merge.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path

_VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9.]+)?$")
_SYNC_FILES = ("pyproject.toml", "uv.lock")
_CREATE_COMMIT_MUTATION = """
mutation($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) {
    commit {
      oid
      url
    }
  }
}
"""


def _run_gh(args: list[str], *, stdin_text: str | None = None) -> str:
    """Execute a ``gh`` CLI command and return stripped stdout.

    Args:
        args: Command arguments excluding the leading ``gh``.
        stdin_text: Optional UTF-8 payload passed on standard input.

    Returns:
        Stripped standard output from ``gh``.

    Raises:
        RuntimeError: If the ``gh`` command exits with a non-zero status.

    Notes/Architectural Intent:
        Uses argument lists (no shell) so branch names, titles, and PR bodies are
        never interpreted by a shell.
    """
    result = subprocess.run(
        ["gh", *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        msg = f"gh {' '.join(args)} failed (exit {result.returncode}): {detail}"
        raise RuntimeError(msg)
    return result.stdout.strip()


def _ensure_branch(repo: str, branch: str) -> str:
    """Ensure ``branch`` exists on ``repo`` and return its current commit OID.

    Args:
        repo: Target repository in ``owner/name`` format.
        branch: Branch name to look up or create from ``main``.

    Returns:
        The 40-character commit SHA at the tip of ``branch``.

    Raises:
        RuntimeError: If querying ``main`` or creating the branch fails.

    Notes/Architectural Intent:
        Reuses an existing branch HEAD on workflow reruns so ``expectedHeadOid``
        matches the remote ref during ``createCommitOnBranch``.
    """
    try:
        return _run_gh(
            ["api", f"repos/{repo}/git/ref/heads/{branch}", "-q", ".object.sha"]
        )
    except RuntimeError:
        main_oid = _run_gh(
            ["api", f"repos/{repo}/git/ref/heads/main", "-q", ".object.sha"]
        )
        _run_gh(
            [
                "api",
                "--method",
                "POST",
                f"repos/{repo}/git/refs",
                "-f",
                f"ref=refs/heads/{branch}",
                "-f",
                f"sha={main_oid}",
            ]
        )
        return main_oid


def _create_signed_commit(
    repo: str,
    branch: str,
    expected_head_oid: str,
    headline: str,
    template_dir: Path,
) -> str:
    """Create a GitHub-signed commit with updated sync files on ``branch``.

    Args:
        repo: Target repository in ``owner/name`` format.
        branch: Branch name to commit onto.
        expected_head_oid: Current HEAD commit SHA of ``branch``.
        headline: Commit message headline.
        template_dir: Path to the checked-out template repository.

    Returns:
        URL of the newly created signed commit.

    Raises:
        FileNotFoundError: If a required sync file is missing from ``template_dir``.
        RuntimeError: If the GraphQL mutation fails.

    Notes/Architectural Intent:
        Encodes each file in ``_SYNC_FILES`` as base64 and sends them in a single
        atomic GraphQL mutation so GitHub signs the commit server-side.
    """
    additions = []
    for rel in _SYNC_FILES:
        file_path = template_dir / rel
        if not file_path.is_file():
            msg = f"Expected sync file not found: {file_path}"
            raise FileNotFoundError(msg)
        encoded = base64.b64encode(file_path.read_bytes()).decode("ascii")
        additions.append({"path": rel, "contents": encoded})

    payload = json.dumps(
        {
            "query": _CREATE_COMMIT_MUTATION,
            "variables": {
                "input": {
                    "branch": {
                        "repositoryNameWithOwner": repo,
                        "branchName": branch,
                    },
                    "message": {"headline": headline},
                    "fileChanges": {"additions": additions},
                    "expectedHeadOid": expected_head_oid,
                }
            },
        }
    )
    output = _run_gh(["api", "graphql", "--input", "-"], stdin_text=payload)
    data = json.loads(output)
    return str(data["data"]["createCommitOnBranch"]["commit"]["url"])


def _ensure_pr_and_auto_merge(
    repo: str,
    branch: str,
    title: str,
    body: str,
) -> str:
    """Open (or reuse) a PR for ``branch`` and enable squash auto-merge.

    Args:
        repo: Target repository in ``owner/name`` format.
        branch: Head branch name.
        title: Pull request title.
        body: Pull request markdown body.

    Returns:
        URL of the open pull request.

    Raises:
        RuntimeError: If listing, creating, or enabling auto-merge fails.

    Notes/Architectural Intent:
        Enabling auto-merge requires ``allow_auto_merge: true`` on ``repo``.
    """
    existing = _run_gh(
        [
            "pr",
            "list",
            "--repo",
            repo,
            "--head",
            branch,
            "--state",
            "open",
            "--json",
            "url",
            "-q",
            ".[0].url // empty",
        ]
    )
    if existing:
        pr_url = existing
    else:
        pr_url = _run_gh(
            [
                "pr",
                "create",
                "--repo",
                repo,
                "--base",
                "main",
                "--head",
                branch,
                "--title",
                title,
                "--body",
                body,
            ]
        )
    _run_gh(["pr", "merge", pr_url, "--auto", "--squash", "--delete-branch"])
    return pr_url


def sync_template_pr(repo: str, version: str, template_dir: Path) -> str:
    """Run the full signed commit, PR creation, and auto-merge workflow.

    Args:
        repo: Target repository in ``owner/name`` format.
        version: Released Hexastack semver string (without leading ``v``).
        template_dir: Directory containing updated ``pyproject.toml`` and ``uv.lock``.

    Returns:
        URL of the resulting pull request.

    Raises:
        ValueError: If ``version`` does not match the expected semver pattern.
        FileNotFoundError: If a required sync file is missing.
        RuntimeError: If any GitHub API or CLI operation fails.

    Notes/Architectural Intent:
        Validates ``version`` strictly before building branch names or commit messages.
    """
    if not _VERSION_RE.match(version):
        msg = f"Invalid release version string: {version!r}"
        raise ValueError(msg)

    branch = f"automation/hexastack-v{version}"
    title = f"chore(deps): sync template to hexastack v{version}"
    body = (
        f"Automated lockstep template update triggered by upstream Hexastack release `v{version}`.\n\n"
        f"- Bumped `hexastack>={version}` in `pyproject.toml`\n"
        f"- Regenerated `uv.lock` with latest published wheels from PyPI."
    )

    head_oid = _ensure_branch(repo, branch)
    commit_url = _create_signed_commit(repo, branch, head_oid, title, template_dir)
    sys.stdout.write(f"Created signed commit: {commit_url}\n")
    pr_url = _ensure_pr_and_auto_merge(repo, branch, title, body)
    sys.stdout.write(f"Template sync PR (auto-merge enabled): {pr_url}\n")
    return pr_url


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments with environment variable defaults.

    Args:
        argv: Optional argument list; defaults to ``sys.argv[1:]``.

    Returns:
        Parsed ``argparse.Namespace`` containing ``repo``, ``version``, and ``template_dir``.

    Raises:
        SystemExit: If required arguments are missing or invalid.

    Notes/Architectural Intent:
        Accepts both CLI flags and ``TEMPLATE_REPO`` / ``VERSION`` env vars so the
        script stays concise when invoked from GitHub Actions.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo",
        default=os.environ.get("TEMPLATE_REPO", "TheTrueSCU/hexastack-template"),
        help="Target GitHub repository in owner/name format.",
    )
    parser.add_argument(
        "--version",
        default=os.environ.get("VERSION", ""),
        help="Released Hexastack version (without leading 'v').",
    )
    parser.add_argument(
        "--template-dir",
        type=Path,
        default=Path(),
        help="Path to the checked-out template repository.",
    )
    args = parser.parse_args(argv)
    if not args.version:
        parser.error("--version or VERSION environment variable is required")
    return args


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint.

    Args:
        argv: Optional argument list; defaults to ``sys.argv[1:]``.

    Returns:
        Process exit code (0 on success).

    Raises:
        SystemExit: Never raised directly; exceptions propagate for non-zero exit.

    Notes/Architectural Intent:
        Kept minimal to separate argument parsing from the sync workflow.
    """
    args = _parse_args(argv)
    sync_template_pr(args.repo, args.version, args.template_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
