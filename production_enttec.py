"""Multi-interface ENTTEC acceptance transport. Physical activation is disabled."""
from output_transport import UsbOutput
from production_preview import SimulatedOutput


class ProductionEnttecOutput(SimulatedOutput):
    """Reuse the acceptance scheduler with ENTTEC packet writers on mock ports."""

    def __init__(self, plan, routes, *, mock=False, **timing):
        if mock is not True:
            raise PermissionError("Production ENTTEC is locked pending engineering and physical acceptance")
        if set(routes) != set(plan.safe_frames()):
            raise ValueError("Every patched universe requires exactly one ENTTEC interface")
        if len({id(port) for port in routes.values()}) != len(routes):
            raise ValueError("Use a separate ENTTEC interface for each universe")
        if any(not isinstance(port, EnttecCapture) for port in routes.values()):
            raise PermissionError("Only in-memory ENTTEC captures are accepted by this build")
        super().__init__(plan, **timing)
        self._writers = {universe: UsbOutput(port, universe) for universe, port in routes.items()}

    def _emit(self, frames):
        errors = []
        for universe, writer in self._writers.items():
            try:
                writer.send(frames)
            except OSError as exc:
                errors.append(f"universe {universe}: {exc}")
        if errors:
            raise OSError("; ".join(errors))
        self.frames_sent += 1

    def diagnostics(self):
        return {"measurement": "mock host writes", "physical_output_enabled": False,
                "fault": self.fault, "complete_cycles": self.frames_sent,
                "routes": {u: writer.diagnostics() for u, writer in self._writers.items()}}


class EnttecCapture:
    """Bounded fake serial sink with controllable transport failures."""

    def __init__(self):
        self.last_packet = None
        self.short_write = False
        self.disconnected = False

    def write(self, packet):
        if self.disconnected:
            raise OSError("Mock interface disconnected")
        if self.short_write:
            return len(packet) - 1
        self.last_packet = bytes(packet)
        return len(packet)
