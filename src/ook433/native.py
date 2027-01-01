"""The C decoder on a PC: compiled once into the scratch folder of the system and called through ctypes."""

from __future__ import annotations

import ctypes
import functools
import hashlib
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from .decoder import TWICE, VOTE, WIDTHS, Found

C_DIR = Path(__file__).with_name("c")
MAX_BITS = 96
_WRAP = """
#include "ook433.c"
/* one row of the result: sample, frames, unit, bits */
int ook_run(const uint16_t *x, int n, int mode, int nbits, int32_t *out, int max)
{
    ook_t d; int i, k, found = 0;
    ook_init(&d, (uint8_t)mode, (uint8_t)nbits);
    for (i = 0; i < n; i++) if (ook_push(&d, x[i]) && found < max) {
        int32_t *o = out + found++ * (3 + OOK_MAX_BITS);
        o[0] = i + 1; o[1] = d.out_frames; o[2] = d.out_t;
        for (k = 0; k < nbits; k++) o[3 + k] = d.bits[k];
    }
    return found;
}
"""


def compiler() -> str | None:
    return next((p for c in (os.environ.get("CC"), "cc", "gcc", "clang") if c and (p := shutil.which(c))), None)


def _folder() -> Path:
    """A scratch folder of this user. If somebody else could write there, a new one is made."""
    uid = os.getuid() if hasattr(os, "getuid") else 0
    folder = Path(tempfile.gettempdir()) / f"ook433-{uid}"
    folder.mkdir(mode=0o700, exist_ok=True)
    info = folder.lstat()
    if hasattr(os, "getuid") and (info.st_uid != uid or info.st_mode & 0o022 or stat.S_ISLNK(info.st_mode)):
        return Path(tempfile.mkdtemp(prefix="ook433-"))
    return folder


@functools.cache
def _library() -> ctypes.CDLL:
    cc = compiler()
    if not cc:
        raise RuntimeError("no C compiler found, use ook433.decoder instead")
    text = "".join((C_DIR / f).read_text() for f in ("ook433.h", "ook433.c")) + _WRAP
    folder = _folder()
    lib = folder / f"ook433_{hashlib.sha256(text.encode()).hexdigest()[:16]}.so"
    if not lib.exists():
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            (src := Path(tmp) / "wrap.c").write_text(_WRAP)
            flags = ["-O2", "-std=c99", "-Wall", "-Wextra", "-shared", "-fPIC", f"-DOOK_MAX_BITS={MAX_BITS}"]
            subprocess.run([cc, *flags, f"-I{C_DIR}", str(src), "-o", str(Path(tmp) / "x.so")], check=True)
            os.replace(Path(tmp) / "x.so", lib)
    return ctypes.CDLL(str(lib))


def decode(samples: np.ndarray, mode: int = VOTE, nbits: int = 24, most: int = 64) -> list[Found]:
    """Same call and same answer as ook433.decoder.decode, about a thousand times faster."""
    if mode not in (WIDTHS, TWICE, VOTE) or not 1 <= nbits <= MAX_BITS:
        raise ValueError(f"a mode is WIDTHS, TWICE or VOTE, and a frame has 1 to {MAX_BITS} bits")
    x = np.ascontiguousarray(samples, np.uint16)
    out = np.zeros((most, 3 + MAX_BITS), np.int32)
    n = _library().ook_run(
        x.ctypes.data_as(ctypes.c_void_p), x.size, mode, nbits, out.ctypes.data_as(ctypes.c_void_p), most
    )
    return [Found(tuple(int(b) for b in r[3 : 3 + nbits]), int(r[1]), int(r[2]) / 256, int(r[0])) for r in out[:n]]
