"""Zero-dependency Windows WASAPI system audio peak meter via pure ctypes COM.

Reads the real-time master output peak (0.0 .. 1.0) across all active render
audio endpoints using IMMDeviceEnumerator -> IMMDeviceCollection -> IAudioMeterInformation.
Gracefully returns 0.0 if no audio device is active or COM is unavailable.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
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
IID_IAudioSessionManager2 = GUID.from_uuid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F")
IID_IAudioSessionControl2 = GUID.from_uuid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D")

CLSCTX_ALL = 23
COINIT_APARTMENTTHREADED = 0x2
E_RENDER = 0
DEVICE_STATE_ACTIVE = 1
AUDIO_SESSION_STATE_ACTIVE = 1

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

_QUERY_INTERFACE_PROTO = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)
)
_RELEASE_PROTO = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)
_ENUM_EP_PROTO = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_void_p, ctypes.c_int, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)
)
_GET_COUNT_PROTO = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(wintypes.UINT)
)
_GET_SESSION_COUNT_PROTO = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)
)
_ITEM_PROTO = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p)
)
_GET_SESSION_PROTO = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)
)
_GET_SESSION_ENUM_PROTO = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
)
_GET_SESSION_STATE_PROTO = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)
)
_GET_PROCESS_ID_PROTO = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)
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
        self._session_mgrs: List[ctypes.c_void_p] = []
        self._last_init_try = 0.0
        self._last_sample_at = 0.0
        self._cached_peak = 0.0
        self._last_other_check_at = 0.0
        self._cached_other_active = False
        self._self_pid = os.getpid()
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
                mgr_ptr = ctypes.c_void_p()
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
                    hr_m = act(
                        dev_ptr,
                        ctypes.byref(IID_IAudioSessionManager2),
                        CLSCTX_ALL,
                        None,
                        ctypes.byref(mgr_ptr),
                    )
                    if hr_m == 0 and mgr_ptr.value:
                        self._session_mgrs.append(mgr_ptr)
                        mgr_ptr = ctypes.c_void_p()  # ownership transferred
                finally:
                    _com_release(mgr_ptr)
                    _com_release(meter_ptr)
                    _com_release(dev_ptr)
            return bool(self._meters or self._session_mgrs)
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

    def has_other_app_audio(self, threshold: float = 0.008) -> bool:
        """Return True if any process other than this app is actively outputting audio."""
        now = time.monotonic()
        if (now - self._last_other_check_at) < 0.30:
            return self._cached_other_active
        self._last_other_check_at = now

        if not self._session_mgrs:
            if not self._acquire():
                self._cached_other_active = False
                return False

        found = False
        had_error = False
        for mgr_ptr in self._session_mgrs:
            enum_ptr = ctypes.c_void_p()
            try:
                get_enum = _GET_SESSION_ENUM_PROTO(_vtable_entry(mgr_ptr, 5))
                if get_enum(mgr_ptr, ctypes.byref(enum_ptr)) != 0 or not enum_ptr.value:
                    had_error = True
                    continue

                scnt = ctypes.c_int(0)
                get_cnt = _GET_SESSION_COUNT_PROTO(_vtable_entry(enum_ptr, 3))
                if get_cnt(enum_ptr, ctypes.byref(scnt)) != 0 or scnt.value <= 0:
                    continue

                get_sess = _GET_SESSION_PROTO(_vtable_entry(enum_ptr, 4))
                for idx in range(scnt.value):
                    sess_ptr = ctypes.c_void_p()
                    ctrl2_ptr = ctypes.c_void_p()
                    smeter_ptr = ctypes.c_void_p()
                    try:
                        if get_sess(enum_ptr, idx, ctypes.byref(sess_ptr)) != 0 or not sess_ptr.value:
                            continue

                        state = ctypes.c_int(0)
                        get_state = _GET_SESSION_STATE_PROTO(_vtable_entry(sess_ptr, 3))
                        if get_state(sess_ptr, ctypes.byref(state)) != 0:
                            continue
                        if state.value != AUDIO_SESSION_STATE_ACTIVE:
                            continue

                        qi = _QUERY_INTERFACE_PROTO(_vtable_entry(sess_ptr, 0))
                        if qi(sess_ptr, ctypes.byref(IID_IAudioSessionControl2), ctypes.byref(ctrl2_ptr)) == 0 and ctrl2_ptr.value:
                            pid = wintypes.DWORD(0)
                            get_pid = _GET_PROCESS_ID_PROTO(_vtable_entry(ctrl2_ptr, 14))
                            if get_pid(ctrl2_ptr, ctypes.byref(pid)) == 0 and int(pid.value) == self._self_pid:
                                continue

                        if qi(sess_ptr, ctypes.byref(IID_IAudioMeterInformation), ctypes.byref(smeter_ptr)) == 0 and smeter_ptr.value:
                            val = ctypes.c_float(0.0)
                            gp = _GET_PEAK_PROTO(_vtable_entry(smeter_ptr, 3))
                            if gp(smeter_ptr, ctypes.byref(val)) == 0 and float(val.value) > threshold:
                                found = True
                                break
                    finally:
                        _com_release(smeter_ptr)
                        _com_release(ctrl2_ptr)
                        _com_release(sess_ptr)
                if found:
                    break
            except Exception:
                had_error = True
            finally:
                _com_release(enum_ptr)

        if had_error and not found:
            self.close()
        self._cached_other_active = found
        return found

    def close(self) -> None:
        for meter_ptr, _ in self._meters:
            _com_release(meter_ptr)
        self._meters.clear()
        for mgr_ptr in self._session_mgrs:
            _com_release(mgr_ptr)
        self._session_mgrs.clear()
