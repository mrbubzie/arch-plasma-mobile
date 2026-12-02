# Plasma Mobile for Arch Linux ARM

Build the latest stable KDE Plasma Mobile shell as a native AArch64 pacman package. The kit builds the shell from KDE's release tarball and assembles a complete offline desktop package repository using signed Arch Linux ARM dependencies. There are no AUR dependencies.

At the time this kit was prepared, KDE published **Plasma Mobile 6.8.4** and the Arch Linux ARM mirror provided the **Plasma 6.8.3** dependency stack. KDE's Plasma Mobile 6.8.4 requires Plasma 6.8.0 or later. The workflow checks the mirror's Plasma series and pins the compositor, workspace, Qt, and related library versions used for the build. A new Plasma series may need time to reach the Arch Linux ARM mirrors before the latest shell builds. Set the optional `plasma_version` input to an upstream release on the mirror's current series if necessary.

## Build on GitHub Actions

1. Extract this ZIP into the root of a GitHub repository and commit it. Include `.github/workflows/build-plasma-mobile.yml`.
2. Open **Actions → Build Arch Linux ARM Plasma Mobile → Run workflow**. Leave **plasma_version** blank to select the newest stable KDE release automatically. The workflow uses a native `ubuntu-24.04-arm` runner. **jobs** controls parallel compilation and defaults to 2.
3. After the workflow passes, download **arch-plasma-mobile-aarch64-offline** from the run's **Artifacts** section. Extract GitHub's outer ZIP and copy the TAR and its SHA-256 file to the target.

The TAR includes Plasma Mobile, the Plasma workspace and KWin, Plasma Nano, the on-screen keyboard, SDDM with an Xorg greeter, Foot, system settings, NetworkManager, Bluetooth tools, Mesa, PipeWire/WirePlumber, and the dependency closure resolved from an empty pacman package database. It also includes the actual source checksum, package build recipe and package checksums. GitHub Actions installs the resulting bundle in a fresh ARM64 container with networking disabled before uploading it.

Use an existing Arch Linux ARM AArch64 installation with working graphics. The bundle installs the desktop and its userspace dependencies. Use your device's existing kernel, firmware, bootloader and hardware support. See [OFFLINE.md](OFFLINE.md) for installation and session commands.

## Package sources

- KDE stable release index: <https://download.kde.org/stable/plasma/>
- Arch Linux ARM package mirror: <https://fl.us.mirror.archlinuxarm.org/aarch64/>
- Native build container: <https://github.com/Menci/docker-archlinuxarm>
- Packaging recipe adapted from <https://gitlab.archlinux.org/archlinux/packaging/packages/plasma-mobile>
