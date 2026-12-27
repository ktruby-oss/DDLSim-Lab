"""Run a snippet inside an isolated namespace (real kernel, host untouched)."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path

from ddlsim.cluster.netns import sandbox_available, sandbox_command

REPO = Path(__file__).resolve().parents[1]
AVAILABLE = sandbox_available()
REASON = "needs Linux network namespaces with sch_netem (root or unprivileged user namespaces)"


def run_sandboxed(code, timeout=150):
    env = dict(os.environ, DDLSIM_SANDBOX="1", PYTHONPATH=str(REPO))
    return subprocess.run(sandbox_command([sys.executable, "-c", textwrap.dedent(code)]),
                          cwd=REPO, env=env, capture_output=True, text=True,
                          timeout=timeout, check=False)
