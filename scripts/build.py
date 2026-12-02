#!/usr/bin/env python3
"""Build the selected upstream sources and assemble an offline Arch Linux ARM repository."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import base64
import os
import re
import shutil
import subprocess
import tarfile
import tempfile

KIT = Path("/kit")
PLASMA = "https://download.kde.org/stable/plasma/"
FRAMEWORKS = "https://download.kde.org/stable/frameworks/"
MIRROR = os.environ.get("ARCHARM_MIRROR", "https://fl.us.mirror.archlinuxarm.org")
SYNC = Path("/var/lib/pacman/sync")
REPOS = ("core", "extra", "alarm")
GEAR = set("dolphin konsole kate ark gwenview okular plasma-settings".split())
SUPPORT = set("mesa pipewire wireplumber 7zip arj lrzip lzop unarchiver unrar "
              "libarchive libzip plasma-wayland-protocols kirigami-addons qcoro".split())
ALIASES = {"polkit-kde-agent": "polkit-kde-agent-1"}
PACKAGE_NAME = re.compile(r"^[a-z0-9@._+-]+$")
PACKAGE_FILE = re.compile(r"^[a-zA-Z0-9@._+:-]+$")
RELEASE = re.compile(r"^6\.\d+\.\d+$")


def command(*args, cwd=None, capture=False):
    return subprocess.run(args, cwd=cwd, text=True, check=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def curl(url, dest=None):
    args = ["curl", "-fsSL", "--retry", "4", "--connect-timeout", "20", "--max-time", "600"]
    if dest:
        command(*args, "-o", str(dest), url)
        return None
    return command(*args, url, capture=True)


def latest(index, pattern):
    versions = set(re.findall(rf'href="({pattern})/"', curl(index)))
    if index == PLASMA:
        versions = {v for v in versions if int(v.split(".")[-1]) < 80}
    if not versions:
        raise RuntimeError(f"Cannot select a stable release from {index}")
    return max(versions, key=lambda v: tuple(map(int, v.split("."))))


def release_sources(index, version):
    return set(re.findall(rf'href="([\w+.-]+)-{re.escape(version)}\.tar\.xz"', curl(index)))


def read_db(path):
    with tarfile.open(path, "r:*") as archive:
        for member in archive:
            if member.isfile() and member.name.endswith("/desc"):
                data = archive.extractfile(member).read().decode()
                yield dict(field.split("\n", 1) for field in data.strip().split("\n\n")
                           if "\n" in field)


def package_name(dependency):
    return re.split(r"[<>=]", dependency, maxsplit=1)[0]


def builder(*args, cwd=None, capture=False):
    # The non-login build shell does not load Arch's Perl path profile.
    path = os.environ.get("PATH") or os.defpath
    path += ":/usr/bin/site_perl:/usr/bin/vendor_perl:/usr/bin/core_perl"
    return command("runuser", "-u", "builder", "--", "env", f"PATH={path}",
                   f"MAKEFLAGS=-j{jobs}", f"CMAKE_BUILD_PARALLEL_LEVEL={jobs}",
                   *args, cwd=cwd, capture=capture)


def resolve(config, *targets, dbpath=None):
    args = ["pacman", "--config", str(config)]
    if dbpath:
        args += ["--dbpath", str(dbpath)]
    output = command(*args, "-Sp", "--print-format", "%n %f %r", *targets, capture=True)
    return [line.split() for line in output.splitlines() if line.strip()]


def read_srcinfo(data):
    entries = {}
    for line in data.splitlines():
        key, sep, value = line.strip().partition(" = ")
        if sep:
            entries.setdefault(key, []).append(value)
    # makepkg's dependency transaction uses only the pkgbase section.
    base = data.split("\npkgname = ", 1)[0]
    build_deps = []
    for line in base.splitlines():
        key, sep, value = line.strip().partition(" = ")
        if sep and key in ("depends", "depends_aarch64", "makedepends", "makedepends_aarch64"):
            build_deps.append(value)
    return entries, list(dict.fromkeys(build_deps))


def repo_config(path, built=None, official=True):
    data = "[options]\nArchitecture = aarch64\nSigLevel = Required DatabaseOptional\n"
    if built:
        data += f"[kde-source]\nSigLevel = Optional\nServer = file://{built}\n"
    if official:
        for repo in REPOS:
            data += f"[{repo}]\nServer = {MIRROR}/$arch/$repo\n"
    path.write_text(data)


def recipe_checkout(base):
    for repo in REPOS:
        path = arm / repo / base
        if (path / "PKGBUILD").is_file():
            shutil.copytree(path, recipes / base, symlinks=True)
            return f"archlinuxarm/PKGBUILDs@{arm_commit}:{repo}/{base}"
    url = f"https://gitlab.archlinux.org/archlinux/packaging/packages/{base}.git"
    command("git", "clone", "--quiet", "--depth=1", url, str(recipes / base))
    return f"{url}@{command('git', 'rev-parse', 'HEAD', cwd=recipes / base, capture=True).strip()}"


def classify(name, base):
    for item in (ALIASES.get(base, base), ALIASES.get(name, name)):
        if item in plasma_sources:
            return "plasma", item
        if item in framework_sources:
            return "frameworks", item
    if name in gear_sources or base in gear_sources or name in GEAR or base in GEAR:
        return "gear", base
    if base.startswith("qt6-") or base in SUPPORT or name in SUPPORT:
        return "support", base
    return None


def plan_recipe(base, scope):
    origin = recipe_checkout(base)
    recipe = recipes / base
    path = recipe / "PKGBUILD"
    contents = path.read_text()
    if base == "7zip" and re.search(r"(?m)^pkgver=26\.06$", contents):
        # GCC 16 on AArch64 reports array-bounds while inlining COM Release.
        # Keep that diagnostic visible and keep other warnings fatal.
        compiler = 'CXX="g++ $CPPFLAGS $CXXFLAGS $LDFLAGS"'
        if contents.count(compiler) != 1:
            raise RuntimeError("The 7zip 26.06 recipe's compiler invocation changed")
        contents = contents.replace(
            compiler, 'CXX="g++ $CPPFLAGS $CXXFLAGS -Wno-error=array-bounds $LDFLAGS"'
        )
    # Official Arch recipes are x86_64 by default. Keep their per-architecture options.
    path.write_text(contents + "\nif [[ \" ${arch[*]} \" != *' any '* && "
                    "\" ${arch[*]} \" != *' aarch64 '* ]]; then\n"
                    "  arch+=(aarch64)\nfi\n")
    command("chown", "-R", "builder:builder", str(recipe))
    kind, upstream = scope
    if kind == "plasma":
        recipe_version = re.search(r"(?m)^pkgver=(6\.\d+\.\d+)$", contents)
        if not recipe_version or recipe_version[1].rsplit(".", 1)[0] != version.rsplit(".", 1)[0]:
            raise RuntimeError(f"{base} needs a packaging recipe for Plasma {version.rsplit('.', 1)[0]}.x")
        builder("bash", "/kit/scripts/prepare-plasma.sh", version, upstream, cwd=recipe)
    # Skip debug split packages to fit hosted-runner disk limits.
    with path.open("a") as stream:
        stream.write('\noptions+=(!debug)\n')
    info, build_deps = read_srcinfo(builder("makepkg", "--printsrcinfo", cwd=recipe, capture=True))
    if kind == "plasma" and info["pkgver"] != [version]:
        raise RuntimeError(f"{base} did not select Plasma {version}")
    if kind == "frameworks" and info["pkgver"] != [framework_version]:
        raise RuntimeError(f"{base} recipe version does not match Frameworks {framework_version}")
    return origin, info, build_deps


def add_packages(directory, files):
    command("repo-add", "--include-sigs", str(directory / (
        "kde-source.db.tar.gz" if directory == built else "kde-deps.db.tar.gz")),
        *(str(path) for path in files))


def download_official(row):
    name, filename, repo = row
    if repo == "kde-source":
        return
    if repo not in REPOS or not PACKAGE_FILE.fullmatch(filename):
        raise RuntimeError(f"Unexpected mirror package: {row}")
    metadata = by_file[(repo, filename)]
    if "%PGPSIG%" not in metadata:
        raise RuntimeError(f"{name} has no Arch Linux ARM signature")
    destination = deps_dir / filename
    cache = Path("/var/cache/pacman/pkg") / filename
    if cache.is_file():
        shutil.copyfile(cache, destination)
    else:
        curl(f"{MIRROR}/aarch64/{repo}/{filename}", destination)
    (deps_dir / f"{filename}.sig").write_bytes(base64.b64decode(metadata["%PGPSIG%"], validate=True))


def main():
    global jobs, arm, arm_commit, recipes, version, framework_version
    global plasma_sources, framework_sources, gear_sources, built, deps_dir, by_file

    jobs = int(os.environ.get("BUILD_JOBS") or "4")
    if not 1 <= jobs <= 16 or not re.fullmatch(r"https://[a-zA-Z0-9.-]+", MIRROR):
        raise RuntimeError("Invalid build options")
    work = Path(tempfile.mkdtemp(prefix="kde-rebuild-"))
    work.chmod(0o755)
    arm, recipes = work / "arm", work / "recipes"
    stage = work / "arch-plasma-desktop-mobile-aarch64"
    built, deps_dir = stage / "source-packages", stage / "mirror-packages"
    for directory in (recipes, built, deps_dir):
        directory.mkdir(parents=True, exist_ok=True)
    bootstrap, config = work / "bootstrap.conf", work / "build.conf"
    repo_config(bootstrap)
    repo_config(config, built)
    command("pacman-key", "--init")
    command("pacman-key", "--populate", "archlinuxarm")
    if Path("/usr/share/pacman/keyrings/archlinux.gpg").exists():
        command("pacman-key", "--populate", "archlinux")
    command("pacman", "--config", str(bootstrap), "-Syu", "--needed", "--noconfirm",
            "base-devel", "curl", "git", "gnupg")
    command("useradd", "-m", "-s", "/bin/bash", "builder")
    command("git", "clone", "--quiet", "--depth=1",
            "https://github.com/archlinuxarm/PKGBUILDs.git", str(arm))
    arm_commit = command("git", "rev-parse", "HEAD", cwd=arm, capture=True).strip()
    version = os.environ.get("PLASMA_VERSION", "").strip() or latest(PLASMA, r"6\.\d+\.\d+")
    if not RELEASE.fullmatch(version) or int(version.split(".")[-1]) >= 80:
        raise RuntimeError("Enter a stable numeric Plasma 6 release")
    plasma_sources = release_sources(f"{PLASMA}{version}/", version)
    if "plasma-mobile" not in plasma_sources or "plasma-login-manager" not in plasma_sources:
        raise RuntimeError(f"Plasma {version} lacks a required release tarball")
    # Arch's official recipe provides the compatible Frameworks series to build.
    framework_version = curl("https://gitlab.archlinux.org/archlinux/packaging/packages/"
                             "extra-cmake-modules/-/raw/main/PKGBUILD")
    framework_version = re.search(r"(?m)^pkgver=(6\.\d+\.\d+)$", framework_version)[1]
    framework_sources = release_sources(f"{FRAMEWORKS}{framework_version.rsplit('.', 1)[0]}/",
                                        framework_version)
    if "extra-cmake-modules" not in framework_sources:
        raise RuntimeError(f"Could not enumerate Frameworks {framework_version}")

    gear_recipe = curl("https://gitlab.archlinux.org/archlinux/packaging/packages/"
                       "ark/-/raw/main/PKGBUILD")
    gear_version = re.search(r"(?m)^pkgver=(\d+\.\d+\.\d+)$", gear_recipe)[1]
    gear_sources = release_sources(
        f"https://download.kde.org/stable/release-service/{gear_version}/src/", gear_version)
    if not GEAR <= gear_sources:
        raise RuntimeError(f"Could not enumerate KDE Gear {gear_version}")

    empty = work / "empty"
    (empty / "local").mkdir(parents=True)
    (empty / "sync").mkdir()
    by_name, by_file = {}, {}
    for repo in REPOS:
        snapshot = empty / "sync" / f"{repo}.db"
        shutil.copyfile(SYNC / snapshot.name, snapshot)
        for p in read_db(snapshot):
            by_name.setdefault(p["%NAME%"], p.get("%BASE%", p["%NAME%"]))
            by_file[repo, p["%FILENAME%"]] = p
    targets = (KIT / "packaging" / "targets.txt").read_text().split()
    baseline = resolve(bootstrap, *targets, dbpath=empty)
    pending = {name for name, _, _ in baseline}
    planned = {}
    seen = set()
    while pending:
        name = min(pending)
        pending.remove(name)
        if name in seen:
            continue
        seen.add(name)
        base = by_name.get(name, name)
        if not PACKAGE_NAME.fullmatch(base):
            raise RuntimeError(f"Invalid package base {base}")
        scope = classify(name, base)
        if not scope or base in planned:
            continue
        plan = plan_recipe(base, scope)
        planned[base] = plan
        _, info, build_deps = plan
        # Find Qt and other in-scope packages pulled in by build-time dependencies.
        deps = set(map(package_name, build_deps))
        pending.update(deps - seen)
        resolvable = sorted(deps.intersection(by_name))
        if resolvable:
            pending.update(name for name, _, _ in resolve(bootstrap, *resolvable, dbpath=empty)
                           if name not in seen)

    providers = {name: base for base, (_, info, _) in planned.items()
                 for name in info["pkgname"]}
    mandatory = {"plasma-desktop", "plasma-mobile", "plasma-workspace", "kwin",
                 "plasma-login-manager", "qt6-base", "mesa", "pipewire", "wireplumber",
                 "7zip", "arj", "lrzip", "lzop", "unarchiver", "unrar"} | GEAR
    if missing := mandatory - providers.keys():
        raise RuntimeError(f"Required source recipes missing: {sorted(missing)}")
    graph = {base: {providers[name] for name in map(package_name, build_deps)
                    if name in providers and providers[name] != base}
             for base, (_, _, build_deps) in planned.items()}
    order = []
    while graph:
        ready = sorted(base for base, deps in graph.items() if not deps)
        if not ready:
            raise RuntimeError(f"Source build dependency cycle: {graph}")
        order.extend(ready)
        for base in ready:
            del graph[base]
        for deps in graph.values():
            deps.difference_update(ready)
    print(f"Source build order ({len(order)} recipes): {' '.join(order)}", flush=True)
    versions = {"frameworks": {}, "gear": {}, "qt": {}}
    manifest = []
    for base in order:
        origin, info, _ = planned[base]
        scope, _ = classify(base, base) or ("support", base)
        pkgver = info["pkgver"][0]
        if scope in ("frameworks", "gear"):
            versions[scope][base] = pkgver
        # Qt WebEngine and Qt PDF ship together on a separate release schedule.
        if base.startswith("qt6-") and base != "qt6-webengine":
            versions["qt"][base] = pkgver
        manifest.append(f"{base}\t{pkgver}\t{origin}")
    for group, recipes_by_version in versions.items():
        if len(set(recipes_by_version.values())) != 1:
            details = ", ".join(f"{base}={pkgver}"
                                for base, pkgver in sorted(recipes_by_version.items()))
            raise RuntimeError(f"{group} recipes do not agree on a release: {details}")
    (stage / "SOURCE-BUILDS.tsv").write_text("pkgbase\tversion\tpackaging_revision\n"
                                             + "\n".join(manifest) + "\n")
    (stage / "PLASMA_VERSION").write_text(version + "\n")
    built_names = set()
    imported_keys = set()
    for base in order:
        origin, info, build_deps = planned[base]
        print(f"::group::Build {base} {info['pkgver'][0]} from {origin}", flush=True)
        recipe = recipes / base
        active_config = config if built_names else bootstrap
        if build_deps:
            command("pacman", "--config", str(active_config), "-S", "--noconfirm",
                    "--needed", *build_deps)
        keys = info.get("validpgpkeys", [])
        for key in keys:
            if key not in imported_keys and re.fullmatch(r"[A-Fa-f0-9]{40}", key):
                key_fetch = subprocess.run(["runuser", "-u", "builder", "--", "gpg", "--batch",
                                "--keyserver", "hkps://keyserver.ubuntu.com", "--recv-keys", key],
                               timeout=120, check=False)
                if key_fetch.returncode == 0:
                    imported_keys.add(key)
        builder("makepkg", "--nodeps", "--nocheck", "--noconfirm", "--clean", cwd=recipe)
        files = sorted(p for p in recipe.glob("*.pkg.tar.*") if not p.name.endswith(".sig"))
        if not files:
            raise RuntimeError(f"No native packages built for {base}")
        # Pacman keys its cache by filename. Mirror builds can have the same
        # package version and archive suffix as our locally compiled packages.
        moved = [Path(shutil.move(path, built / f"source-{path.name}")) for path in files]
        add_packages(built, moved)
        shutil.copyfile(built / "kde-source.db", SYNC / "kde-source.db")
        installed = set(command("pacman", "-Qq", capture=True).splitlines())
        installed_outputs = installed.intersection(info["pkgname"])
        if installed_outputs:
            command("pacman", "--config", str(config), "-S", "--noconfirm",
                    *(f"kde-source/{name}" for name in sorted(installed_outputs)))
        built_names.update(info["pkgname"])
        shutil.rmtree(recipe)
        print("::endgroup::", flush=True)
    shutil.copyfile(built / "kde-source.db", empty / "sync" / "kde-source.db")
    final = resolve(config, *targets, dbpath=empty)
    selected = {name for name, _, repo in final if repo == "kde-source"}
    missing = mandatory - selected
    for name, _, repo in final:
        if repo != "kde-source" and classify(name, by_name.get(name, name)):
            missing.add(name)
    if missing:
        raise RuntimeError(f"Scoped packages selected from the mirror or missing: {sorted(missing)}")
    # Carry only the built split packages that the offline transaction selected.
    selected_files = {filename for _, filename, repo in final if repo == "kde-source"}
    for path in built.iterdir():
        if path.name not in selected_files:
            path.unlink()
    add_packages(built, sorted(built.iterdir()))

    with ThreadPoolExecutor(max_workers=8) as workers:
        list(workers.map(download_official, final))
    add_packages(deps_dir, sorted(p for p in deps_dir.iterdir() if not p.name.endswith(".sig")))
    shutil.copy2(KIT / "scripts" / "install.sh", stage)
    shutil.copy2(KIT / "OFFLINE.md", stage)
    shutil.copy2(KIT / "packaging" / "targets.txt", stage / "TARGETS.txt")
    for repo, directory in (("kde-source", built), ("kde-deps", deps_dir)):
        for suffix in ("db", "files"):
            link = directory / f"{repo}.{suffix}"
            if link.is_symlink():
                actual = link.resolve()
                link.unlink()
                shutil.copyfile(actual, link)
    command("bash", "-c", "find . -type f ! -name SHA256SUMS -print0 | "
            "sort -z | xargs -0 sha256sum > SHA256SUMS", cwd=stage)
    output = "/out/arch-plasma-desktop-mobile-aarch64.tar"
    command("tar", "--numeric-owner", "-cf", output, "-C", str(work), stage.name)
    command("bash", "-c", "sha256sum arch-plasma-desktop-mobile-aarch64.tar > "
            "arch-plasma-desktop-mobile-aarch64.tar.sha256", cwd=Path("/out"))


if __name__ == "__main__":
    main()
