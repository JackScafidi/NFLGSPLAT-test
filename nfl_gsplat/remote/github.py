"""Published results, read on the laptop. Works with the PC off."""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
from pathlib import Path

from nfl_gsplat.errors import SetupError
from nfl_gsplat.remote.pc.publish import ALLOWED
from nfl_gsplat.remote.pc.results import parse_status

_REF = re.compile(r"refs/results/(\d{8}-\d{6}-[0-9a-f]{7})")
_NAME = re.compile(r"[A-Za-z0-9_-]+")


class Results:
    """The results branches, kept in a repository of their own, never the owner's."""

    def __init__(self, url: str, folder: Path):
        self.url, self.repo = url, Path(folder) / ".git-results"
        if not self.repo.is_dir():
            self.repo.mkdir(parents=True)
            self._git("init", "-q", "--bare")
        self._git("fetch", "-q", "--prune", "--no-tags", url, "+refs/heads/results/*:refs/results/*")

    def _git(self, *args: str) -> bytes:
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        r = subprocess.run(["git", *args], cwd=self.repo, capture_output=True, stdin=subprocess.DEVNULL,
                           env={**clean, "GIT_TERMINAL_PROMPT": "0"})
        if r.returncode:
            raise SetupError(f"reading results from {self.url} failed: "
                             f"{r.stderr.decode(errors='replace').strip().splitlines()[-1:]}. Check results_url in remote.yaml.")
        return r.stdout

    def jobs(self) -> list[str]:
        """Job ids, oldest first."""
        refs = self._git("for-each-ref", "--format=%(refname)", "refs/results").decode().split()
        return sorted(m[1] for m in map(_REF.fullmatch, refs) if m)

    def status(self, job: str) -> dict:
        return parse_status(self._git("show", f"refs/results/{job}:README.md").decode("utf-8", "replace"))

    def fetch(self, job: str | None, dest: Path) -> tuple[Path, list[str]]:
        known = self.jobs()
        if not known:
            raise SetupError(f"no results are published at {self.url} yet.")
        job = job or known[-1]
        if job not in known:
            raise SetupError(f"no results are published for job {job}; the last ones are {known[-3:]}.")
        page = self.status(job)
        if not _NAME.fullmatch(page.get("play", "")):
            raise SetupError(f"the status page of job {job} names no play.")
        folder = Path(dest) / f"{page['play']}__{job}"
        folder.mkdir(parents=True, exist_ok=True)
        names = self._git("ls-tree", "--name-only", f"refs/results/{job}").decode().splitlines()
        got = []
        for name in (n for n in ALLOWED if n in names):
            data = self._git("show", f"refs/results/{job}:{name}")
            want = page.get(f"{name} sha256")
            if name != "README.md" and hashlib.sha256(data).hexdigest() != want:
                raise SetupError(f"{name} of job {job} does not match the hash on its status page, so it was not kept.")
            part = folder / f"{name}.part"
            part.write_bytes(data)
            os.replace(part, folder / name)
            got.append(name)
        return folder, got
