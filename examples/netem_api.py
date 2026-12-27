"""Use the Python API directly. Run: unshare -Urn env DDLSIM_SANDBOX=1 python -m examples.netem_api"""

from ddlsim.cluster import NetnsCluster
from ddlsim.netem import NetworkConditions

with NetnsCluster(2) as cluster:
    a, b = cluster.nodes
    with a.controller() as link:
        link.apply(NetworkConditions(latency_ms=25, loss_pct=1))
        print(a.run(["ping", "-c", "10", "-i", "0.1", b.address]).stdout)
