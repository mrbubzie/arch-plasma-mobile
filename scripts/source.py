#!/usr/bin/env python3
"""Select a KDE stable release and stage its verified source."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys

INDEX = "https://download.kde.org/stable/plasma/"
VERSION = r"6\.\d+\.\d+"

def fetch(url, *, destination=None):
    args = ["curl", "--fail", "--silent", "--show-error", "--location",
            "--retry", "4", "--connect-timeout", "20", "--max-time", "180"]
    if destination is not None:
        subprocess.run([*args, "--output", destination, url], check=True)
        return None
    return subprocess.check_output([*args, url], text=True)

def select_release(index):
    releases = set(re.findall(rf'href="({VERSION})/"', index))
    stable = [v for v in releases if int(v.rsplit(".", 1)[-1]) < 80]
    if not stable:
        raise SystemExit("KDE's release index contains no stable Plasma 6 releases")
    return max(stable, key=lambda v: tuple(map(int, v.split("."))))

def main():
    work = Path(sys.argv[1])
    version = os.environ.get("PLASMA_VERSION", "").strip() or select_release(fetch(INDEX))
    if not re.fullmatch(VERSION, version) or int(version.rsplit(".", 1)[-1]) >= 80:
        raise SystemExit("Enter a stable KDE Plasma 6 version, e.g. 6.8.4")
    filename = f"plasma-mobile-{version}.tar.xz"
    url = f"{INDEX}{version}/{filename}"
    checksum = fetch(url + ".sha256").split()
    if len(checksum) != 2 or checksum[1] != filename or not re.fullmatch(r"[0-9a-f]{64}", checksum[0]):
        raise SystemExit(f"Unrecognized KDE checksum for {filename}")
    digest = checksum[0]
    fetch(url, destination=work / filename)
    with (work / filename).open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != digest:
            raise SystemExit(f"KDE checksum mismatch for {filename}")
    (work / "source-info").write_text(f"{version}\n{digest}\n{url}\n")

if __name__ == "__main__":
    main()
