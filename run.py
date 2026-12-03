import argparse
import sys
import time

from sim.engine import Simulator
from sim.network import Network
from sim.disk import VirtualDisk
from raft.node import RaftNode
from chaos.scheduler import ChaosScheduler
from workload.client import ClientWorkload
from checker.invariants import Checker, DSTInvariantViolation


def build_cluster(sim, network, checker, num_nodes):
    node_ids = list(range(num_nodes))
    disks = {nid: VirtualDisk(sim, nid) for nid in node_ids}
    nodes = {}
    for nid in node_ids:
        peers = [p for p in node_ids if p != nid]
        node = RaftNode(nid, peers, sim, network, disks[nid], checker)
        nodes[nid] = node
        network.register(nid, node)
    return nodes, disks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--nodes", type=int, default=5)
    parser.add_argument("--duration", type=float, default=60.0, help="virtual seconds to simulate")
    parser.add_argument("--no-chaos", action="store_true")
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()

    sim = Simulator(args.seed)
    sim.log_trace = args.trace
    network = Network(sim)
    checker = Checker()
    nodes, disks = build_cluster(sim, network, checker, args.nodes)
    checker.attach_cluster(nodes, disks)
    ChaosScheduler(sim, network, nodes, disks, enabled=not args.no_chaos)
    client = ClientWorkload(sim, nodes)

    duration_ns = int(args.duration * 1_000_000_000)
    wall_start = time.time()
    violation = None
    events_processed = 0
    try:
        events_processed = sim.run_until(duration_ns)
    except DSTInvariantViolation as e:
        violation = e
    wall_elapsed = time.time() - wall_start

    print(f"seed={args.seed} nodes={args.nodes} sim_duration_s={args.duration}")
    print(f"events_processed={events_processed}")
    print(f"client_requests_completed={client.completed}")
    print(f"final_sim_time_ns={sim.now_ns}")
    print(f"wall_time_s={wall_elapsed:.3f}")

    if violation:
        print("INVARIANT VIOLATION DETECTED")
        print(str(violation))
        print(f"reproduce with: python run.py --seed {args.seed} --nodes {args.nodes} --duration {args.duration}")
        if args.trace:
            with open("trace.log", "w") as f:
                for t, seq, name in sim.event_log:
                    f.write(f"{t}\t{seq}\t{name}\n")
            print("full event trace written to trace.log")
        sys.exit(1)
    else:
        print("no invariant violations detected")
        print(f"leader_elections={len(checker.leaders_by_term)}")
        print(f"committed_entries={len(checker.applied_by_index)}")
        print(f"corruption_events_detected_and_handled={len(checker.corruption_events)}")


if __name__ == "__main__":
    main()
