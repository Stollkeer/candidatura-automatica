"""Cross-process file lock (msvcrt on Windows) + safe JSON read-modify-write. Used by ap.py and engine.py."""
import contextlib
import json
import os
import time

try:
    import msvcrt
except ImportError:  # not Windows
    msvcrt = None


@contextlib.contextmanager
def file_lock(path, timeout=60):
    """Exclusive lock on `path + '.lock'`; retries every 0.1 s up to `timeout`."""
    lp = path + ".lock"
    os.makedirs(os.path.dirname(lp) or ".", exist_ok=True)
    f = open(lp, "a+b")
    t0 = time.time()
    try:
        while True:
            try:
                if msvcrt:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.time() - t0 > timeout:
                    raise TimeoutError("lock timeout: " + lp)
                time.sleep(0.1)
        yield
    finally:
        try:
            if msvcrt:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        f.close()


def update_json(path, fn, default=None):
    """Locked read-modify-write: fn(data) mutates (or returns a replacement for) the JSON at path; written atomically."""
    with file_lock(path):
        try:
            data = json.load(open(path, encoding="utf-8"))
        except Exception:
            data = {} if default is None else default
        r = fn(data)
        data = data if r is None else r
        tmp = f"{path}.{os.getpid()}.tmp"
        json.dump(data, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(tmp, path)
        return data


def append_line(path, line):
    """Locked append of one line to a text file (creates it and parent dirs)."""
    with file_lock(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(line.rstrip("\n") + "\n")
