from threading import Event, Lock, Thread
import time

from output_transport import UsbOutput
from output_controller import OutputController

class BenchSession:
    """Isolated dimmer-only bench test, not a live show output."""
    INTERVAL=.04
    HEARTBEAT_TIMEOUT=.5

    @staticmethod
    def verify_patch(patch,universe):
        if patch.simulation_only:
            raise ValueError("Demonstration shows cannot use physical output")
        fixtures=[f for f in patch.fixtures.values() if f.universe==universe]
        if not fixtures or any(f.footprint!=1 or f.channels!={"Dimmer":1} for f in fixtures):
            raise ValueError("Bench mode requires verified single-channel dimmer fixtures only")
        return fixtures

    def __init__(self,patch,port,universe):
        fixtures=self.verify_patch(patch,universe)
        self.patch=patch
        self.port=port
        self.universe=universe
        self.signature=tuple((f.name,f.address,f.footprint,tuple(f.channels.items())) for f in fixtures)
        self.controller=OutputController(UsbOutput(port,universe),[universe])
        self._stop=Event()
        self._wake=Event()
        self._lock=Lock()
        self._worker=None
        self._latest=(time.monotonic(),bytes(512))
        self._error=None
        self._pending_blackout=False
    def start(self,*,bench_confirmed=False):
        if self._worker is not None or self._stop.is_set():
            raise RuntimeError("Create a new USB bench session before reconnecting")
        self.controller.arm(bench_confirmed=bench_confirmed)
        self._latest=(time.monotonic(),bytes(512))
        self._pending_blackout=True
        self._worker=Thread(target=self._run,name="Pulse USB bench",daemon=True)
        try:
            self._worker.start()
        except Exception:
            self._worker=None
            raise
    def submit(self,patch,master):
        current=tuple((f.name,f.address,f.footprint,tuple(f.channels.items())) for f in patch.fixtures.values() if f.universe==self.universe)
        if patch is not self.patch or current!=self.signature:
            raise RuntimeError("Patch changed; reconnect bench session")
        frame=bytearray(512)
        if not patch.blackout:
            factor=max(0,min(100,master))/100
            for name,address,_,_ in self.signature:
                frame[address-1]=round(patch.levels[name]["Dimmer"]*factor)
        with self._lock:
            if self._error is not None:
                raise RuntimeError(str(self._error)) from self._error
            stamp=time.monotonic()
            if stamp-self._latest[0]>self.HEARTBEAT_TIMEOUT:
                raise RuntimeError("Preview heartbeat expired")
            self._latest=(stamp,bytes(frame))
    def blackout(self):
        with self._lock:
            stamp,_=self._latest
            self._latest=(stamp,bytes(512))
            self._pending_blackout=True
            self._wake.set()
    def _run(self):
        try:
            deadline=time.monotonic()
            while not self._stop.is_set():
                self._wake.wait(max(0,deadline-time.monotonic()))
                with self._lock:
                    self._wake.clear()
                    stamp,frame=self._latest
                    if self._pending_blackout:
                        frame=bytes(512)
                        self._pending_blackout=False
                if self._stop.is_set():
                    break
                if time.monotonic()-stamp>self.HEARTBEAT_TIMEOUT:
                    raise RuntimeError("Preview heartbeat expired")
                self.controller.send({self.universe:frame})
                deadline=max(deadline+self.INTERVAL,time.monotonic())
        except Exception as exc:
            with self._lock:
                self._error=exc
        finally:
            self.controller.disarm()
    def close(self):
        self._stop.set()
        self._wake.set()
        try:
            if self._worker is None:
                self.controller.disarm()
            else:
                self._worker.join()
            if self.controller.shutdown_fault:
                raise OSError("USB shutdown frame failed: " + self.controller.shutdown_fault)
        finally:
            self.port.close()
