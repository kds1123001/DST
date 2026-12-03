class ChaosScheduler:
    def __init__(self, sim, network, nodes, disks, enabled=True):
        self.sim = sim
        self.network = network
        self.nodes = nodes
        self.disks = disks
        self.rng = sim.rng
        self.enabled = enabled

        if self.enabled:
            self.network.drop_prob = 0.02
            self.network.corrupt_prob = 0.01
            self.network.dup_prob = 0.01
            self._schedule_next()

    def _schedule_next(self):
        # Schedule a fault or recovery event every 200ms - 1.5s of virtual time
        delay_ns = self.rng.randint(200_000_000, 1_500_000_000)
        self.sim.schedule(delay_ns, self._inject_fault)

    def _inject_fault(self):
        node_ids = list(self.nodes.keys())
        action = self.rng.choice([
            "partition",
            "heal",
            "crash",
            "restart",
            "corrupt_disk",
            "net_spike",
        ])

        if action == "partition" and len(node_ids) >= 2:
            a, b = self.rng.sample(node_ids, 2)
            self.network.partition(a, b)
        elif action == "heal":
            self.network.heal_all()
        elif action == "crash":
            alive = [nid for nid, n in self.nodes.items() if n.alive]
            # Keep at least a majority alive most of the time so cluster can make progress
            if len(alive) > (len(node_ids) // 2):
                victim = self.rng.choice(alive)
                self.nodes[victim].crash()
        elif action == "restart":
            dead = [nid for nid, n in self.nodes.items() if not n.alive]
            if dead:
                target = self.rng.choice(dead)
                self.nodes[target].restart()
        elif action == "corrupt_disk":
            target = self.rng.choice(node_ids)
            self.disks[target].corrupt_random_entry(self.rng)
        elif action == "net_spike":
            self.network.drop_prob = 0.25
            self.network.corrupt_prob = 0.15
            self.sim.schedule(400_000_000, self._reset_net_rates)

        self._schedule_next()

    def _reset_net_rates(self):
        self.network.drop_prob = 0.02
        self.network.corrupt_prob = 0.01