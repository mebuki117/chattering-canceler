from dataclasses import dataclass


@dataclass
class Button:
    down: float | None = None
    up: float | None = None
    blocked: bool = False
    previous_cycle: float = float('inf')
    duration: float = 0

    def event(self, pressed, now, limit, auto, interval=85, use_cycle=True):
        if not pressed:
            if self.down is None:
                return False, None
            self.duration = now - self.down
            self.down = None
            self.up = now
            block, self.blocked = self.blocked, False
            return block, None
        if self.down is not None:
            return self.blocked, None
        self.down = now
        if self.up is None:
            return False, None
        gap = now - self.up
        cycle = gap + self.duration
        rapid = auto and max(self.previous_cycle, cycle) <= interval
        self.previous_cycle = cycle
        elapsed = cycle if use_cycle else gap
        self.blocked = elapsed < limit and not rapid
        return self.blocked, (gap, cycle, rapid)
