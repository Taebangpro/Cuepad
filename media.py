"""Decode local audio through Windows Media Foundation to a 16-bit PCM WAV."""

import ctypes as c
from contextlib import ExitStack, contextmanager
from uuid import UUID
import wave


P = c.c_void_p
U32 = c.c_uint32
AUDIO = 0xFFFFFFFD  # MF_SOURCE_READER_FIRST_AUDIO_STREAM


def guid(value):
    return (c.c_ubyte * 16).from_buffer_copy(UUID(value).bytes_le)


MAJOR = guid("48eba18e-f8c9-4687-bf11-0a74c9f96a8f")
SUBTYPE = guid("f7e34c9a-42e8-4714-b74b-cb29d72c35e5")
MEDIA_AUDIO = guid("73647561-0000-0010-8000-00aa00389b71")
PCM = guid("00000001-0000-0010-8000-00aa00389b71")
BITS = guid("f2deb57f-40fa-4764-aa33-ed4f2d1ff669")
CHANNELS = guid("37e48bf5-645e-4c5b-89de-ada9e29b696a")
RATE = guid("5faeeae7-0290-4c31-9e8a-c534f68d9dba")


def check(result):
    if result < 0:
        raise OSError(f"Windows Media Foundation (0x{result & 0xffffffff:08X})")


def method(obj, slot, types, *args):
    table = c.cast(obj, c.POINTER(c.POINTER(P))).contents
    function = c.WINFUNCTYPE(c.c_long, P, *types)(table[slot])
    return function(obj, *args)


@contextmanager
def interface():
    obj = P()
    try:
        yield obj
    finally:
        if obj.value:
            method(obj, 2, ())  # IUnknown.Release


def uint_attribute(obj, key):
    value = U32()
    check(method(obj, 7, (P, P), key, c.byref(value)))  # IMFAttributes.GetUINT32
    return value.value


def decode(source, destination):
    """Runs entirely on the caller's thread. The caller owns the temporary output."""
    ole = c.WinDLL("ole32")
    mf = c.WinDLL("mfplat")
    reader_api = c.WinDLL("mfreadwrite")
    with ExitStack() as stack:
        check(ole.CoInitializeEx(None, 0))
        stack.callback(ole.CoUninitialize)
        check(mf.MFStartup(0x20070, 0))
        stack.callback(mf.MFShutdown)
        reader = stack.enter_context(interface())
        requested = stack.enter_context(interface())
        actual = stack.enter_context(interface())
        check(reader_api.MFCreateSourceReaderFromURL(str(source.resolve()), None, c.byref(reader)))
        check(method(reader, 4, (U32, c.c_int), 0xFFFFFFFE, 0))
        check(method(reader, 4, (U32, c.c_int), AUDIO, 1))
        check(mf.MFCreateMediaType(c.byref(requested)))
        for key, value in ((MAJOR, MEDIA_AUDIO), (SUBTYPE, PCM)):
            check(method(requested, 24, (P, P), key, value))  # SetGUID
        check(method(requested, 21, (P, U32), BITS, 16))
        check(method(reader, 7, (U32, P, P), AUDIO, None, requested))
        check(method(reader, 6, (U32, P), AUDIO, c.byref(actual)))
        channels, rate = uint_attribute(actual, CHANNELS), uint_attribute(actual, RATE)
        if uint_attribute(actual, BITS) != 16 or not (channels and rate):
            raise ValueError("Windows แปลงเสียงนี้เป็น PCM 16 บิตไม่ได้")
        writer = stack.enter_context(wave.open(str(destination), "wb"))
        writer.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
        while True:
            flags = U32()
            with interface() as sample:
                check(method(reader, 9, (U32, U32, P, P, P, P), AUDIO, 0, None,
                             c.byref(flags), None, c.byref(sample)))  # ReadSample
                if flags.value & (1 | 0x20):
                    raise ValueError("รูปแบบของเสียงเปลี่ยนระหว่างการถอดรหัส")
                if sample.value:
                    with interface() as buf:
                        check(method(sample, 41, (P,), c.byref(buf)))  # ConvertToContiguousBuffer
                        data, size = P(), U32()
                        check(method(buf, 3, (P, P, P), c.byref(data), None, c.byref(size)))
                        try:
                            writer.writeframesraw(c.string_at(data, size.value))
                        finally:
                            method(buf, 4, ())  # Unlock
            if flags.value & 2:  # MF_SOURCE_READERF_ENDOFSTREAM
                break
