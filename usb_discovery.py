"""USB enumeration and RDM parsing; no active discovery transport yet."""
import struct

def usb_interfaces():
    from serial.tools import list_ports
    return [{"port":p.device,"description":p.description,"manufacturer":p.manufacturer or "",
             "vid":p.vid,"pid":p.pid,"serial":p.serial_number or "",
             "candidate":p.vid==0x0403 or "enttec" in ((p.description or "")+" "+(p.manufacturer or "")).lower()}
            for p in list_ports.comports()]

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
