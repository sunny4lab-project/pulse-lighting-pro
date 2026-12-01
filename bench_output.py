from output_transport import UsbOutput
from output_controller import OutputController

class BenchSession:
    """Isolated dimmer-only bench test, not a live show output."""
    def __init__(self,patch,port,universe):
        fixtures=[f for f in patch.fixtures.values() if f.universe==universe]
        if not fixtures or any(f.footprint!=1 or f.channels!={"Dimmer":1} for f in fixtures):
            raise ValueError("Bench mode requires verified single-channel dimmer fixtures only")
        self.patch=patch
        self.port=port
        self.universe=universe
        self.signature=tuple((f.name,f.address,f.footprint,tuple(f.channels.items())) for f in fixtures)
        self.controller=OutputController(UsbOutput(port,universe),[universe])
    def tick(self,patch,master):
        current=tuple((f.name,f.address,f.footprint,tuple(f.channels.items())) for f in patch.fixtures.values() if f.universe==self.universe)
        if patch is not self.patch or current!=self.signature:
            self.controller.disarm()
            raise RuntimeError("Patch changed; reconnect bench session")
        if not self.controller.check_timeout():return False
        frame=patch.frames()[self.universe]
        frame=bytes(round(v*max(0,min(100,master))/100) for v in frame)
        return self.controller.send({self.universe:frame})
    def close(self):
        try:
            self.controller.disarm()
            if self.controller.shutdown_fault:
                raise OSError("USB shutdown frame failed: " + self.controller.shutdown_fault)
        finally:
            self.port.close()
