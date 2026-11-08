# dst-raft

A test harness for a Raft implementation, based on the idea behind FoundationDB's simulation testing. The whole cluster runs inside one single-threaded simulator. The network, the disks, the timers, and the randomness are all fake and all driven by one integer seed. If a run finds a bug, you can rerun the same seed and get the exact same sequence of events.

## What's in it

- **Simulator** (`engine.py`): a heap-ordered event queue with a virtual clock in nanoseconds. Nothing in the simulation reads the real clock.
- **Network** (`network.py`): configurable latency and jitter, dropped messages, duplicated messages, and corrupted messages. A corrupted message carries a checksum computed before the change, so the receiver's checksum check fails and the message is dropped. In practice, message corruption ends up behaving like a drop.
- **Disk** (`disk.py`): every log entry is stored with a SHA-1 checksum. `corrupt_random_entry` changes an entry's value without updating its checksum, so the next read of that entry raises `DiskCorruptionDetected`.
- **Raft node** (`node.py`): leader election with randomized timeouts, log replication with the prevLogIndex/prevLogTerm check, a commit index that only advances for entries from the leader's current term (section 5.4.2 of the Raft paper), and a `client_request` call for submitting commands.
- **Chaos scheduler** (`scheduler.py`): at random intervals picked from the seed, it triggers partitions, heals, crashes, restarts, disk corruption, and spikes in network corruption or drop rate.
- **Invariant checker** (`invariants.py`): raises `DSTInvariantViolation` right away if two different nodes claim leadership in the same term, or if two nodes apply different commands at the same committed log index.
- `client.py`, `messages.py`, and `rng.py` are support modules, and `run.py` is the entry point.

### What a node does when its own log fails the checksum

There are two cases.

1. If the bad entry is one a leader could still overwrite (a follower catching up to a leader), I treat the checksum failure like a log mismatch. The node goes through the normal truncate-and-overwrite path that Raft already has.
2. If the bad entry is about to be applied to the state machine, or a leader is about to send it out, the node crashes. I decided a node that can't trust its own disk should stop taking part, not guess.

## Running it

```
python run.py --seed 1 --nodes 5 --duration 60
```

`--duration` is virtual seconds, not real ones. The simulator skips the idle time between events, so a 60 second run takes much less than 60 real seconds.

If the checker finds a violation, the run exits with a non-zero code and prints the seed:

```
INVARIANT VIOLATION DETECTED
state machine safety violated at log index 41: node 3 applied (2, ('put', 'k5', 46)) but node 2 previously applied (2, ('put', 'k5', 45)) at t=12533998551ns
reproduce with: python run.py --seed 1 --nodes 5 --duration 60.0
```

Running that seed again gives the same violation at the same simulated nanosecond.

## Checking the checker

A bug-finding tool that never finds anything doesn't prove much, so I broke the code on purpose. I removed the checksum check that runs before a committed entry is applied to the state machine. The checker caught it on the first seed I tried. Running that seed again against the same broken code gave the same violation at the same time. With the check put back, that seed runs clean.

I did this by hand. There is no test for it in the repo yet.

## Tests

```
pip install pytest
pytest
```

`test_reproducibility.py` checks that the same seed gives the same run, that different seeds give different runs, and that 24 seeds across clusters of 3, 5, and 7 nodes finish with no invariant violations. Twenty-four seeds is a small sweep.

## Limitations

- **Only two of Raft's safety properties are checked:** one leader per term, and no two nodes applying different commands at the same index. Leader append-only, log matching, and leader completeness are not checked. Liveness isn't checked either.
- **No snapshots or log compaction.** Logs grow for the whole run. That's fine at the durations I use, and a problem for very long runs.
- **A node can stay crashed after disk corruption.** The self-repair only happens if a leader's consistency check goes over the corrupted index again. If that never happens, the node stays down. A real system would fetch a fresh copy of the state from a healthy peer, with something like InstallSnapshot. I haven't built that. See the open issues on GitHub.
- **Corruption changes one field per event,** such as a log entry's value or a message's term or vote. It does not flip arbitrary bits. I kept it simple so the events are easy to read in the logs.
- **Partitions are simple cuts of the link between two nodes.** There are no one-way partitions, which are harder and more common in production.
- **Message corruption never reaches Raft,** because the checksum always catches it. A mode where a corrupted message passes the check would test more.

## References

- Diego Ongaro and John Ousterhout, "In Search of an Understandable Consensus Algorithm" (the Raft paper).
- Will Wilson's talk on testing distributed systems with deterministic simulation (Strange Loop 2014), which describes FoundationDB's approach.

## Credits

Made by kds1123001.

## License

MIT. See `LICENSE`.
