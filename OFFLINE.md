# Install Plasma Mobile offline

Start on an existing Arch Linux ARM AArch64 system. The installed `archlinuxarm-keyring` and pacman keyring must already be usable. Put the downloaded TAR and its checksum next to each other and run:

```bash
sha256sum -c arch-plasma-mobile-aarch64.tar.sha256
tar -xf arch-plasma-mobile-aarch64.tar
cd arch-plasma-mobile-aarch64
sudo ./install.sh --check
sudo ./install.sh
```

The preview displays the proposed packages. Review the install transaction before accepting it, especially if you already have KDE, a different audio stack, or vendor graphics packages such as Asahi-specific Mesa builds. The installer uses only the bundled file repositories and requires the original Arch Linux ARM package signatures for the dependency repository. Verify the TAR checksum from your trusted GitHub Actions run before running the installer. The locally compiled shell is authenticated by the artifact checksum.

Use a current minimal Arch Linux ARM installation or a system close to the build's mirror snapshot. The transaction can upgrade bundled packages that are already installed. Packages outside the bundle receive no updates, so a heavily out-of-date rolling-release system can need additional coordinated upgrades. The installer stops when a package included in the bundle is already installed at a newer version. Existing foreign packages can still impose dependencies that the bundle cannot satisfy.

## Start Plasma Mobile

Select **Plasma Mobile** in your display manager's session menu. On a machine with no other display manager enabled, start SDDM:

```bash
sudo systemctl enable --now sddm.service
```

For a local TTY test, sign in as your regular user and run:

```bash
dbus-run-session startplasmamobile
```

To use the bundled NetworkManager, enable it if it is your chosen network manager:

```bash
sudo systemctl enable --now NetworkManager.service
```

On Asahi, keep your existing device-specific audio configuration and speaker safety services. On Raspberry Pi 5, use the graphics and firmware setup already provided by your Arch Linux ARM installation.

## Future updates

When Qt or Plasma ABI packages change, build and install a fresh bundle with the new mirror snapshot. The locally built shell pins the versions it was built against. When the matching official Arch Linux ARM shell is available, you can also switch to it during a normal online full-system update:

```bash
sudo pacman -Syu extra/plasma-mobile
```
