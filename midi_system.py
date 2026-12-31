"""The MIDI system of this computer, always asked from one thread of its own.

On macOS the driver (RtMidi) runs the waiting work of the calling thread while it looks for ports. On the thread of the windows that work includes
Pulse's own drawing and clocks: they then run inside a call that has let go of Python, and Python ends the program at once. A thread without windows
has no such work. It is always the same thread, because macOS tells about ports that come and go only to the one that asked first."""
import queue
import threading

WAIT = 4.0                                        # seconds; a driver that hangs must not hold the console for longer


class MidiSystem:
    def __init__(self, module=None, wait=WAIT):
        self.module, self.wait, self.thread = module, wait, None
        self.work, self.lock = queue.Queue(), threading.Lock()

    def _load(self):
        if self.module is None:
            import mido
            import mido.backends.rtmidi           # here as well: loading it already asks the driver
            self.module = mido
        return self.module

    def _run(self):
        while True:
            job = self.work.get()
            if job["left"]:                       # nobody waits for it any more
                continue
            try:
                result, problem = job["do"](self._load()), None
            except Exception as exc:
                result, problem = None, exc
            with self.lock:
                job["result"], job["problem"], left = result, problem, job["left"]
                job["done"].set()
            if left and hasattr(result, "close"):
                try:
                    result.close()                # a port that opened too late belongs to nobody
                except Exception:
                    pass

    def ask(self, do):
        with self.lock:
            if self.thread is None:
                self.thread = threading.Thread(target=self._run, daemon=True, name="MIDI system")
                self.thread.start()
        job = {"do": do, "done": threading.Event(), "left": False, "result": None, "problem": None}
        self.work.put(job)
        job["done"].wait(self.wait)
        with self.lock:
            if not job["done"].is_set():
                job["left"] = True
                raise TimeoutError("The MIDI system of this computer does not answer")
        if job["problem"] is not None:
            raise job["problem"]
        return job["result"]

    def get_input_names(self):
        return self.ask(lambda mido: list(mido.get_input_names()))

    def get_output_names(self):
        return self.ask(lambda mido: list(mido.get_output_names()))

    def open_input(self, name, **more):
        return self.ask(lambda mido: mido.open_input(name, **more))

    def open_output(self, name, **more):
        return self.ask(lambda mido: mido.open_output(name, **more))

    @staticmethod
    def Message(*words, **values):                # only a value: no driver is asked
        import mido
        return mido.Message(*words, **values)


SYSTEM = MidiSystem()
