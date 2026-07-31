class ClientWorkload:
    def __init__(self, sim, nodes, interval_ns=100_000_000):
        self.sim = sim
        self.nodes = nodes
        self.node_ids = sorted(nodes.keys())
        self.interval_ns = interval_ns
        self.leader_hint = None
        self.counter = 0
        self.completed = 0
        self._schedule_next()

    def _schedule_next(self):
        self.sim.schedule(self.interval_ns, self._fire)

    def _fire(self):
        self.counter += 1
        key = f"k{self.counter % 20}"
        val = self.counter
        if self.leader_hint in self.nodes and self.nodes[self.leader_hint].alive:
            target = self.leader_hint
        else:
            target = self.sim.rng.choice(self.node_ids)
        node = self.nodes[target]
        result = node.client_request(("put", key, val))
        if result["ok"]:
            self.leader_hint = target
            self.completed += 1
        else:
            self.leader_hint = result.get("leader_hint")
        self._schedule_next()
