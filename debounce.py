from dataclasses import dataclass


@dataclass
class Button:
    down: float | None = None
    up: float | None = None
    blocked: bool = False
    previous_cycle: float = float('inf')
    duration: float = 0

    double_blocked: bool = False
    confirm_blocked: bool = False
    pending: bool = False
    protected: bool = False

    def event(self, pressed, now, limit, auto, interval=85, use_cycle=True, rule=None,
              confirm=0, target=35):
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
        if confirm:
            # Only future presses can be protected. Never replay the suppressed pair.
            rapid = limit > 0 and (
                (self.protected and cycle <= (interval if auto else confirm))
                or (self.pending and cycle <= confirm)
                or max(self.previous_cycle, cycle) <= (min(confirm, interval) if auto else confirm))
        else:
            rapid = auto and max(self.previous_cycle, cycle) <= interval
        elapsed = cycle if use_cycle else gap
        self.confirm_blocked = (confirm > 0 and limit > 0 and not rapid
                                and elapsed >= limit and cycle < target)
        self.double_blocked = (limit > 0 and not rapid and elapsed >= limit and not self.confirm_blocked
                               and rule is not None and rule['enabled']
                               and self.previous_cycle != float('inf')
                               and rule['lower'] <= self.previous_cycle
                               and (rule['upper'] == 0 or self.previous_cycle < rule['upper'])
                               and (rule['threshold'] == 0 or cycle < rule['threshold']))
        self.previous_cycle = cycle
        self.blocked = (elapsed < limit and not rapid) or self.confirm_blocked or self.double_blocked
        self.pending = bool(confirm and self.blocked)
        self.protected = bool(confirm and rapid)
        return self.blocked, (gap, cycle, rapid)
