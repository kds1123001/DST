from .messages import request_vote, request_vote_resp, append_entries, append_entries_resp
from sim.disk import DiskCorruptionDetected


class RaftNode:
    def __init__(self, node_id, peers, sim, network, disk, checker):
        self.id = node_id
        self.peers = peers
        self.sim = sim
        self.network = network
        self.disk = disk
        self.checker = checker
        self.role = "follower"
        self.leader_id = None
        self.votes_received = set()
        self.commit_index = 0
        self.last_applied = 0
        self.next_index = {}
        self.match_index = {}
        self.state_machine = {}
        self.alive = True
        self.election_epoch = 0
        self.election_timeout_base_ns = 150_000_000
        self.election_timeout_jitter_ns = 150_000_000
        self.heartbeat_interval_ns = 50_000_000
        self._arm_election_timer()

    def _fail_safe(self, context):
        self.checker.record_corruption_detected(self.id, context, self.sim.now_ns)
        self.crash()

    def _arm_election_timer(self):
        self.election_epoch += 1
        epoch = self.election_epoch
        timeout = self.election_timeout_base_ns + self.sim.rng.randint(0, self.election_timeout_jitter_ns)
        self.sim.schedule(timeout, self._election_timeout_fired, epoch)

    def _election_timeout_fired(self, epoch):
        if not self.alive or epoch != self.election_epoch:
            return
        if self.role == "leader":
            return
    def _start_election(self):
        try:
            last_term = self.disk.last_term()
            for i in range(len(self.disk.log)):
                self.disk.read(i)
        except DiskCorruptionDetected:
            self._fail_safe("start_election:last_term")
            return
        self.role = "candidate"
        self.disk.persist_meta(self.disk.current_term + 1, self.id)
        self.votes_received = {self.id}
        self.leader_id = None
        self._arm_election_timer()
        last_index = len(self.disk.log)
        for peer in self.peers:
            self.network.send(
                self.id, peer,
                request_vote(self.disk.current_term, self.id, last_index, last_term),
            )

    def _become_follower(self, term):
        self.role = "follower"
        self.leader_id = None
        voted_for = self.disk.voted_for if term == self.disk.current_term else None
        self.disk.persist_meta(term, voted_for)
        self._arm_election_timer()

    def _become_leader(self):
        self.role = "leader"
        self.leader_id = self.id
        last_index = len(self.disk.log)
        self.next_index = {p: last_index + 1 for p in self.peers}
        self.match_index = {p: 0 for p in self.peers}
        self.checker.record_leader(self.disk.current_term, self.id, self.sim.now_ns)
        self._send_heartbeats()

    def _send_heartbeats(self):
        if not self.alive or self.role != "leader":
            return
        for peer in self.peers:
            self._replicate_to(peer)
        epoch = self.election_epoch
        self.sim.schedule(self.heartbeat_interval_ns, self._heartbeat_tick, epoch)

    def _heartbeat_tick(self, epoch):
        if epoch != self.election_epoch:
            return
        self._send_heartbeats()

    def _replicate_to(self, peer):
        if not self.alive or self.role != "leader":
            return
        next_idx = self.next_index.get(peer, len(self.disk.log) + 1)
        prev_index = next_idx - 1
        try:
            prev_term = self.disk.read(prev_index - 1)[0] if prev_index > 0 else 0
            entries = [self.disk.read(i) for i in range(prev_index, len(self.disk.log))]
        except DiskCorruptionDetected:
            self._fail_safe(f"replicate_to:{peer}")
            return
        self.network.send(
            self.id, peer,
            append_entries(self.disk.current_term, self.id, prev_index, prev_term, entries, self.commit_index),
        )

    def on_message(self, src, msg):
        if not self.alive:
            return
        term = msg.get("term", 0)
        if term > self.disk.current_term:
            self._become_follower(term)
        mtype = msg["type"]
        if mtype == "request_vote":
            self._handle_request_vote(src, msg)
        elif mtype == "request_vote_resp":
            self._handle_request_vote_resp(src, msg)
        elif mtype == "append_entries":
            self._handle_append_entries(src, msg)
        elif mtype == "append_entries_resp":
            self._handle_append_entries_resp(src, msg)

    def _handle_request_vote(self, src, msg):
        term = msg["term"]
        grant = False
        if term == self.disk.current_term:
            try:
                last_term = self.disk.last_term()
            except DiskCorruptionDetected:
                self._fail_safe("handle_request_vote:last_term")
                return
            last_index = len(self.disk.log)
            log_ok = (msg["last_log_term"] > last_term) or (
                msg["last_log_term"] == last_term and msg["last_log_index"] >= last_index
            )
            if self.disk.voted_for in (None, msg["candidate_id"]) and log_ok:
                grant = True
                self.disk.persist_meta(self.disk.current_term, msg["candidate_id"])
                self._arm_election_timer()
        self.network.send(self.id, src, request_vote_resp(self.disk.current_term, grant))

    def _handle_request_vote_resp(self, src, msg):
        if self.role != "candidate" or msg["term"] != self.disk.current_term:
            return
        if msg["vote_granted"]:
            self.votes_received.add(src)
            if len(self.votes_received) > (len(self.peers) + 1) // 2:
                self._become_leader()

    def _entry_matches(self, idx, term):
        try:
            return self.disk.read(idx)[0] == term
        except DiskCorruptionDetected:
            return False

    def _handle_append_entries(self, src, msg):
        term = msg["term"]
        if term < self.disk.current_term:
            self.network.send(self.id, src, append_entries_resp(self.disk.current_term, False, 0))
            return
        self.role = "follower"
        self.leader_id = src
        self._arm_election_timer()
        prev_index = msg["prev_log_index"]
        prev_term = msg["prev_log_term"]
        if prev_index > 0:
            if prev_index > len(self.disk.log) or not self._entry_matches(prev_index - 1, prev_term):
                self.network.send(self.id, src, append_entries_resp(self.disk.current_term, False, 0))
                return
        insert_at = prev_index
        for i, entry in enumerate(msg["entries"]):
            idx = insert_at + i
            entry = tuple(entry)
            if idx < len(self.disk.log):
                if not self._entry_matches(idx, entry[0]):
                    self.disk.truncate_from(idx)
                    self.disk.append([entry])
            else:
                self.disk.append([entry])
        if msg["leader_commit"] > self.commit_index:
            self.commit_index = min(msg["leader_commit"], len(self.disk.log))
        self._apply_committed()
        match_index = prev_index + len(msg["entries"])
        self.network.send(self.id, src, append_entries_resp(self.disk.current_term, True, match_index))

    def _handle_append_entries_resp(self, src, msg):
        if self.role != "leader" or msg["term"] != self.disk.current_term:
            return
        if msg["success"]:
            self.match_index[src] = max(self.match_index.get(src, 0), msg["match_index"])
            self.next_index[src] = self.match_index[src] + 1
            self._advance_commit_index()
        else:
            self.next_index[src] = max(1, self.next_index.get(src, 1) - 1)
            self._replicate_to(src)

    def _advance_commit_index(self):
        for n in range(len(self.disk.log), self.commit_index, -1):
            count = 1 + sum(1 for p in self.peers if self.match_index.get(p, 0) >= n)
            if count <= (len(self.peers) + 1) // 2:
                continue
            try:
                term_at_n = self.disk.read(n - 1)[0]
            except DiskCorruptionDetected:
                self._fail_safe("advance_commit_index")
                return
            if term_at_n == self.disk.current_term:
                self.commit_index = n
                self._apply_committed()
                break

    def _apply_committed(self):
        while self.alive and self.last_applied < self.commit_index:
            try:
                term, command = self.disk.read(self.last_applied)
            except DiskCorruptionDetected:
                self._fail_safe("apply_committed")
                return
            self.last_applied += 1
            self.checker.record_apply(self.id, self.last_applied, term, command, self.sim.now_ns)
            if command and command[0] == "put":
                self.state_machine[command[1]] = command[2]

    def client_request(self, command):
        if self.role != "leader":
            return {"ok": False, "leader_hint": self.leader_id}
        entry = (self.disk.current_term, command)
        self.disk.append([entry])
        for peer in self.peers:
            self._replicate_to(peer)
        self._advance_commit_index()
        return {"ok": True, "index": len(self.disk.log)}

    def crash(self):
        self.alive = False

    def restart(self):
        self.alive = True
        self.role = "follower"
        self.leader_id = None
        self.commit_index = 0
        self.last_applied = 0
        self._arm_election_timer()
