import hashlib


def _checksum(msg):
    data = {k: v for k, v in msg.items() if k != "_checksum"}
    return hashlib.sha1(repr(sorted(data.items())).encode()).hexdigest()


class Network:
    def __init__(self, sim):
        self.sim = sim
        self.rng = sim.rng
        self.partitions = set()
        self.drop_prob = 0.0
        self.corrupt_prob = 0.0
        self.dup_prob = 0.0
        self.base_latency_ns = 1_000_000
        self.jitter_ns = 3_000_000
        self.nodes = {}
        self.messages_sent = 0
        self.messages_dropped = 0
        self.messages_corrupted = 0

    def register(self, node_id, node):
        self.nodes[node_id] = node

    def partitioned(self, a, b):
        return (a, b) in self.partitions or (b, a) in self.partitions

    def partition(self, a, b):
        self.partitions.add((a, b))

    def heal(self, a, b):
        self.partitions.discard((a, b))
        self.partitions.discard((b, a))

    def heal_all(self):
        self.partitions.clear()

    def send(self, src, dst, msg):
        self.messages_sent += 1
        if self.partitioned(src, dst):
            return
        if self.rng.random() < self.drop_prob:
            self.messages_dropped += 1
            return
        payload = dict(msg)
        payload["_checksum"] = _checksum(payload)
        if self.rng.random() < self.corrupt_prob:
            payload = self._corrupt(payload)
            self.messages_corrupted += 1
        delay = self.base_latency_ns + self.rng.randint(0, self.jitter_ns)
        self.sim.schedule(delay, self._deliver, dst, src, payload)
        if self.rng.random() < self.dup_prob:
            delay2 = self.base_latency_ns + self.rng.randint(0, self.jitter_ns)
            self.sim.schedule(delay2, self._deliver, dst, src, payload)

    def _corrupt(self, msg):
        corrupted = dict(msg)
        if isinstance(corrupted.get("term"), int):
            corrupted["term"] = max(0, corrupted["term"] + self.rng.choice([-1, 1, 2]))
        elif corrupted.get("entries"):
            entries = list(corrupted["entries"])
            idx = self.rng.randint(0, len(entries) - 1)
            term, cmd = entries[idx]
            entries[idx] = (term + 1, cmd)
            corrupted["entries"] = entries
        else:
            corrupted["vote_granted"] = not corrupted.get("vote_granted", False)
        return corrupted

    def _deliver(self, dst, src, msg):
        node = self.nodes.get(dst)
        if node is None or not node.alive:
            return
        if _checksum(msg) != msg.get("_checksum"):
            self.messages_dropped += 1
            return
        node.on_message(src, msg)
