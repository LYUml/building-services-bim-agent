"""Checked subset of the SketchUp C API. Initialize once per dedicated worker process."""

import ctypes as c
from contextlib import contextmanager
from ctypes import byref, c_double
from ctypes import c_size_t as Count
from pathlib import Path

INCH = 0.0254
MAX_ITEMS = 2_000_000


class Ref(c.Structure):
    _fields_ = [("ptr", c.c_void_p)]


class Point(c.Structure):
    _fields_ = [("x", c_double), ("y", c_double), ("z", c_double)]

    @classmethod
    def metres(cls, p):
        return cls(*(v / INCH for v in p))

    def xyz(self):
        return (self.x * INCH, self.y * INCH, self.z * INCH)


class Matrix(c.Structure):
    _fields_ = [("values", c_double * 16)]


class API:
    def __init__(self, path):
        # The adapter checks both signatures first. Never search the project or current directory.
        self.common = c.WinDLL(str(path.with_name("SketchUpCommonPreferences.dll")), winmode=0x800)
        self.api = c.WinDLL(str(path), winmode=0x800)
        for name in ("SUInitialize", "SUTerminate", "SUGetAPIVersion"):
            getattr(self.api, name).restype = None
        self.api.SUInitialize()
        major, minor = Count(), Count()
        self.api.SUGetAPIVersion(byref(major), byref(minor))
        self.version = (major.value, minor.value)
        if not 11 <= major.value <= 14:
            self.api.SUTerminate()
            raise ValueError("Select a supported SketchUp C API (major 11 to 14)")

    def close(self):
        self.api.SUTerminate()

    def call(self, name, *args):
        # Only constant API names from this package reach the native boundary.
        result = getattr(self.api, "SU" + name)(*args)
        if result:
            raise ValueError(f"SketchUp SU{name} failed with SUResult {result}")

    def cast(self, name, ref):
        func = getattr(self.api, "SU" + name)
        func.restype = Ref
        result = func(ref)
        if not result.ptr:
            raise ValueError("Invalid SketchUp reference for " + name)
        return result

    def ref(self, name, *inputs):
        ref = Ref()
        self.call(name, *inputs, byref(ref))
        if not ref.ptr:
            raise ValueError("Empty SketchUp reference for " + name)
        return ref

    @contextmanager
    def owned(self, name):
        handle = self.ref(name + "Create")
        try:
            yield handle
        finally:
            if handle.ptr:
                self.call(name + "Release", byref(handle))

    def scalar(self, name, *args, kind=Count):
        result = kind()
        self.call(name, *args, byref(result))
        return result.value

    def text(self, name, ref):
        with self.owned("String") as s:
            self.call(name, ref, byref(s))
            size = self.scalar("StringGetUTF8Length", s)
            if size > 4_000_000:
                raise ValueError("Unexpectedly large SketchUp string")
            data = c.create_string_buffer(size + 1)
            self.call("StringGetUTF8", s, Count(len(data)), data, byref(Count()))
            return data.value.decode("utf8")

    def collect(self, handle, owner, items, *extra):
        count = self.scalar(owner + "GetNum" + items, handle, *extra)
        if count > MAX_ITEMS:
            raise ValueError("Select a smaller SketchUp model")
        if not count:
            return ()
        refs = (Ref * count)()
        got = Count()
        self.call(owner + "Get" + items, handle, *extra, Count(count), refs, byref(got))
        if got.value != count or any(not r.ptr for r in refs):
            raise ValueError("Incomplete SketchUp collection: " + items)
        return refs

    @contextmanager
    def model(self, path: Path | None = None):
        if path is None:
            with self.owned("Model") as model:
                yield model
            return
        model = Ref()
        status = c.c_int(-1)
        self.call("ModelCreateFromFileWithStatus", byref(model), str(path).encode(), byref(status))
        try:
            if status.value != 0:
                raise ValueError("SketchUp reported an unsupported or newer model")
            yield model
        finally:
            self.call("ModelRelease", byref(model))

    def save(self, model, path):
        if path.exists():
            raise ValueError("Use a fresh SketchUp output path")
        self.call("ModelSaveToFile", model, str(path).encode())
