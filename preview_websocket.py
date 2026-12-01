"""Opt-in, loopback TLS WebSocket adapter for the existing Preview Remote roles."""
import asyncio
from http import HTTPStatus
import json
import sys
from queue import Queue
from threading import Thread


def respond(state, bearer, text):
    allowed = state.permissions(bearer)
    if allowed is None:
        return {"status": 401, "error": "Unauthorized"}
    try:
        if not isinstance(text, str):
            raise ValueError
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError
        if data == {"type": "status"}:
            return {"status": 200, "state": state.snapshot(), "actions": sorted(allowed)}
        if set(data) != {"type", "action", "args"} or data["type"] != "action" or not isinstance(data["args"], dict):
            raise ValueError
        if not isinstance(data["action"], str) or data["action"] not in allowed:
            return {"status": 403, "error": "Action not authorized"}
        accepted = state.submit(bearer, data["action"], data["args"])
        return {"status": 202, "queued": True} if accepted else {"status": 503, "error": "Queue full"}
    except PermissionError:
        return {"status": 403, "error": "Action not authorized"}
    except (TypeError, ValueError):
        return {"status": 400, "error": "Invalid request"}


class PreviewWebSocket:
    def __init__(self, state):
        self.state = state
        self.port = None
        self._thread = None
        self._loop = None
        self._shutdown = None

    def start(self, port, context):
        if self._thread is not None or context is None:
            raise RuntimeError("Start HTTPS preview and stop any existing WebSocket first")
        if type(port) is not int or not 0 <= port <= 65535:
            raise ValueError("Invalid WebSocket port")
        try:
            from websockets.asyncio.server import serve
            from websockets.exceptions import ConnectionClosed
        except ImportError as exc:
            raise RuntimeError("Install websockets 15+ to enable the preview WebSocket") from exc

        ready = Queue(maxsize=1)

        async def run():
            self._loop = asyncio.get_running_loop()
            self._shutdown = asyncio.Event()
            connections = set()

            def authorize(connection, request):
                if request.path != "/api/preview":
                    return connection.respond(HTTPStatus.NOT_FOUND, "Not found\n")
                headers = request.headers.get_all("Authorization")
                if len(headers) != 1 or self.state.permissions(headers[0]) is None:
                    return connection.respond(HTTPStatus.UNAUTHORIZED, "Pair over HTTPS first\n")
                return None

            async def handle(connection):
                if len(connections) >= 8:
                    await connection.close(code=1013, reason="Preview connection limit")
                    return
                connections.add(connection)
                try:
                    bearer = connection.request.headers["Authorization"]
                    while True:
                        async with asyncio.timeout(30):
                            text = await connection.recv()
                        reply = respond(self.state, bearer, text)
                        await connection.send(json.dumps(reply))
                        if reply["status"] == 401:
                            await connection.close(code=1008, reason="Pairing expired or revoked")
                            return
                except TimeoutError:
                    await connection.close(code=1000, reason="Preview idle timeout")
                except ConnectionClosed:
                    pass
                finally:
                    connections.discard(connection)

            try:
                server = await serve(handle, "127.0.0.1", port, ssl=context, process_request=authorize,
                                     origins=[None], max_size=2048, max_queue=4, compression=None,
                                     open_timeout=3, close_timeout=1)
            except Exception as exc:
                ready.put_nowait(exc)
                return
            async with server:
                ready.put_nowait(server.sockets[0].getsockname()[1])
                await self._shutdown.wait()

        def worker():
            loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
            with asyncio.Runner(loop_factory=loop_factory) as runner:
                runner.run(run())

        self._thread = Thread(target=worker,name="Pulse preview WebSocket",daemon=True)
        self._thread.start()
        result = ready.get()
        if isinstance(result, Exception):
            self._thread.join()
            self._thread = None
            raise result
        self.port = result
        return self.port

    def stop(self):
        if self._thread is not None:
            if not self._loop.is_closed():
                self._loop.call_soon_threadsafe(self._shutdown.set)
            self._thread.join()
            self._thread = self._loop = self._shutdown = None
            self.port = None
