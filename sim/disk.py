import hashlib


class DiskCorruptionDetected(Exception):
    pass


def _entry_checksum(term, cmd):
    return hashlib.sha1(repr((term, cmd)).encode()).hexdigest()


class VirtualDisk:
    def __init__(self, sim, node_id):
        self.sim = sim
        self.node_id = node_id
        self.current_term = 0
        self.voted_for = None
        self.log = []
        self.corrupted_indices = set()

    def persist_meta(self, term, voted_for):
        self.current_term = term
        self.voted_for = voted_for

    def append(self, entries):
        for term, cmd in entries:
            self.log.append((term, cmd, _entry_checksum(term, cmd)))

    def truncate_from(self, index):
        self.log = self.log[:index]
        self.corrupted_indices = {i for i in self.corrupted_indices if i < index}

    def read(self, index):
        term, cmd, checksum = self.log[index]
        if _entry_checksum(term, cmd) != checksum:
            raise DiskCorruptionDetected(
                f"node {self.node_id}: checksum mismatch reading log index {index + 1}"
            )
        return term, cmd

    def last_term(self):
        if not self.log:
            return 0
        return self.read(len(self.log) - 1)[0]

    def corrupt_random_entry(self, rng):
        if not self.log:
            return None
        idx = rng.randint(0, len(self.log) - 1)
        term, cmd, checksum = self.log[idx]
        if cmd is not None:
            cmd = tuple(list(cmd[:-1]) + [_mutate(cmd[-1])])
        self.log[idx] = (term, cmd, checksum)
        self.corrupted_indices.add(idx)
        return idx + 1


def _mutate(value):
    if isinstance(value, int):
        return value + 1
    if isinstance(value, str):
        return value + "_x"
    return value
