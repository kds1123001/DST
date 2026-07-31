import random


class DeterministicRandom:
    def __init__(self, seed):
        self.seed = seed
        self._r = random.Random(seed)

    def random(self):
        return self._r.random()

    def randint(self, a, b):
        return self._r.randint(a, b)

    def choice(self, seq):
        return self._r.choice(seq)

    def sample(self, seq, k):
        return self._r.sample(seq, k)
