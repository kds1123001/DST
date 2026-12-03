from sim.disk import DiskCorruptionDetected


class DSTInvariantViolation(Exception):
    pass


class Checker:
    def __init__(self):
        self.leaders_by_term = {}
        self.applied_by_index = {}
        self.corruption_events = []
        self.nodes = {}
        self.disks = {}

    def attach_cluster(self, nodes, disks):
        self.nodes = nodes
        self.disks = disks

    def _read_clean_log(self, node_id):
        """Reads valid entries from a 0-indexed VirtualDisk as 1-indexed Raft log entries."""
        disk = self.disks.get(node_id)
        if disk is None:
            return []
        entries = []
        log_len = len(getattr(disk, "log", []))
        for idx in range(log_len):
            try:
                entries.append((idx + 1, disk.read(idx)))
            except DiskCorruptionDetected:
                break
        return entries

    def check_leader_completeness(self, leader_id, term, now_ns):
        if not self.disks or not self.applied_by_index:
            return
        leader_entries = dict(self._read_clean_log(leader_id))
        for idx, (prev_node, expected_entry) in self.applied_by_index.items():
            actual_entry = leader_entries.get(idx)
            if actual_entry != expected_entry:
                raise DSTInvariantViolation(
                    f"leader completeness violated in term {term}: "
                    f"new leader node {leader_id} is missing committed entry at index {idx} "
                    f"(expected {expected_entry} committed by node {prev_node}, "
                    f"found {actual_entry}) at t={now_ns}ns"
                )

    def check_log_matching(self, now_ns):
        if len(self.disks) < 2:
            return
        logs = {nid: self._read_clean_log(nid) for nid in self.disks}
        node_ids = sorted(logs.keys())

        for i in range(len(node_ids)):
            for j in range(i + 1, len(node_ids)):
                n1, n2 = node_ids[i], node_ids[j]
                log1, log2 = logs[n1], logs[n2]
                shared_len = min(len(log1), len(log2))
                for k in range(shared_len):
                    idx1, (term1, cmd1) = log1[k]
                    idx2, (term2, cmd2) = log2[k]
                    if idx1 == idx2 and term1 == term2:
                        if log1[: k + 1] != log2[: k + 1]:
                            raise DSTInvariantViolation(
                                f"log matching violated between node {n1} and node {n2} "
                                f"at index {idx1} (term {term1}): prefixes diverge at t={now_ns}ns"
                            )

    def record_leader(self, term, node_id, now_ns):
        if term in self.leaders_by_term:
            prev_leader = self.leaders_by_term[term]
            if prev_leader != node_id:
                raise DSTInvariantViolation(
                    f"election safety violated in term {term}: "
                    f"node {node_id} claimed leadership but node {prev_leader} "
                    f"was already leader at t={now_ns}ns"
                )
        else:
            self.leaders_by_term[term] = node_id

        self.check_leader_completeness(node_id, term, now_ns)
        self.check_log_matching(now_ns)

    def record_apply(self, node_id, index, term, command, now_ns):
        entry = (term, command)
        if index in self.applied_by_index:
            prev_node, prev_entry = self.applied_by_index[index]
            if prev_entry != entry:
                raise DSTInvariantViolation(
                    f"state machine safety violated at log index {index}: "
                    f"node {node_id} applied {entry} but node {prev_node} "
                    f"previously applied {prev_entry} at t={now_ns}ns"
                )
        else:
            self.applied_by_index[index] = (node_id, entry)

        self.check_log_matching(now_ns)

    def record_corruption_detected(self, node_id, context, now_ns):
        self.corruption_events.append((node_id, context, now_ns))