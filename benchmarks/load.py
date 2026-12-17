"""Bounded Linux loopback stress test of real single-hop QUIC sessions.

Run from the repository root after cargo build --release --locked. The default
sweep intentionally includes offered rates that a small host may not sustain.
Only the Linux test-only adapter is used. No input can set a remote address.
"""
import argparse
import contextlib
import hashlib
import json
import math
import os
from pathlib import Path
import selectors
import socket
import struct
import subprocess
import tempfile
import time

HOST = "127.0.0.1"
BASE = 61000
SHARD = 20
PACKET = struct.Struct("!IIQ112x")  # flow ID, sequence, monotonic send time
NS = 1_000_000_000


def metrics(processes):
    ticks = rss = 0
    for child in processes:
        if child.poll() is not None:
            raise RuntimeError(f"forwarder {child.pid} exited {child.returncode}")
        fields = Path(f"/proc/{child.pid}/stat").read_text().split()
        ticks += int(fields[13]) + int(fields[14])
        rss += int(fields[23])
    return ticks / os.sysconf("SC_CLK_TCK"), rss * os.sysconf("SC_PAGE_SIZE") / 1024


def endpoint(port):
    return f"{HOST}:{port}"


def trial(exe, count, hz, seconds):
    with tempfile.TemporaryDirectory() as folder, contextlib.ExitStack() as stack:
        env = {k: v for k, v in os.environ.items() if not k.startswith("MK_")}
        env.update(MK_CREDENTIALS=folder, TOKIO_WORKER_THREADS="1",
                   MK_CAPTURE_TARGET=endpoint(BASE))
        subprocess.run([exe, "init"], cwd=folder, env=env, check=True)
        relays, clients = [], []

        def start(group, *args):
            p = subprocess.Popen([exe, *args], env=env, stderr=subprocess.DEVNULL)
            group.append(p)
            stack.callback(p.wait)
            stack.callback(p.kill)

        def udp():
            return stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))

        poll = stack.enter_context(selectors.DefaultSelector())
        echo = udp()
        echo.bind((HOST, BASE))
        echo.setblocking(False)
        poll.register(echo, selectors.EVENT_READ, -1)
        ports = list(range(BASE + 1, BASE + 1 + 2 * math.ceil(count / SHARD), 2))
        for port in ports:
            start(relays, "forward", endpoint(port), endpoint(BASE))
        time.sleep(.35)
        for port in ports:
            start(clients, "adapter", endpoint(port+1), endpoint(port), "local-test-only")
        sockets = []
        for i in range(count):
            sock = udp()
            sock.connect((HOST, ports[i // SHARD]+1))
            sock.setblocking(False)
            sockets.append(sock)
            poll.register(sock, selectors.EVENT_READ, i)
        time.sleep(.65)
        metrics(relays + clients)
        peers = {}
        seen = set()
        rtts = []
        high = [-1] * count
        dupes = reordered = answered = 0

        def drain(timeout):
            nonlocal dupes, reordered, answered
            for key, _ in poll.select(timeout):
                for _ in range(64):
                    try:
                        data, peer = key.fileobj.recvfrom(2048)
                    except BlockingIOError:
                        break
                    flow, seq, stamp = PACKET.unpack(data)
                    if key.data == -1:
                        if peers.setdefault(flow, peer) != peer:
                            raise RuntimeError("egress port changed during test")
                        echo.sendto(data, peer)
                        if seq:
                            answered += 1
                    elif key.data != flow:
                        raise RuntimeError("cross-session delivery")
                    elif (flow, seq) in seen:
                        dupes += 1
                    else:
                        seen.add((flow, seq))
                        if seq:
                            rtts.append((time.monotonic_ns()-stamp)/1e6)
                            reordered += int(seq < high[flow])
                            high[flow] = max(high[flow], seq)

        # Establish every flow before timing, retrying the warm-up only.
        for attempt in range(6):
            for i, sock in enumerate(sockets):
                if not attempt and i and i % 20 == 0:
                    until = time.monotonic() + .06
                    while time.monotonic() < until:
                        drain(.002)
                if (i, 0) not in seen:
                    sock.send(PACKET.pack(i, 0, 0))
            end = time.monotonic() + 1.5
            while len(seen) < count and time.monotonic() < end:
                drain(.01)
            if len(seen) == count:
                break
        if len(seen) != count or len(set(peers.values())) != count:
            raise RuntimeError(f"only {len(seen)}/{count} warm-up replies or shared egress")
        active = 0
        for port in ports:
            status = subprocess.check_output([exe, "health", endpoint(port)], env=env, timeout=5)
            active += json.loads(status)["active"]
        if active != count:
            raise RuntimeError(f"authenticated relay active count {active}/{count}")

        dupes = 0
        relay_cpu = metrics(relays)[0]
        client_cpu = metrics(clients)[0]
        harness = time.process_time()
        before = time.monotonic_ns()
        sent = 0
        while True:
            elapsed = time.monotonic_ns() - before
            if elapsed >= seconds * NS:
                break
            due = elapsed * count * hz // NS + 1
            for _ in range(min(due-sent, 64)):
                seq, flow = divmod(sent, count)
                sockets[flow].send(PACKET.pack(flow, seq+1, time.monotonic_ns()))
                sent += 1
            drain(max(0, sent/(count*hz) - (time.monotonic_ns()-before)/NS))
        harness = time.process_time() - harness
        r_cpu, r_mem = metrics(relays)
        c_cpu, c_mem = metrics(clients)
        end = time.monotonic() + 1
        while len(rtts) < sent and time.monotonic() < end:
            drain(.005)
        rtts.sort()

        def percentile(p):
            return round(rtts[math.ceil(p*len(rtts))-1], 3) if rtts else None

        return dict(sessions=active, shards=len(ports), offered_hz=hz, seconds=seconds,
                    sent=sent, echo_received=answered, delivered=len(rtts),
                    loss_pct=round(100*(sent-len(rtts))/sent, 4),
                    offered_schedule_pct=round(100*sent/(seconds*hz*count), 3),
                    duplicate=dupes, reordered=reordered, median_ms=percentile(.5),
                    p95_ms=percentile(.95), p99_ms=percentile(.99),
                    delivered_bidirectional_payload_mbps=round(len(rtts)*2*128*8/seconds/1e6, 3),
                    relay_cpu_cores=round((r_cpu-relay_cpu)/seconds, 3),
                    adapter_cpu_cores=round((c_cpu-client_cpu)/seconds, 3),
                    generator_and_echo_cpu_cores=round(harness/seconds, 3),
                    relay_sum_rss_kib=r_mem, adapter_sum_rss_kib=c_mem,
                    relay_rss_kib_per_flow=round(r_mem/count, 1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", default="target/release/mk-route", type=Path)
    parser.add_argument("--sessions", type=int, nargs="+", choices=[10, 100, 1000], default=[10, 100, 1000])
    parser.add_argument("--hz", type=int, nargs="+", choices=[5, 10, 20, 50], default=[5, 50])
    parser.add_argument("--seconds", type=int, default=5, choices=range(2, 31))
    args = parser.parse_args()
    binary = args.exe.resolve()
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    for rate in args.hz:
        for size in args.sessions:
            print(json.dumps(dict(binary_sha256=digest, **trial(binary, size, rate, args.seconds))), flush=True)
