"""ANSI E1.20 packet primitives. Physical transport is not implemented here."""
def uid_bytes(uid):
    if type(uid) is not int or not 0<=uid<2**48:raise ValueError("Invalid UID")
    return uid.to_bytes(6,"big")

def request(destination,source,transaction,command,pid,data=b""):
    if command not in (0x10,0x20):raise ValueError("Only discovery and GET supported")
    if not 0<=transaction<=255 or not 0<=pid<=65535 or len(data)>231:raise ValueError("Invalid request")
    p=bytes((0xcc,1,24+len(data)))+uid_bytes(destination)+uid_bytes(source)
    p+=bytes((transaction,1,0,0,0,command))+pid.to_bytes(2,"big")+bytes((len(data),))+data
    return p+(sum(p)&65535).to_bytes(2,"big")

def unique_branch(source,transaction,lower,upper):
    if lower>upper:raise ValueError("Invalid UID range")
    return request(0xffffffffffff,source,transaction,0x10,1,uid_bytes(lower)+uid_bytes(upper))

def decode_discovery(reply):
    reply=bytes(reply)
    i=0
    while i<len(reply) and reply[i]==0xfe:i+=1
    if i<1 or reply[i:i+1]!=b"\xaa" or len(reply)-i!=17:raise ValueError("Invalid or collided discovery reply")
    encoded=reply[i+1:]
    raw=bytearray()
    for a,b in zip(encoded[::2],encoded[1::2]):
        v=a&b
        if a!=(v|0xaa) or b!=(v|0x55):raise ValueError("Discovery collision")
        raw.append(v)
    if sum(encoded[:12])!=int.from_bytes(raw[6:],"big"):raise ValueError("Discovery checksum mismatch")
    return int.from_bytes(raw[:6],"big")
