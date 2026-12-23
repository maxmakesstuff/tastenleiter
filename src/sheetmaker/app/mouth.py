"""Turning the page with the mouth: runs the helper that measures camera pictures (mouth.swift).
The helper is compiled on first use; it needs macOS and Apple's command line tools."""
from __future__ import annotations

import shutil
import struct
import subprocess
import sys
import threading
from pathlib import Path

SOURCE = Path(__file__).with_name("mouth.swift")


class Mouth:
    def __init__(self, home: Path) -> None:
        self.binary = home / "mouth-helper"
        self.process: subprocess.Popen | None = None
        self.lock = threading.Lock()

    def start(self) -> None:
        if sys.platform != "darwin" or not shutil.which("swiftc"):
            raise RuntimeError("Turning lines with the mouth needs a Mac with Apple's command line tools (xcode-select --install).")
        if not self.binary.exists() or self.binary.stat().st_mtime < SOURCE.stat().st_mtime:
            self.binary.parent.mkdir(parents=True, exist_ok=True)
            made = subprocess.run(["swiftc", "-O", str(SOURCE), "-o", str(self.binary)], capture_output=True, text=True)
            if made.returncode:
                raise RuntimeError("The camera helper could not be built: " + made.stderr[-300:])
        self.process = subprocess.Popen([str(self.binary)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def measure(self, picture: bytes) -> float:
        """The opening of the mouth as a share of the face's height; -1 without a face."""
        with self.lock:
            if self.process is None or self.process.poll() is not None:
                self.start()
            try:
                self.process.stdin.write(struct.pack(">I", len(picture)) + picture)
                self.process.stdin.flush()
                return float(self.process.stdout.readline())
            except (OSError, ValueError):
                self.process.kill()
                self.process = None
                return -1.0
