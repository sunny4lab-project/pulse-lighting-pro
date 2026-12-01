"""Bench-test output session. Zero frames are not a verified fixture-safe state."""
import time

class OutputController:
    def __init__(self, transport, universes, clock=time.monotonic):
        self.transport=transport
        self.universes=frozenset(universes)
        if not self.universes or any(type(u) is not int or not 1<=u<=256 for u in self.universes):
            raise ValueError("Invalid output universes")
        self.clock=clock
        self.armed=False
        self.fault=None
        self.shutdown_fault=None
        self.last_send=None
    def arm(self, *, bench_confirmed=False):
        if not bench_confirmed or self.fault: raise RuntimeError("Bench confirmation and fault-free session required")
        self.armed=True
        self.last_send=self.clock()
    def send(self, frames):
        if not self.armed: return False
        try:
            if set(frames)!=self.universes or any(len(f)!=512 for f in frames.values()):
                raise ValueError("Output universe set or frame size changed")
            self.transport.send({u:bytes(f) for u,f in frames.items()})
            self.last_send=self.clock()
            return True
        except Exception as exc:
            self.fault=str(exc)
            self.disarm()
            raise
    def disarm(self):
        was_armed=self.armed
        self.armed=False
        if was_armed:
            try: self.transport.send({u:bytes(512) for u in self.universes})
            except Exception as exc:
                self.shutdown_fault=str(exc)
                self.fault=self.fault or self.shutdown_fault
    def check_timeout(self, seconds=.5):
        if self.armed and self.clock()-self.last_send>seconds:
            self.fault="Output heartbeat expired"
            self.disarm()
        return self.armed
