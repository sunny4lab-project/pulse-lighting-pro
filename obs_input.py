"""OBS WebSocket v5 scene-change listener for the local preview."""
from base64 import b64encode
from hashlib import sha256
import json
from threading import Event, Lock, Thread


def identify_message(hello, password):
    if hello.get("op") != 0 or hello.get("d", {}).get("rpcVersion", 0) < 1:
        raise ValueError("Expected OBS WebSocket v5 Hello")
    data = {"rpcVersion": 1, "eventSubscriptions": 4}
    auth = hello["d"].get("authentication")
    if auth:
        secret = b64encode(sha256((password + auth["salt"]).encode()).digest())
        data["authentication"] = b64encode(sha256(secret + auth["challenge"].encode()).digest()).decode()
    return {"op": 1, "d": data}


def scene_event(message):
    data = message.get("d")
    if message.get("op") != 5 or not isinstance(data, dict) or data.get("eventType") != "CurrentProgramSceneChanged":
        return None
    event=data.get("eventData")
    scene=event.get("sceneName") if isinstance(event,dict) else None
    return scene if isinstance(scene,str) and 1<=len(scene)<=256 and scene.isprintable() else None


class ObsInput:
    def __init__(self, connector=None, *, reconnect=False):
        self.connector = connector
        self.worker = None
        self.lock = Lock()
        self.stop_event = Event()
        self.status = "OBS disconnected"
        self.scene = None
        self.reconnect=reconnect

    @property
    def active(self):
        return self.worker is not None and self.worker.is_alive()

    def start(self, port, password):
        if self.active:
            raise RuntimeError("Disconnect OBS before reconnecting")
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("Invalid OBS port")
        self.stop_event.clear()
        self.status = "Connecting to local OBS"
        self.scene = None
        self.worker = Thread(target=self._run, args=(port, password), daemon=True, name="Pulse OBS input")
        self.worker.start()

    def _receive(self, connection):
        payload = connection.recv()
        if not payload:
            raise EOFError("OBS closed the connection")
        if len(payload) > 256 * 1024:
            raise ValueError("OBS message exceeds the preview input limit")
        message = json.loads(payload)
        if not isinstance(message, dict):
            raise ValueError("Invalid OBS response")
        return message

    def _run(self, port, password):
        delay=.5
        established=False
        misses=0
        while not self.stop_event.is_set():
            identified=self._listen(port,password)
            established=established or identified
            misses=0 if identified else misses+1
            if not self.reconnect or not established or misses>=5 or self.stop_event.is_set():
                return
            with self.lock:
                self.scene=None
                self.status="OBS disconnected · retrying"
            if self.stop_event.wait(delay):
                return
            delay=min(4,delay*2)

    def _listen(self, port, password):
        connection = None
        identified=False
        try:
            if self.connector is None:
                import websocket
                connect = websocket.create_connection
                timeout = (TimeoutError, websocket.WebSocketTimeoutException)
            else:
                connect = self.connector
                timeout = (TimeoutError,)
            connection = connect(f"ws://127.0.0.1:{port}", timeout=1.0, subprotocols=["obswebsocket.json"],
                                 suppress_origin=True, http_no_proxy=["127.0.0.1"])
            request = identify_message(self._receive(connection), password)
            connection.send(json.dumps(request))
            response = self._receive(connection)
            if response.get("op") != 2:
                raise ValueError("OBS did not accept identification")
            identified=True
            self.status = "OBS connected · waiting for a scene change"
            while not self.stop_event.is_set():
                try:
                    message = self._receive(connection)
                except timeout:
                    continue
                scene = scene_event(message)
                if scene and not self.stop_event.is_set():
                    with self.lock:
                        self.scene = scene
                        self.status = "OBS connected"
        except ImportError:
            self.status = "OBS requires the optional websocket-client package"
        except (EOFError, OSError, ValueError, RuntimeError, KeyError, TypeError):
            self.status = "OBS disconnected · handshake or connection failed"
        except Exception:
            self.status = "OBS disconnected · transport failed"
        finally:
            if connection is not None:
                try:
                    connection.close(timeout=.1)
                except OSError:
                    pass
        return identified

    def consume(self):
        with self.lock:
            scene, self.scene = self.scene, None
            return self.status, scene

    def stop(self):
        self.stop_event.set()
        if self.worker is not None:
            self.worker.join(timeout=1.1)
        self.status = "OBS disconnected"
        with self.lock:
            self.scene = None
