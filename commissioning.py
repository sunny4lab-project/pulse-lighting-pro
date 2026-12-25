"""Isolated, single-fixture serial transport behind a reviewed build allowlist."""
from dataclasses import asdict
import hashlib
import json

from enttec_rdm import EnttecRdm, widget_packet
from output_transport import UsbOutput
from production_preview import OutputPlan, SimulatedOutput


# Engineering must populate this at build time after reviewing the analyzer
# trace and the exact adapter, fixture personality, address and safety envelope.
# Operator-entered files or UI confirmations cannot grant this permission.
REVIEWED_OUTPUT = frozenset()
REVIEWED_RDM = frozenset()
MANUAL_ATTRIBUTES = frozenset(("Dimmer","Pan","Tilt","Red","Green","Blue","White","ColorWheel",
                               "Gobo","GoboRotation","Prism","Focus","Zoom","Shutter","MovementSpeed"))


def evidence_key(entry,case_serial,usb_serial,review_id,firmware="2.4"):
    document={"entry":asdict(entry),"case_serial":case_serial,"usb_serial":usb_serial,
              "review_id":review_id,"firmware":firmware}
    return hashlib.sha256(json.dumps(document,sort_keys=True,allow_nan=False).encode()).hexdigest()


def _probe(port,label,payload,size):
    request=widget_packet(label,payload)
    if port.write(request)!=len(request):
        raise OSError("Incomplete ENTTEC identity request")
    header=port.read(4)
    if header!=bytes((0x7e,label,size,0)):
        raise OSError("Unexpected ENTTEC identity response")
    data=port.read(size+1)
    if len(data)!=size+1 or data[-1]!=0xe7:
        raise OSError("Incomplete ENTTEC identity response")
    return data[:-1]


def _open_serial(name):
    import serial
    return serial.Serial(name,57600,timeout=.1,write_timeout=.05)


def connect_reviewed_rdm(device,*,case_serial,review_id,authorize):
    usb_serial=device.get("serial","")
    identity=(case_serial,usb_serial,review_id)
    if not all(identity) or identity not in REVIEWED_RDM or authorize() is not True:
        raise PermissionError("No separate engineering acceptance covers this RDM interface")
    return _connect_rdm(device,case_serial)


def _connect_rdm(device,case_serial):
    port=_open_serial(device["port"])
    try:
        reader=object.__new__(EnttecRdm)
        reader._initialize(port,.12)
        hardware=reader.probe()
        if hardware["serial"]!=case_serial or not hardware["rdm_controller"]:
            raise PermissionError("Physical RDM requires the reviewed case serial and firmware 2.4")
        return reader
    except BaseException:
        port.close()
        raise


def connect_reviewed(entry,device,*,case_serial,review_id,authorize,refresh_hz=25,firmware="2.4"):
    usb_serial=device.get("serial","")
    if (not usb_serial or not case_serial or not review_id
            or evidence_key(entry,case_serial,usb_serial,review_id,firmware) not in REVIEWED_OUTPUT
            or authorize() is not True):
        raise PermissionError("No engineering acceptance covers this interface and isolated fixture")
    return _connect_output(entry,device,case_serial,authorize,refresh_hz,firmware)


def _connect_output(entry,device,case_serial,authorize,refresh_hz,firmware):
    plan=OutputPlan([entry])
    channels=entry.profile["channels"]
    if entry.profile.get("preview_only") or entry.profile.get("manufacturer") in (None,"Unknown","Simulation only"):
        raise ValueError("A documented manufacturer personality is required")
    if not channels["Dimmer"]:
        raise ValueError("This test needs a fixture with a dimmer channel of its own")
    if entry.safe_slots[channels["Dimmer"]-1]!=0 or (
            "DimmerFine" in channels and entry.safe_slots[channels["DimmerFine"]-1]!=0):
        raise ValueError("The fixture-safe dimmer must be zero")
    port=_open_serial(device["port"])
    try:
        version=_probe(port,3,b"\0\0",5)
        identity=_probe(port,10,b"",4)[::-1].hex()
        if identity!=case_serial or version[1] not in (1,2) or f"{version[1]}.{version[0]}"!=firmware:
            raise PermissionError("ENTTEC case serial or firmware is outside the reviewed scope")
        return _CommissioningOutput(plan,entry,port,identity,refresh_hz,authorize)
    except BaseException:
        port.close()
        raise


def connect_permitted(raw,device,authorize):
    from commissioning_permit import machine_review_key,verify_permit
    from datetime import datetime,timezone
    scope=verify_permit(raw,machine_review_key())
    if device.get("model")!="DMX USB Pro" or device.get("serial")!=scope["usb_serial"]:
        raise PermissionError("Select the exact reviewed 70304 from USB inventory")
    expires=datetime.fromisoformat(scope["expires"])
    def valid():
        return datetime.now(timezone.utc)<expires and authorize() is True
    if not valid():
        raise PermissionError("An authorized engineering session is required")
    if scope["kind"]=="read-only-rdm":
        return scope,_connect_rdm(device,scope["case_serial"])
    from production_preview import PatchEntry
    entry=PatchEntry(**scope["fixture"])
    output=_connect_output(entry,device,scope["case_serial"],valid,25,scope["firmware"])
    output._ranges=scope["attribute_ranges"]
    return scope,output


class _CommissioningOutput:
    """Manual tests only. The underlying scheduler remains separate from the GUI."""

    def __init__(self,plan,entry,port,serial,refresh_hz,authorize):
        self._session=_SerialSchedule(plan,port,entry.universe,refresh_hz)
        self._entry=entry
        self._port=port
        self._serial=serial
        self._authorize=authorize
        self._ranges=None

    def arm(self):
        if self._authorize() is not True:
            raise PermissionError("Commissioning authorization expired")
        self._session.arm(confirm_simulated=True)

    def test_attribute(self,attribute,value,*,confirmed=False):
        if confirmed is not True or self._authorize() is not True:
            self.blackout()
            raise PermissionError("Explicit authorization required for each attribute test")
        if attribute not in MANUAL_ATTRIBUTES:
            raise ValueError("Service, reset, strobe and automatic attributes are locked")
        if self._ranges is not None:
            bounds=self._ranges.get(attribute)
            if bounds is None or type(value) is not int or not bounds[0]<=value<=bounds[1]:
                raise ValueError("Attribute or value is outside the engineering permit")
        levels={self._entry.name:{attribute:value}}
        self._session.plan.encode(levels)
        self._session.release_blackout(confirm_simulated=True)
        self._session.submit(levels)

    def blackout(self):
        self._session.blackout()

    def idle_heartbeat(self):
        from time import monotonic
        engine=self._session
        with engine._lock:
            if engine._blackout_latched and not engine.fault and not engine._stop.is_set():
                engine._last=(monotonic(),engine.plan.safe_frames())

    def close(self):
        try:
            self._session.close()
        finally:
            self._port.close()

    def diagnostics(self):
        return {"measurement":"host serial writes; analyzer evidence required","serial":self._serial,
                "blackout_latched":self._session._blackout_latched,
                "fault":self._session.fault,**self._session.output.diagnostics()}


class _SerialSchedule(SimulatedOutput):
    def __init__(self,plan,port,universe,refresh_hz):
        super().__init__(plan,refresh_hz=refresh_hz,watchdog=.5)
        self.output=UsbOutput(port,universe)

    def _emit(self,frames):
        self.output.send(frames)
        self.frames_sent+=1
