"""Zero-dependency Windows WASAPI system audio peak meter via pure ctypes COM.

Reads the real-time master output peak (0.0 .. 1.0) across all active render
audio endpoints using IMMDeviceEnumerator -> IMMDeviceCollection -> IAudioMeterInformation.
Gracefully returns 0.0 if no audio device is active or COM is unavailable.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import time
from typing import List, Tuple
import uuid


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_uuid(cls, u: str) -> "GUID":
        parsed = uuid.UUID(u)
        d4 = (ctypes.c_ubyte * 8)(*parsed.bytes[8:])
        return cls(
            parsed.time_low,
            parsed.time_mid,
            parsed.time_hi_version,
            d4,
        )


CLSID_MMDeviceEnumerator = GUID.from_uuid("BCDE0395-E52F-467C-8E3D-C4579291692E")
IID_IMMDeviceEnumerator = GUID.from_uuid("A95664D2-9614-4F35-A746-DE8DB63617E6")
IID_IAudioMeterInformation = GUID.from_uuid("C02216F6-8C67-4B5B-9D00-D008E73E0064")

CLSCTX_ALL = 23
COINIT_APARTMENTTHREADED = 0x2
E_RENDER = 0
DEVICE_STATE_ACTIVE = 1

ole32 = ctypes.windll.ole32
ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
ole32.CoInitializeEx.restype = ctypes.c_long
ole32.CoCreateInstance.argtypes = [
    ctypes.POINTER(GUID),
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(GUID),
    ctypes.POINTER(ctypes.c_void_p),
]
ole32.CoCreateInstance.restype = ctypes.c_long

_RELEASE_PROTO = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)
_ENUM_EP_PROTO = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_void_p, ctypes.c_int, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)
)
_GET_COUNT_PROTO = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(wintypes.UINT)
)
_ITEM_PROTO = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p)
)
_ACTIVATE_PROTO = ctypes.WINFUNCTYPE(
    ctypes.c_long,
    ctypes.c_void_p,
    ctypes.POINTER(GUID),
    wintypes.DWORD,
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_void_p),
)
_GET_PEAK_PROTO = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_float)
)


def _vtable_entry(com_ptr: ctypes.c_void_p, index: int) -> int:
    vtbl_ptr = ctypes.cast(com_ptr, ctypes.POINTER(ctypes.c_void_p))[0]
    vtbl = ctypes.cast(vtbl_ptr, ctypes.POINTER(ctypes.c_void_p))
    return int(vtbl[index])


def _com_release(com_ptr: ctypes.c_void_p | None) -> None:
    if not com_ptr or not com_ptr.value:
        return
    try:
        fn = _RELEASE_PROTO(_vtable_entry(com_ptr, 2))
        fn(com_ptr)
    except Exception:
        pass


class SystemAudioMeter:
    """Reads max Windows master audio output peak [0.0..1.0] across active render devices."""

    def __init__(self) -> None:
        self._meters: List[Tuple[ctypes.c_void_p, object]] = []
        self._last_init_try = 0.0
        self._last_sample_at = 0.0
        self._cached_peak = 0.0
        self._com_inited = False

    def _acquire(self) -> bool:
        now = time.monotonic()
        if (now - self._last_init_try) < 2.0:
            return False
        self._last_init_try = now
        self.close()

        if not self._com_inited:
            try:
                ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED)
            except Exception:
                pass
            self._com_inited = True

        enum_ptr = ctypes.c_void_p()
        coll_ptr = ctypes.c_void_p()
        try:
            hr = ole32.CoCreateInstance(
                ctypes.byref(CLSID_MMDeviceEnumerator),
                None,
                CLSCTX_ALL,
                ctypes.byref(IID_IMMDeviceEnumerator),
                ctypes.byref(enum_ptr),
            )
            if hr != 0 or not enum_ptr.value:
                return False

            enum_ep = _ENUM_EP_PROTO(_vtable_entry(enum_ptr, 3))
            hr = enum_ep(enum_ptr, E_RENDER, DEVICE_STATE_ACTIVE, ctypes.byref(coll_ptr))
            if hr != 0 or not coll_ptr.value:
                return False

            cnt = wintypes.UINT(0)
            get_cnt = _GET_COUNT_PROTO(_vtable_entry(coll_ptr, 3))
            if get_cnt(coll_ptr, ctypes.byref(cnt)) != 0 or cnt.value == 0:
                return False

            item_fn = _ITEM_PROTO(_vtable_entry(coll_ptr, 4))
            for i in range(cnt.value):
                dev_ptr = ctypes.c_void_p()
                meter_ptr = ctypes.c_void_p()
                try:
                    if item_fn(coll_ptr, i, ctypes.byref(dev_ptr)) != 0 or not dev_ptr.value:
                        continue
                    act = _ACTIVATE_PROTO(_vtable_entry(dev_ptr, 3))
                    hr_a = act(
                        dev_ptr,
                        ctypes.byref(IID_IAudioMeterInformation),
                        CLSCTX_ALL,
                        None,
                        ctypes.byref(meter_ptr),
                    )
                    if hr_a == 0 and meter_ptr.value:
                        gp = _GET_PEAK_PROTO(_vtable_entry(meter_ptr, 3))
                        self._meters.append((meter_ptr, gp))
                        meter_ptr = ctypes.c_void_p()  # ownership transferred
                finally:
                    _com_release(meter_ptr)
                    _com_release(dev_ptr)
            return bool(self._meters)
        except Exception:
            return False
        finally:
            _com_release(coll_ptr)
            _com_release(enum_ptr)

    def get_peak(self) -> float:
        """Return max master audio peak in [0.0, 1.0], throttled to ~30Hz."""
        now = time.monotonic()
        if (now - self._last_sample_at) < 0.032:
            return self._cached_peak
        self._last_sample_at = now

        if not self._meters:
            if not self._acquire():
                self._cached_peak = 0.0
                return 0.0

        max_peak = 0.0
        had_error = False
        val = ctypes.c_float(0.0)
        for meter_ptr, get_peak_fn in self._meters:
            try:
                hr = get_peak_fn(meter_ptr, ctypes.byref(val))
                if hr != 0:
                    had_error = True
                    continue
                v = max(0.0, min(1.0, float(val.value)))
                if v > max_peak:
                    max_peak = v
            except Exception:
                had_error = True

        if had_error:
            self.close()
        self._cached_peak = max_peak
        return max_peak

    def close(self) -> None:
        for meter_ptr, _ in self._meters:
            _com_release(meter_ptr)
        self._meters.clear()
