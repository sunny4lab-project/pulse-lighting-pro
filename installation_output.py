"""Locally authorized, explicitly armed output for a documented installation."""
from ipaddress import IPv4Address
from socket import AF_INET, SOCK_DGRAM, socket

from commissioning import MANUAL_ATTRIBUTES, _open_serial, _probe
from output_transport import RoutedOutput, UsbOutput
from playback_mix import mix_levels
from production_preview import OutputPlan, PatchEntry, SimulatedOutput


class Installation:
    def __init__(self, patch, config):
        if patch.simulation_only:
            raise ValueError("Virtual shows cannot drive the installation")
        self.patch=patch
        self.entries={}
        self.allowed={}
        for record in config["fixtures"]:
            entry=PatchEntry(**record["entry"])
            fixture=patch.fixtures.get(entry.name)
            if (not fixture or entry.name in self.entries
                    or (fixture.universe,fixture.address,fixture.footprint,fixture.channels,fixture.group)
                    !=(entry.universe,entry.address,entry.profile["footprint"],entry.profile["channels"],entry.group)):
                raise ValueError("Each reviewed fixture must exactly match the current patch")
            chart=record.get("chart")
            if (entry.profile.get("preview_only") or entry.profile.get("manufacturer") in
                    (None,"Unknown","Simulation only") or not isinstance(chart,str) or not chart.strip()):
                raise ValueError("A documented manufacturer personality is required")
            ranges=record["ranges"]
            if not ranges or set(ranges)-MANUAL_ATTRIBUTES or "Dimmer" not in ranges:
                raise ValueError("Review the dimmer and transmitted attributes. Service and strobe are protected.")
            channels=fixture.channels
            if entry.safe_slots[channels["Dimmer"]-1] or (
                    "DimmerFine" in channels and entry.safe_slots[channels["DimmerFine"]-1]):
                raise ValueError("Every safe frame must have zero dimmer")
            self.entries[entry.name]=entry
            self.allowed[entry.name]=ranges
        if set(self.entries)!=patch.fixtures.keys():
            raise ValueError("Review every fixture in the installed patch")
        self.plan=OutputPlan(self.entries.values())
        for name,ranges in self.allowed.items():
            for channel,bounds in ranges.items():
                if (not isinstance(bounds,list) or len(bounds)!=2 or
                        any(type(n) is not int for n in bounds) or bounds[0]>bounds[1]):
                    raise ValueError("Enter explicit bounds for transmitted attributes")
                for value in bounds:
                    self.plan.encode({name:{channel:value}})
        self.signature=self.patch_signature(patch)
        self.routes=config["routes"]
        universes=set(self.plan.safe_frames())
        if set(self.routes)!={str(universe) for universe in universes}:
            raise ValueError("Configure exactly one output route for each patched universe")
        usb_ports=[]
        for route in self.routes.values():
            if route["protocol"]=="ENTTEC":
                if not all(route.get(key) for key in ("port","case_serial","firmware")):
                    raise ValueError("ENTTEC routes need a port, case serial and firmware")
                usb_ports.append(route["port"].casefold())
            elif route["protocol"] in ("Art-Net","sACN"):
                host=IPv4Address(route["host"])
                if host.is_multicast or host.is_unspecified or str(host)=="255.255.255.255":
                    raise ValueError("Use an explicit unicast receiver")
            else:
                raise ValueError("Unknown output protocol")
        if len(usb_ports)!=len(set(usb_ports)):
            raise ValueError("The ENTTEC 70304 has only one physical universe per interface")

    @staticmethod
    def patch_signature(patch):
        return tuple((name,f.universe,f.address,f.footprint,f.group,tuple(sorted(f.channels.items())))
                     for name,f in patch.fixtures.items())

    def snapshot(self,app):
        if (app.patch is not self.patch or app.patch.simulation_only
                or self.patch_signature(app.patch)!=self.signature):
            raise ValueError("The reviewed patch changed")
        intensities=mix_levels(app.patch,app.cues,app.faders,app.flashes,app.group_masters,app.master.get())
        result={}
        for name,ranges in self.allowed.items():
            values=app.patch.levels[name]
            result[name]={}
            for attribute,(low,high) in ranges.items():
                level=values[attribute]
                if attribute=="Dimmer":
                    level=intensities[name]
                fine=attribute+"Fine"
                if attribute in ("Pan","Tilt","Dimmer") and fine in values:
                    if attribute=="Dimmer":
                        # Playback mix represents intensity at 8-bit resolution.
                        level*=257
                    else:
                        level=level*256+values[fine]
                if not low<=level<=high:
                    raise ValueError(f"{name}: {attribute} is outside the reviewed range")
                result[name][attribute]=level
        return result


class InstallationOutput(SimulatedOutput):
    def __init__(self,installation):
        super().__init__(installation.plan)
        self.usb={}
        self.ports=[]
        self.sock=None
        self.network=None
        routes={}
        try:
            for universe,route in installation.routes.items():
                if route["protocol"]=="ENTTEC":
                    port=_open_serial(route["port"])
                    self.ports.append(port)
                    firmware=_probe(port,3,b"\0\0",5)
                    serial=_probe(port,10,b"",4)[::-1].hex()
                    if (serial!=route["case_serial"] or firmware[1] not in (1,2)
                            or f"{firmware[1]}.{firmware[0]}"!=route["firmware"]):
                        raise ValueError("ENTTEC identity or firmware differs from the reviewed installation")
                    self.usb[int(universe)]=UsbOutput(port,int(universe))
                else:
                    routes[int(universe)]=(route["protocol"],route["host"])
            if routes:
                self.sock=socket(AF_INET,SOCK_DGRAM)
                self.sock.settimeout(.05)
                self.network=RoutedOutput(self.sock,routes)
        except BaseException:
            try:
                self.close()
            except OSError:
                pass
            raise

    def _emit(self,frames):
        errors=[]
        for writer in [*self.usb.values(),*([self.network] if self.network else [])]:
            try:
                writer.send(frames)
            except OSError as exc:
                errors.append(str(exc))
        if errors:
            raise OSError(" | ".join(errors))
        self.frames_sent+=1

    def close(self):
        try:
            super().close()
        finally:
            errors = []
            handles = self.ports + ([self.sock] if self.sock else [])
            for handle in handles:
                try:
                    handle.close()
                except OSError as exc:
                    errors.append(str(exc))
            if errors:
                raise OSError(" | ".join(errors))
