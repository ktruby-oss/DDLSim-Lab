"""Real tc/netem tests between two network namespaces."""

import unittest

try:
    from sandbox import AVAILABLE, REASON, run_sandboxed
except ImportError:
    from tests.sandbox import AVAILABLE, REASON, run_sandboxed

HEADER = """
import os, re, signal, subprocess, sys, tempfile
from ddlsim.cluster.netns import NetnsCluster
from ddlsim.netem import NetworkConditions, recover

def ping(a, b, count=20):
    out = a.run(["ping", "-q", "-c", str(count), "-i", "0.02", "-W", "2", b.address]).stdout
    loss = float(re.search(r"([\\d.]+)% packet loss", out).group(1))
    rtt = re.search(r"= [\\d.]+/([\\d.]+)/", out)
    return loss, float(rtt.group(1)) if rtt else None
"""


@unittest.skipUnless(AVAILABLE, REASON)
class NetemKernelTests(unittest.TestCase):
    def run_ok(self, body):
        result = run_sandboxed(HEADER + body)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_delay_outage_and_restore(self):
        self.run_ok("""
with NetnsCluster(2) as cluster:
    a, b = cluster.nodes
    assert ping(a, b)[1] < 10
    with a.controller() as ca, b.controller() as cb:
        ca.apply(NetworkConditions(latency_ms=40)); cb.apply(NetworkConditions(latency_ms=40))
        loss, rtt = ping(a, b)
        assert 78 <= rtt < 130, rtt
        ca.apply(NetworkConditions(down=True))
        assert ping(a, b, 5)[0] == 100
        assert ca.statistics()["drops"] > 0
    loss, rtt = ping(a, b)
    assert loss == 0 and rtt < 10
    assert ca.root_qdisc()["kind"] != "netem"
""")

    def test_recover_after_sigkill(self):
        self.run_ok("""
os.environ["DDLSIM_STATE_DIR"] = tempfile.mkdtemp()
with NetnsCluster(2) as cluster:
    node = cluster.nodes[0]
    code = ("from ddlsim.netem import *; import os, signal\\n"
            f"c = NetemController('eth0', ['eth0'], netns_pid={node.pid})\\n"
            "c.apply(NetworkConditions(loss_pct=50)); os.kill(os.getpid(), signal.SIGKILL)")
    killed = subprocess.run([sys.executable, "-c", code])
    assert killed.returncode == -signal.SIGKILL
    assert node.controller().root_qdisc()["kind"] == "netem"
    assert recover() == [("eth0", "restored")]
    assert node.controller().root_qdisc()["kind"] != "netem"
""")


if __name__ == "__main__":
    unittest.main()
