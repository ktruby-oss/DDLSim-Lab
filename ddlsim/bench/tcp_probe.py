"""TCP goodput between two nodes: one side receives, the other sends."""

import argparse
import json
import socket
import time


def serve(host, port, timeout=60):
    with socket.create_server((host, port)) as server:
        server.settimeout(timeout)
        print("ready", flush=True)
        connection, _ = server.accept()
        with connection:
            connection.settimeout(timeout)
            received, first, last = 0, None, None
            while True:
                chunk = connection.recv(65536)
                if not chunk:
                    break
                last = time.perf_counter()
                first = first or last
                received += len(chunk)
    elapsed = (last - first) if first and last > first else None
    print(json.dumps({"bytes": received, "seconds": elapsed,
                      "mbit_s": received * 8 / elapsed / 1e6 if elapsed else None}), flush=True)


def send(host, port, seconds, timeout=60):
    payload = b"\0" * 16384
    with socket.create_connection((host, port), timeout=timeout) as connection:
        # A small send buffer keeps the queued backlog short when the link is slow.
        connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 262144)
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            connection.sendall(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("serve", "send"))
    parser.add_argument("host")
    parser.add_argument("--port", type=int, default=29600)
    parser.add_argument("--seconds", type=float, default=4)
    args = parser.parse_args()
    if args.mode == "serve":
        serve(args.host, args.port)
    else:
        send(args.host, args.port, args.seconds)


if __name__ == "__main__":
    main()
