"""Read-only ProPresenter slide monitor for local preview cue mappings."""
from http.client import HTTPConnection, HTTPException
import json
from threading import Event, Lock, Thread


def read_slide(port, connection_factory=HTTPConnection):
    connection=connection_factory("127.0.0.1",port,timeout=.8)
    try:
        connection.request("GET","/v1/presentation/slide_index",headers={"Accept":"application/json"})
        response=connection.getresponse()
        if response.status!=200:
            raise OSError(f"ProPresenter returned HTTP {response.status}")
        data=response.read(65537)
        if len(data)>65536:
            raise ValueError("ProPresenter response exceeds 64 KiB")
        payload=json.loads(data)
        index=payload["presentation_index"]
        if index is None:
            return None
        slide,presentation=index["index"],index["presentation_id"]["name"]
        if (type(slide) is not int or not 0<=slide<=1_000_000 or not isinstance(presentation,str)
                or not 1<=len(presentation)<=240 or not presentation.isprintable()):
            raise ValueError("Invalid ProPresenter slide index")
        return presentation,slide
    finally:
        connection.close()


class PresenterInput:
    def __init__(self,read=read_slide):
        self.read=read
        self.worker=None
        self._stop=Event()
        self._lock=Lock()
        self._status="ProPresenter disconnected"
        self._change=None

    @property
    def status(self):
        with self._lock:
            return self._status

    @property
    def active(self):
        return self.worker is not None and self.worker.is_alive()

    def start(self,port):
        if self.active:
            raise RuntimeError("Disconnect ProPresenter before reconnecting")
        if type(port) is not int or not 1<=port<=65535:
            raise ValueError("Invalid ProPresenter port")
        self._stop.clear()
        with self._lock:
            self._status="Waiting for local ProPresenter"
            self._change=None
        self.worker=Thread(target=self._poll,args=(port,),daemon=True,name="Pulse ProPresenter")
        self.worker.start()

    def _poll(self,port):
        last=None
        connected=False
        interval=.35
        while not self._stop.is_set():
            try:
                slide=self.read(port)
                if self._stop.is_set():
                    return
                with self._lock:
                    self._status="ProPresenter connected" if slide else "ProPresenter connected · no active slide"
                    if connected and slide!=last:
                        self._change=slide
                last=slide
                connected=True
                interval=.35
            except (OSError,HTTPException,KeyError,TypeError,ValueError):
                if self._stop.is_set():
                    return
                with self._lock:
                    self._status="ProPresenter disconnected · no valid API response"
                    self._change=None
                last=None
                connected=False
                interval=min(2,interval*2)
            if self._stop.wait(interval):
                break

    def consume(self):
        with self._lock:
            change,self._change=self._change,None
            return self._status,change

    def stop(self):
        self._stop.set()
        if self.worker is not None:
            self.worker.join(timeout=1)
        with self._lock:
            self._status="ProPresenter disconnected"
            self._change=None
