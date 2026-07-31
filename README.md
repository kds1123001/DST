# dst-raft

A deterministic simulation testing (DST) harness for a Raft consensus implementation, inspired by FoundationDB's simulation testing approach. Single-threaded discrete-event simulator intercepts every source of nondeterminism (network delivery, disk I/O, timers, randomness) behind virtual interfaces, so an entire cluster's lifetime — elections, log replication, partitions, crashes, disk corruption — is a pure function of one integer seed.

## What's actually implemented

- **Discrete-event simulator** (`sim/engine.py`): a heap-ordered virtual clock in nanoseconds. No wall-clock time is ever read by simulation logic.
- **Virtual network** (`sim/network.py`): configurable latency/jitter, drop, duplication, and bit-level corruption. Corruption is modeled realistically — mutated messages carry a stale checksum computed before mutation, so the receiver's checksum check (simulating a NIC/TCP checksum) detects and drops them, exactly like a real network would, rather than silently handing the application a semantically-altered message.
- **Virtual disk** (`sim/disk.py`): per-entry SHA-1 checksums. `corrupt_random_entry` flips a value in place without updating its stored checksum, so any later read of that entry raises `DiskCorruptionDetected`.
- **Raft** (`raft/node.py`): leader election with randomized timeouts, log replication with the standard consistency check (prevLogIndex/prevLogTerm), commit-index advancement restricted to entries from the leader's current term (the classic Raft §5.4.2 rule), and a real client-facing `client_request` API.
- **Fault handling philosophy**: when a node reads its own log and the checksum fails, it does not silently proceed. Two behaviors, both real:
  - If the corrupted entry is one a peer might still legitimately overwrite (a follower reconciling against a leader's authoritative stream), a checksum failure is treated as a log-matching conflict, triggering the same truncate-and-overwrite path Raft already uses — self-healing via the existing protocol, no special-casing.
  - If the corrupted entry is about to be applied to the state machine or broadcast as authoritative by a leader, the node fails safe: it crashes rather than serve or apply data it can't verify. This is deliberate — a node that can't trust its own disk should stop participating, not guess.
- **Chaos scheduler** (`chaos/scheduler.py`): fires partitions, heals, crashes, restarts, disk corruption, and network corruption/drop-rate spikes at seed-derived random intervals.
- **Invariant checker** (`checker/invariants.py`): raises `DSTInvariantViolation` the instant it observes two different nodes claiming leadership in the same term, or two different nodes applying different commands at the same committed log index. It does not wait for the run to end.

## Running it

```
python run.py --seed 1 --nodes 5 --duration 60
```

`--duration` is virtual seconds of cluster activity, not wall-clock time — because the simulator skips idle time between events, you can push `--duration` far higher than real-time equivalents and it still finishes in well under a second, which is the entire point of DST: compress what would be years of production uptime into a fast, replayable test run.

On an invariant violation, the run exits non-zero and prints the exact seed to reproduce it:

```
INVARIANT VIOLATION DETECTED
state machine safety violated at log index 41: node 3 applied (2, ('put', 'k5', 46)) but node 2 previously applied (2, ('put', 'k5', 45)) at t=12533998551ns
reproduce with: python run.py --seed 1 --nodes 5 --duration 60.0
```

Re-running with that seed reproduces the identical event sequence down to the nanosecond — this was verified directly: a deliberately reintroduced bug (skipping the checksum check before applying a committed entry to the state machine) was caught on the very first seed tried, and re-running that seed against the same broken code reproduced the exact same violation, at the exact same simulated nanosecond, every time. With the fix restored, the same seed runs clean.

## Tests

```
pip install pytest
pytest tests/
```

`tests/test_reproducibility.py` asserts same-seed determinism, that different seeds diverge, and sweeps 24 seeds plus three cluster sizes (3, 5, 7 nodes) with zero invariant violations.

## Known limitations (real ones, not swept under the rug)

- **No log compaction / snapshotting.** Logs grow unbounded for the duration of a run. Fine for the durations used here; would need addressing for multi-day simulated runs.
- **A node whose disk corruption is never revisited by a leader's consistency check stays crashed.** The self-heal path only fires when a leader's replication stream actually re-touches the corrupted index (which happens naturally after a crash/restart cycle, since `nextIndex` resets optimistically and backs off). A node that's crashed and never gets that backoff exercised on the corrupted range will not repair itself, because a permanently-failed disk is not something restarting a process can fix. Real systems solve this with a snapshot-install RPC that lets a follower fetch a fresh, verified copy of the state from a healthy peer. Not implemented here — see issues below.
- **Corruption model mutates one field per event** (a log entry's value, or a message's term/vote), not arbitrary bit flips across the whole payload. This was a deliberate scope decision to keep corruption events legible in logs, not a claim that it covers every possible corruption pattern.
- **Network partitions are simple pairwise link cuts**, not asymmetric (one-directional) partitions, which are a real and nastier failure mode in production.

## Suggested next issues

See `ISSUES.md` for a drafted set of GitHub issues covering the gaps above plus the linearizability checker.
