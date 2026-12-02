# Install the KDE source-built bundle offline

Use an existing Arch Linux ARM AArch64 installation with working graphics and
an initialized Arch Linux ARM pacman keyring. The bundle installs into the
existing system using pacman. Keep the device's kernel, firmware, bootloader,
and hardware services.

```bash
sha256sum -c arch-plasma-desktop-mobile-aarch64.tar.sha256
tar -xf arch-plasma-desktop-mobile-aarch64.tar
cd arch-plasma-desktop-mobile-aarch64
sudo ./install.sh --check
sudo ./install.sh
```

The installer uses two local repositories. It checks the bundle's SHA-256
manifest and requires the original package signatures on the official Arch
Linux ARM dependencies. The locally compiled packages are checked against
the artifact's SHA-256 manifest. Obtain the TAR and checksum from your own
trusted Actions run.

Review the preview if you have an existing KDE desktop, graphics packages
from a device vendor, or another audio stack. Use a system close to the
bundle's Arch Linux ARM bootstrapping snapshot. The installer rejects
installed packages that are newer than their bundled equivalents. It also
reinstalls source-built packages when the installed package has the same version.

Disable any active display manager's service before enabling Plasma Login
Manager. For a system currently using SDDM, use:

```bash
sudo systemctl disable sddm.service
sudo systemctl enable plasmalogin.service
sudo reboot
```

On a system without a display manager, run only the last two commands.
Select **Plasma** or **Plasma Mobile** at the login screen.

Before updating the desktop again, rebuild a matched source bundle or move
back to the official repository stack using a coordinated full system update.
