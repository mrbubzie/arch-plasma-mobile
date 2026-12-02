#!/usr/bin/env python3
"""Download the selected Arch Linux ARM packages and preserve mirror signatures."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import base64
import shutil
import subprocess
import sys
import tarfile

def fetch_package(package):
    name, filename, repository = package
    if repository == "plasma-mobile-local":
        return
    if Path(filename).name != filename:
        raise ValueError(f"Unexpected package filename: {filename}")
    url = f"{mirror}/aarch64/{repository}/{filename}"
    signature = signatures[repository].get(filename)
    if not signature:
        raise ValueError(f"The {repository} database contains no signature for {name}")
    destination = output / filename
    cached = Path("/var/cache/pacman/pkg") / filename
    if cached.is_file():
        shutil.copyfile(cached, destination)
    else:
        subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                        "--retry", "5", "--connect-timeout", "20", "--max-time", "300",
                        "--output", destination, url], check=True)
    (output / (filename + ".sig")).write_bytes(base64.b64decode(signature, validate=True))

def read_signatures(db):
    result = {}
    with tarfile.open(db, "r:*") as archive:
        for member in archive:
            if not member.isfile() or not member.name.endswith("/desc"):
                continue
            data = archive.extractfile(member).read().decode()
            fields = dict(field.split("\n", 1) for field in data.strip().split("\n\n")
                          if "\n" in field)
            if "%PGPSIG%" in fields:
                result[fields["%FILENAME%"]] = fields["%PGPSIG%"]
    return result

if __name__ == "__main__":
    transaction, sync, output = map(Path, sys.argv[1:4])
    mirror = sys.argv[4]
    packages = [line.split() for line in transaction.read_text().splitlines()]
    if sum(package[2] == "plasma-mobile-local" for package in packages) != 1:
        raise SystemExit("The dependency resolver did not select the locally compiled shell")
    repositories = {repo for _, _, repo in packages} - {"plasma-mobile-local"}
    if repositories - {"core", "extra", "alarm"}:
        raise SystemExit("Unexpected repository in package transaction")
    signatures = {repo: read_signatures(sync / f"{repo}.db") for repo in repositories}
    with ThreadPoolExecutor(max_workers=8) as workers:
        list(workers.map(fetch_package, packages))
