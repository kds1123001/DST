import heapq

from .rng import DeterministicRandom


class Event:
    __slots__ = ("time", "seq", "callback", "args")

    def __init__(self, time, seq, callback, args):
        self.time = time
        self.seq = seq
        self.callback = callback
        self.args = args

    def __lt__(self, other):
        return (self.time, self.seq) < (other.time, other.seq)


class Simulator:
    def __init__(self, seed):
        self.rng = DeterministicRandom(seed)
        self.now_ns = 0
        self._queue = []
        self._seq = 0
        self.running = True
        self.log_trace = False
        self.event_log = []

    def schedule(self, delay_ns, callback, *args):
        assert delay_ns >= 0
        t = self.now_ns + delay_ns
        self._seq += 1
        heapq.heappush(self._queue, Event(t, self._seq, callback, args))
        return self._seq

    def schedule_at(self, time_ns, callback, *args):
        self._seq += 1
        heapq.heappush(self._queue, Event(time_ns, self._seq, callback, args))
        return self._seq

    def run_until(self, end_time_ns, max_events=None):
        count = 0
        while self._queue and self.running:
            if self._queue[0].time > end_time_ns:
                break
            event = heapq.heappop(self._queue)
            self.now_ns = event.time
            if self.log_trace:
                self.event_log.append((event.time, event.seq, event.callback.__qualname__))
            event.callback(*event.args)
            count += 1
            if max_events and count >= max_events:
                break
        if self.now_ns < end_time_ns:
            self.now_ns = end_time_ns
        return count
