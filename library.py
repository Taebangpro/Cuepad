"""Per-user library and atomic settings storage."""

from array import array
import json
import os
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4
import wave

from audio import DEFAULT
from media import decode


ROOT = Path(__file__).resolve().parent
CATEGORIES = ("ดนตรี", "จังหวะ", "เอฟเฟกต์", "เสียงนำเข้า")
PRESETS = (
    ("opening", "เปิดรายการ", "ดนตรี"),
    ("roll", "กลองส่ง", "จังหวะ"),
    ("glass", "ระฆังแก้ว", "เอฟเฟกต์"),
    ("orbit", "เปลี่ยนฉาก", "เอฟเฟกต์"),
    ("count", "นับจังหวะ", "จังหวะ"),
    ("outro", "ปิดรายการ", "ดนตรี"),
)
DEFAULTS = {"volume": 65, "output": DEFAULT, "monitor": "", "hotkeys": True}


def describe(path):
    with wave.open(str(path), "rb") as wav:
        frames = wav.getnframes()
        if frames <= 0 or wav.getsampwidth() != 2:
            raise ValueError("ไม่พบข้อมูลเสียง PCM 16 บิต")
        peaks = []
        for i in range(64):
            start = i * frames // 64
            size = max(1, (i + 1) * frames // 64 - start)
            wav.setpos(start)
            samples = array("h", wav.readframes(min(size, 8192)))
            peaks.append(max((abs(n) for n in samples), default=0))
        highest = max(1, max(peaks))
        return round(frames / wav.getframerate(), 4), [round(p / highest, 3) for p in peaks]


def default_sounds():
    sounds = []
    for i, (ident, title, category) in enumerate(PRESETS):
        duration, peaks = describe(ROOT / "sounds" / f"{ident}.wav")
        sounds.append(dict(id=ident, title=title, category=category, color=i, key=str(i + 1),
                           duration=duration, peaks=peaks, favorite=False, source="builtin"))
    return sounds


class Library:
    def __init__(self, folder=None):
        self.folder = Path(folder or Path(os.environ["LOCALAPPDATA"]) / "Cuepad")
        self.media = self.folder / "media"
        self.media.mkdir(parents=True, exist_ok=True)
        self.file = self.folder / "library.json"
        if self.file.exists():
            with self.file.open(encoding="utf-8") as f:
                saved = json.load(f)
            self.sounds = saved["sounds"]
            self.settings = DEFAULTS | saved.get("settings", {})
        else:
            self.save(default_sounds(), DEFAULTS.copy())

    def save(self, sounds, settings):
        tmp = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.folder,
                                              suffix=".tmp", delete=False) as f:
                tmp = Path(f.name)
                json.dump({"version": 1, "sounds": sounds, "settings": settings}, f,
                          ensure_ascii=False, separators=(",", ":"))
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.file)
            self.sounds, self.settings = sounds, settings
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)

    def path(self, sound):
        folder = ROOT / "sounds" if sound["source"] == "builtin" else self.media
        return folder / (Path(sound["id"]).name + ".wav")

    def import_file(self, source, color):
        """Prepare a managed copy. The UI commits returned metadata on its own thread."""
        source = Path(source)
        ident = uuid4().hex
        path = self.media / (ident + ".wav")
        try:
            is_pcm = False
            if source.suffix.lower() == ".wav":
                try:
                    with wave.open(str(source), "rb") as wav:
                        is_pcm = wav.getsampwidth() == 2 and wav.getcomptype() == "NONE"
                except (wave.Error, EOFError):
                    pass
            if is_pcm:
                shutil.copyfile(source, path)
            else:
                decode(source, path)
            duration, peaks = describe(path)
            return dict(id=ident, title=source.stem, category=CATEGORIES[-1], color=color % 6,
                        key="", duration=duration, peaks=peaks, favorite=False, source="import")
        except BaseException:
            path.unlink(missing_ok=True)
            raise
