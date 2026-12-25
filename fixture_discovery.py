"""Review RDM evidence and prepare an atomic simulation-only patch addition."""
import capacity
from dataclasses import dataclass

from enttec_rdm import EnttecRdm, SimulatedWidget
from fixture_intelligence import validate_profile
from patch_engine import Fixture
from patch_exchange import plan_patch
from rdm_discovery import RdmDiscovery, SimulatedRdmBus


@dataclass(frozen=True)
class DiscoveredFixture:
    uid: int
    info: dict
    sensors: tuple
    candidates: tuple
    issue: str = ""


def collect(client,profiles,*,sensor_limit=8):
    profiles=tuple(validate_profile(profile) for profile in profiles)
    rows=[]
    for uid in client.discover_uids(limit=512,max_queries=8192):
        try:
            info=client.device_info(uid)
        except (ValueError,TimeoutError) as exc:
            rows.append(DiscoveredFixture(uid,{},(),(),str(exc)))
            continue
        candidates=tuple(p for p in profiles if p["footprint"]==info["footprint"] and
                         p.get("rdm") and all(info.get(key)==value for key,value in p["rdm"].items()))
        sensors=[]
        issue=""
        try:
            info["personality_label"]=client.personality_description(uid,info["personality"],info["footprint"])
        except ValueError as exc:
            issue=str(exc)
        for number in range(min(info["sensor_count"],sensor_limit)):
            try:
                definition=client.sensor_definition(uid,number)
            except ValueError:
                definition=None
            try:
                value=client.sensor_value(uid,number)
            except ValueError:
                value=None
            sensors.append({"definition":definition,"value":value})
        address=info["address"]
        valid=1<=info["footprint"]<=512 and 1<=address<=513-info["footprint"]
        rows.append(DiscoveredFixture(uid,info,tuple(sensors),candidates,
                                      issue if valid else "Address unassigned or outside the universe"))
    return rows


def overlaps(rows):
    conflicts=set()
    end=0
    previous=None
    for row in sorted((row for row in rows if not row.issue),key=lambda row:row.info["address"]):
        start=row.info["address"]
        if start<=end:
            conflicts.update((row.uid,previous))
        candidate_end=start+row.info["footprint"]-1
        if candidate_end>end:
            end,previous=candidate_end,row.uid
    return conflicts


def plan_additions(patch,rows,selected,universe,group):
    if not capacity.valid_universe(universe):
        raise ValueError(capacity.universe_words())
    if not group or not group.strip() or len(group)>64 or not group.isprintable():
        raise ValueError("Enter a printable group name")
    if patch.fixtures and not patch.simulation_only:
        raise ValueError("Open an empty or simulation-only show before adding simulated responders")
    rows=list(rows)
    ids=set(selected)
    if not ids or not ids<={row.uid for row in rows}:
        raise ValueError("Select at least one discovered fixture")
    conflicts=overlaps(rows)
    incoming={}
    for row in rows:
        if row.uid not in ids:
            continue
        uid=f"{row.uid:012X}"
        if row.issue or row.uid in conflicts or len(row.candidates)!=1:
            raise ValueError(f"{uid}: resolve the address or profile issue before adding")
        profile=row.candidates[0]
        name=f"{profile['model'][:64]} {uid}"
        if name in patch.fixtures:
            raise ValueError(f"{uid} is already in the patch")
        incoming[name]=Fixture(name,universe,row.info["address"],profile["footprint"],
                               dict(profile["channels"]),group.strip())
    plan_patch(patch,incoming)
    return incoming


def simulated_scan(*,sample_overlap=False,profiles=()):
    demo={"manufacturer":"Pulse simulation","model":"Demo head","footprint":16,"preview_only":True,
          "channels":{"Dimmer":1,"Pan":2,"PanFine":3,"Tilt":4,"TiltFine":5,"Red":6,"Green":7,"Blue":8},
          "rdm":{"manufacturer_id":0x1234,"model_id":1,"personality":1}}
    response={"model_id":1,"footprint":16,"manufacturer":"Pulse simulation","model":"Demo head",
              "firmware_label":"Sim 1.0","personality":1,"personality_count":2,
              "supported_parameters":[0x00E0,0x00E1,0x0200,0x0201],"personality_names":{1:"16-channel preview"},
              "sensors":[(23,18,27,24)],"sensor_definitions":{0:((0,1,0,-20,120,0,90,3),"Temperature")}}
    bus=SimulatedRdmBus({0x123400000001:dict(response,address=1),
                        0x123400000002:dict(response,address=9 if sample_overlap else 17),
                        0x123400000003:dict(response,address=49,model_id=9,model="Unknown head")})
    widget=EnttecRdm(SimulatedWidget(bus),simulated=True)
    identity=widget.probe()
    client=RdmDiscovery(widget.controller_uid,widget.exchange)
    all_profiles=[demo]+[profile for profile in profiles if profile!=demo]
    return collect(client,all_profiles),identity,bus.collisions
