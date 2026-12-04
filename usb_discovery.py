"""USB identity hints and RDM reply parsing."""
import struct

def interface_identity(description,manufacturer,product):
    name=" ".join(part or "" for part in (manufacturer,product,description)).upper()
    if "ENTTEC" in name and "DMX USB PRO" in name:
        if "MK2" in name or "MKII" in name:
            return "DMX USB Pro Mk2","Vendor RDM capable · Pulse transport pending"
        return "DMX USB Pro","Vendor RDM with firmware 2.4 · probe pending"
    if "ENTTEC" in name and ("OPEN DMX USB" in name or "OPEN DMX" in name):
        return "Open DMX USB","DMX only · no RDM"
    return product or description or "Unknown serial device","Protocols unverified"


def usb_interfaces():
    from serial.tools import list_ports
    rows=[]
    for p in list_ports.comports():
        model,capabilities=interface_identity(p.description,p.manufacturer,p.product)
        rows.append({"port":p.device,"description":p.description,"manufacturer":p.manufacturer or "",
                     "vid":p.vid,"pid":p.pid,"serial":p.serial_number or "",
                     "model":model,"connection":"USB enumerated","capabilities":capabilities,
                     "rdm_verified":False,
                     "candidate":p.vid==0x0403 or "enttec" in ((p.description or "")+" "+(p.manufacturer or "")).lower()})
    return sorted(rows,key=lambda d:(d["model"]!="DMX USB Pro",not d["candidate"],d["port"]))

def parse_rdm_response(packet, expected_uid=None, expected_pid=None):
    p=bytes(packet)
    if len(p)<26 or p[:2]!=b"\xcc\x01" or p[2]+2!=len(p) or p[2]!=24+p[23]:
        raise ValueError("Invalid RDM response length")
    if sum(p[:-2])&65535 != int.from_bytes(p[-2:],"big"):
        raise ValueError("Invalid RDM checksum")
    uid=int.from_bytes(p[9:15],"big")
    pid=int.from_bytes(p[21:23],"big")
    if expected_uid is not None and uid!=expected_uid: raise ValueError("Unexpected responder")
    if expected_pid is not None and pid!=expected_pid: raise ValueError("Unexpected parameter")
    if p[20]!=0x21 or p[16]!=0: raise ValueError("Expected acknowledged GET response")
    return uid,pid,p[24:-2]

def device_info(payload):
    if len(payload)!=19: raise ValueError("Invalid DEVICE_INFO length")
    protocol,model,category,software,footprint,personality,count,address,subdevices,sensors=struct.unpack(">HHHIHBBHHB",payload)
    return {"model_id":model,"category":category,"footprint":footprint,"address":address,
            "personality":personality,"personality_count":count,"software":software,"sensor_count":sensors}
