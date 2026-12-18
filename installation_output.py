"""Locally authorized, explicitly armed output for a documented installation."""
import time
from ipaddress import IPv4Address
from socket import AF_INET, SOCK_DGRAM, socket

from commissioning import MANUAL_ATTRIBUTES

# Strobe is transmitted only when a fixture's review explicitly lists it; its range must
# then sit inside the review's strobe channel limit (checked by the output plan).
# Service slots (reset, lamp, macros) stay protected at their reviewed safe values.
TRANSMITTABLE_ATTRIBUTES = MANUAL_ATTRIBUTES | {"Strobe"}
from hardware_drivers import USB_DRIVERS
from output_transport import RoutedOutput
from playback_mix import mix_levels
from production_preview import OutputPlan, PatchEntry, SimulatedOutput


class Installation:
    def __init__(self, patch, config):
        if patch.simulation_only:
            raise ValueError("Virtual shows cannot drive the installation")
        from rdm_import import mapping_problems
        unconfirmed=mapping_problems(patch)
        if unconfirmed:
            raise ValueError("Confirm the channel mapping of imported RDM fixtures before physical control:\n"
                             +"\n".join(unconfirmed[:8])+("\n…" if len(unconfirmed)>8 else ""))
        self.patch=patch
        self.config=config
        self.entries={}
        self.allowed={}
        # Reviews saved before safe-frame evidence was recorded are still accepted (show
        # compatibility), but their values were typed without sources: the console says so.
        self.unreviewed=[record["entry"]["name"] for record in config["fixtures"]
                         if record.get("safe_review") is None and isinstance(record.get("entry"),dict)]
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
            if not ranges or set(ranges)-TRANSMITTABLE_ATTRIBUTES or "Dimmer" not in ranges:
                raise ValueError("Review the dimmer and transmitted attributes. Service slots are protected.")
            if "Strobe" in ranges and ("Strobe" not in entry.channel_limits
                                       or not entry.channel_limits["Strobe"][0]<=ranges["Strobe"][0]
                                       <=ranges["Strobe"][1]<=entry.channel_limits["Strobe"][1]):
                raise ValueError("Strobe needs a reviewed range inside the fixture's strobe limit")
            channels=fixture.channels
            from safe_frame import check_review
            if len(entry.safe_slots)!=fixture.footprint:
                raise ValueError(f"{entry.name}: the safe frame needs one value per slot")
            check_review(record.get("safe_review"),list(entry.safe_slots),entry.name)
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
            driver = USB_DRIVERS.get(route["protocol"])
            if driver:
                usb_ports.append(driver.endpoint(route))
            elif route["protocol"] in ("Art-Net","sACN"):
                host=IPv4Address(route["host"])
                if host.is_multicast or host.is_unspecified or str(host)=="255.255.255.255":
                    raise ValueError("Use an explicit unicast receiver")
            else:
                raise ValueError("Unknown output protocol")
        if len(usb_ports)!=len(set(usb_ports)):
            raise ValueError("A single-port USB interface cannot be assigned to multiple universes")

    @staticmethod
    def patch_signature(patch):
        return tuple((name,f.universe,f.address,f.footprint,f.group,tuple(sorted(f.channels.items())))
                     for name,f in patch.fixtures.items())

    def snapshot(self,app,clamp=False):
        if (app.patch is not self.patch or app.patch.simulation_only
                or self.patch_signature(app.patch)!=self.signature):
            raise ValueError("The reviewed patch changed")
        intensities=mix_levels(app.patch,app.cues,app.faders,app.flashes,app.group_masters,app.master.get())
        # The authoritative resolved state (programmer, playback, movement, intensity/colour
        # effects, live Pixel Map): the same values the Visualizer draws.
        from lighting_state import resolve_app
        elapsed=time.monotonic()-getattr(app,"effect_start",time.monotonic())
        resolved=resolve_app(app,intensities,elapsed,names=list(self.allowed))
        result={}
        for name,ranges in self.allowed.items():
            values,intensity,changed=resolved[name]
            result[name]={}
            for attribute,(low,high) in ranges.items():
                level=values[attribute]
                if attribute=="Dimmer":
                    level=intensity
                fine=attribute+"Fine"
                if attribute in ("Pan","Tilt","Dimmer") and fine in values:
                    if attribute=="Dimmer":
                        # Playback mix represents intensity at 8-bit resolution.
                        level*=257
                    else:
                        level=level*256+values[fine]
                if attribute in changed or clamp:
                    # Effects (and live control, where the reviewed range is a soft limit) move
                    # within the reviewed envelope; they never leave it.
                    level=max(low,min(high,level))
                elif not low<=level<=high:
                    raise ValueError(f"{name}: {attribute} is outside the reviewed range")
                result[name][attribute]=level
        return result


class InstallationOutput(SimulatedOutput):
    def __init__(self,installation,watchdog=.5):
        super().__init__(installation.plan,watchdog=watchdog)
        self.last_written_frames = {}
        self.route_protocols = sorted({route["protocol"] for route in installation.routes.values()})
        self.usb={}
        self.ports=[]
        self.sock=None
        self.network=None
        routes={}
        try:
            for universe,route in installation.routes.items():
                driver = USB_DRIVERS.get(route["protocol"])
                if driver:
                    writer, handle = driver.open(route, int(universe))
                    self.ports.append(handle)
                    self.usb[int(universe)] = writer
                else:
                    routes[int(universe)]=(route["protocol"],route["host"])
            if routes:
                self.sock=socket(AF_INET,SOCK_DGRAM)
                self.sock.settimeout(.05)
                from network_dmx import persistent_cid
                self.network=RoutedOutput(self.sock,routes,cid=persistent_cid() if any(
                    protocol=="sACN" for protocol,_host in routes.values()) else None)
        except BaseException:
            try:
                self.close()
            except OSError:
                pass
            raise

    def _emit(self,frames):
        errors=[]
        writers=[(f"U{u}",w) for u,w in self.usb.items()]+([("Network",self.network)] if self.network else [])
        for route,writer in writers:
            try:
                writer.send(frames)
            except OSError as exc:
                errors.append(str(exc))
                timing=getattr(self,"timing",None)
                if timing is not None:
                    timing.error(route,str(exc))
        if errors:
            raise OSError(" | ".join(errors))
        self.last_written_frames = frames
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
