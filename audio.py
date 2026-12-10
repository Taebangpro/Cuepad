"""Small buffered Windows waveOut player. PCM gain only affects Cuepad."""

import ctypes as c
from array import array
from collections import deque
from contextlib import ExitStack
from threading import Event, Thread
import wave


winmm = c.WinDLL("winmm")
P = c.c_void_p
U32 = c.c_uint32
DEFAULT = "ค่าเริ่มต้นของ Windows"


class Format(c.Structure):
    _pack_ = 1
    _fields_ = [("tag", c.c_ushort), ("channels", c.c_ushort), ("rate", U32),
                ("bytes_sec", U32), ("align", c.c_ushort), ("bits", c.c_ushort),
                ("extra", c.c_ushort)]


class Header(c.Structure):
    _fields_ = [("data", P), ("size", U32), ("recorded", U32), ("user", c.c_size_t),
                ("flags", U32), ("loops", U32), ("next", P), ("reserved", c.c_size_t)]


class Caps(c.Structure):
    _fields_ = [("manufacturer", c.c_ushort), ("product", c.c_ushort), ("version", U32),
                ("name", c.c_wchar * 32), ("formats", U32), ("channels", c.c_ushort),
                ("reserved", c.c_ushort), ("support", U32)]


def check(code):
    if code:
        message = c.create_unicode_buffer(256)
        winmm.waveOutGetErrorTextW(code, message, len(message))
        raise OSError(message.value or f"Windows audio error {code}")


def outputs():
    names = {DEFAULT: 0xFFFFFFFF}
    for index in range(winmm.waveOutGetNumDevs()):
        caps = Caps()
        if winmm.waveOutGetDevCapsW(index, c.byref(caps), c.sizeof(caps)) == 0:
            name = caps.name
            suffix = 2
            while name in names:
                name = f"{caps.name} ({suffix})"
                suffix += 1
            names[name] = index
    return names


class Endpoint:
    def __init__(self, device, fmt):
        self.handle = P()
        self.queued = deque()
        check(winmm.waveOutOpen(c.byref(self.handle), U32(device), c.byref(fmt), 0, 0, 0))
        self.id = U32()
        winmm.waveOutGetID(self.handle, c.byref(self.id))

    def write(self, pcm):
        data = c.create_string_buffer(pcm, len(pcm))
        hdr = Header(c.cast(data, P), len(pcm))
        check(winmm.waveOutPrepareHeader(self.handle, c.byref(hdr), c.sizeof(hdr)))
        self.queued.append((hdr, data))
        check(winmm.waveOutWrite(self.handle, c.byref(hdr), c.sizeof(hdr)))

    def collect(self):
        finished = 0
        while self.queued and self.queued[0][0].flags & 1:  # WHDR_DONE
            hdr, data = self.queued[0]
            check(winmm.waveOutUnprepareHeader(self.handle, c.byref(hdr), c.sizeof(hdr)))
            finished += hdr.size
            self.queued.popleft()
        return finished

    def close(self):
        winmm.waveOutReset(self.handle)
        while self.queued:
            hdr, data = self.queued.popleft()
            winmm.waveOutUnprepareHeader(self.handle, c.byref(hdr), c.sizeof(hdr))
        winmm.waveOutClose(self.handle)


def scale_pcm(pcm, volume):
    if volume == 100:
        return pcm
    if volume == 0:
        return bytes(len(pcm))
    gain = volume / 100.0
    return array("h", (int(sample * gain) for sample in array("h", pcm))).tobytes()


class Playback:
    def __init__(self, path, routes, volume, events):
        self.path, self.routes, self.volume, self.events = path, routes, volume, events
        self.cancel = Event()
        self.paused = False
        self.position = 0.0
        self.thread = Thread(target=self._run, name="cue-playback", daemon=True)
        self.thread.start()

    def stop(self):
        self.cancel.set()
        self.thread.join()

    def _run(self):
        error = None
        try:
            with ExitStack() as stack:
                wav = stack.enter_context(wave.open(str(self.path), "rb"))
                channels, rate = wav.getnchannels(), wav.getframerate()
                if wav.getsampwidth() != 2:
                    raise ValueError("ต้องใช้เสียง PCM 16 บิต")
                align = channels * 2
                fmt = Format(1, channels, rate, rate * align, align, 16, 0)
                available = outputs()
                devices = []
                for route in self.routes:
                    if route not in available:
                        raise ValueError(f"ไม่พบ {route} กรุณาเลือกอุปกรณ์ในตั้งค่าเสียง")
                    endpoint = Endpoint(available[route], fmt)
                    stack.callback(endpoint.close)
                    if all(item.id.value != endpoint.id.value for item in devices):
                        devices.append(endpoint)
                ended, paused = False, False
                while not self.cancel.is_set():
                    if paused != self.paused:
                        paused = self.paused
                        action = winmm.waveOutPause if paused else winmm.waveOutRestart
                        for device in devices:
                            check(action(device.handle))
                    for i, device in enumerate(devices):
                        count = device.collect()
                        if i == 0:
                            self.position += count / (rate * align)
                    if ended and all(not d.queued for d in devices):
                        break
                    if not paused and not ended and all(len(d.queued) < 3 for d in devices):
                        pcm = wav.readframes(max(1, rate // 35))
                        if pcm:
                            pcm = scale_pcm(pcm, self.volume)
                            for device in devices:
                                device.write(pcm)
                            continue
                        ended = True
                    self.cancel.wait(0.006)
        except Exception as exc:
            error = str(exc)
        finally:
            self.events.put(("finished", self, error))
