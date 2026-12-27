"""Latency, jitter and loss measured with ping."""

import re

_REPLY = re.compile(r"(?:\[([\d.]+)\] )?\d+ bytes from .*?icmp_seq=(\d+) .*?time=([\d.]+) ms(.*)")


def parse_ping(output):
    replies, duplicates = [], 0
    for line in output.splitlines():
        match = _REPLY.search(line)
        if not match:
            continue
        if "DUP" in match.group(4):
            duplicates += 1
            continue
        stamp = float(match.group(1)) if match.group(1) else None
        replies.append({"time": stamp, "seq": int(match.group(2)), "rtt_ms": float(match.group(3))})
    summary = re.search(r"(\d+) packets transmitted, (\d+) received", output)
    sent, received = (int(summary.group(1)), int(summary.group(2))) if summary else (0, 0)
    rtts = [r["rtt_ms"] for r in replies]
    jitter = (sum(abs(b - a) for a, b in zip(rtts, rtts[1:])) / (len(rtts) - 1)
              if len(rtts) > 1 else None)
    return {"sent": sent, "received": received, "duplicates": duplicates,
            "loss_pct": 100 * (sent - received) / sent if sent else None,
            "jitter_ms": jitter, "replies": replies}


def ping_command(address, count, interval=0.05):
    return ["ping", "-n", "-D", "-c", str(count), "-i", str(interval), "-W", "2", address]
