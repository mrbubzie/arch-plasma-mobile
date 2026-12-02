# Arch Linux ARM KDE source build kit

Build Plasma Desktop, Plasma Mobile, Plasma Login Manager and their Plasma
libraries from a single stable KDE release on native AArch64 GitHub Actions
runners. The offline pacman bundle includes source builds of the KDE
Frameworks and KDE Gear packages used by the selected desktop, the Qt 6
modules it needs, Mesa with Apple, Broadcom and Panfrost Vulkan packages,
PipeWire, WirePlumber and Ark's optional archive helpers. The base apps are
Dolphin, Konsole, Kate, Ark, Gwenview and Okular.

Official Arch Linux ARM packages provide the base system, toolchain, and
dependencies outside that source-build set. Official ARM recipes are used
where available, followed by official Arch packaging recipes. KDE Plasma
tarballs come directly from KDE and are checked against KDE's published SHA-256
digests. The other packages compile from the upstream sources specified by
their official recipes. The kit uses no AUR packages.

## Build

1. Extract the ZIP at the root of a clean GitHub repository and commit its
   contents, including `.github/workflows/build-plasma-source.yml`.
2. Open **Actions → Build KDE and supporting packages from source for Arch
   Linux ARM → Run workflow**. Leave `plasma_version` blank to select the latest
   stable KDE Plasma release. `jobs` sets the build parallelism per package.
3. Download **arch-plasma-desktop-mobile-aarch64-source-offline** from the
   successful run. Extract GitHub's ZIP and follow [OFFLINE.md](OFFLINE.md).

The workflow records each packaging revision and source version in
`SOURCE-BUILDS.tsv`. It stops if the official recipes cannot produce matching
Plasma, KDE Frameworks, KDE Gear or Qt release sets, or if the final resolver
selects a mirror package in place of a scoped source build. A newly published
Plasma release can require manual recipe updates. The hosted ARM job has a
six-hour limit. If a build runs out of runner time, use a faster native ARM64
runner and adjust the workflow runner label and timeout accordingly.

The workflow publishes the bundle only after checking the compiled packages
in an ARM64 container with networking disabled. The test verifies the package
transaction and session files. Testing a graphical login requires a device
with working graphics.
