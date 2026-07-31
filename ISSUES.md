# Suggested issues

## 1. Snapshot-install RPC for permanently corrupted followers

Currently a node that fails safe due to disk corruption (`DiskCorruptionDetected` on an entry it needs to apply or serve) crashes and stays crashed on restart if the corrupted index is never revisited by a leader's replication backoff. Add an `InstallSnapshot`-style RPC: leader periodically offers a checksummed full-state snapshot; a follower that detects unrecoverable local corruption requests one instead of relying on log replay. This is the standard Raft answer to "a follower's log is too far gone to repair incrementally."

## 2. Linearizability checker for client-observed operations

The current checker verifies Raft's internal safety properties (election safety, state machine safety) but doesn't verify linearizability from the client's point of view — i.e., that `ClientWorkload`'s sequence of completed `put` operations is consistent with *some* valid linearization given their real-time ordering. Worth integrating a Porcupine-style linearizability checker fed by `(start_time, end_time, op, result)` tuples recorded in `workload/client.py`.

## 3. Asymmetric (one-directional) network partitions

`sim/network.py` partitions are symmetric pairwise cuts. Real split-brain scenarios are often asymmetric — node A can reach B but B can't reach A. `ChaosScheduler` should be able to inject a one-way partition and the invariant checker should specifically be run against this class of fault, since it's historically been a source of real Raft/Multi-Paxos implementation bugs.

## 4. Log compaction / snapshotting for long-duration runs

No compaction exists yet, so `VirtualDisk.log` grows without bound. Fine for the `--duration` values used in this repo's own test sweep (tens to low hundreds of virtual seconds), but a proper "simulate years of uptime in seconds" claim needs periodic snapshotting so long runs don't blow up memory.

## 5. Multi-field / whole-payload corruption model

`Network._corrupt` and `VirtualDisk.corrupt_random_entry` currently mutate one field per corruption event (a message's term/vote, or a log entry's value). Extend to arbitrary byte-level corruption across the serialized payload to catch bugs that only manifest under multi-field corruption (e.g., a corrupted length prefix combined with a corrupted type tag).

## 6. Randomized property-based fuzzing over chaos action sequences

Right now chaos actions are chosen uniformly at random per seed. Consider a fuzzer that specifically searches for seeds maximizing "interesting" conditions (e.g., leader crashes mid-replication, or corruption lands on an in-flight uncommitted entry) rather than relying on uniform random sampling to eventually stumble into them — would meaningfully shrink the seed space needed for good coverage.
