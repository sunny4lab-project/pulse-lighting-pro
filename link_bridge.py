"""Read-only Ableton Link data through a separately installed local Carabiner."""
import math
import re
import socket
import time
from threading import Event, Thread


def parse_status(line):
    if not line.startswith("status {") or not line.rstrip().endswith("}"):
        return None
    values=dict(re.findall(r":(peers|bpm|beat)\s+([-+\d.eE]+)",line))
    try:
        peers,bpm,beat=int(values["peers"]),float(values["bpm"]),float(values["beat"])
    except (KeyError,ValueError):
        return None
    return (bpm,beat) if peers>0 and 20<=bpm<=300 and math.isfinite(beat) else None


class LinkBridge:
    def __init__(self):
        self.stop_flag=Event()
        self.worker=None
        self.sample=None
        self.status="Stopped"

    def start(self,port=17000):
        if self.worker is not None:
            raise RuntimeError("Stop Link bridge before restarting")
        if type(port) is not int or not 1<=port<=65535:
            raise ValueError("Invalid Link bridge port")
        self.stop_flag.clear()
        self.worker=Thread(target=self._run,args=(port,),daemon=True,name="Pulse Link bridge")
        self.worker.start()

    def _run(self,port):
        while not self.stop_flag.is_set():
            try:
                with socket.create_connection(("127.0.0.1",port),timeout=.6) as link:
                    buffer=b""
                    while not self.stop_flag.is_set():
                        link.sendall(b"status\n")
                        until=time.monotonic()+.65
                        while time.monotonic()<until:
                            while b"\n" in buffer:
                                line,buffer=buffer.split(b"\n",1)
                                message=line.decode("ascii","replace")
                                if not message.startswith("status {"):
                                    continue
                                result=parse_status(message)
                                self.sample=(*result,time.monotonic()) if result is not None else None
                                self.status="Receiving Link" if result else "Waiting for Link peer"
                            if self.stop_flag.is_set(): break
                            link.settimeout(max(.02,min(.25,until-time.monotonic())))
                            try: data=link.recv(2048)
                            except TimeoutError: break
                            if not data: raise ConnectionError("Bridge closed")
                            buffer+=data
                            if len(buffer)>8192: raise ValueError("Oversized bridge message")
                        self.stop_flag.wait(.3)
            except (OSError, ValueError):
                self.sample=None
                self.status="Link bridge disconnected · retrying"
                self.stop_flag.wait(1)

    def stop(self):
        self.stop_flag.set()
        if self.worker is not None:
            self.worker.join(2)
            if self.worker.is_alive():
                return
            self.worker=None
        self.sample=None
        self.status="Stopped"
