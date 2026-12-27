"""Interface counters from /proc/net/dev. Needs no privileges and no eBPF."""

FIELDS = ("rx_bytes", "rx_packets", "rx_errors", "rx_dropped", "tx_bytes", "tx_packets",
          "tx_errors", "tx_dropped")


def parse_net_dev(text):
    result = {}
    for line in text.splitlines()[2:]:
        name, _, numbers = line.partition(":")
        values = [int(v) for v in numbers.split()]
        if len(values) >= 16:
            result[name.strip()] = dict(zip(FIELDS, values[0:4] + values[8:12]))
    return result


def read_counters(path="/proc/net/dev"):
    with open(path, encoding="ascii") as source:
        return parse_net_dev(source.read())
