#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
umask 022
[[ $(uname -m) == aarch64 ]]
jobs=${BUILD_JOBS:-2}
[[ $jobs =~ ^[1-9][0-9]?$ ]] || { echo 'Build jobs must be between 1 and 99.' >&2; exit 2; }
mirror=${ARCHARM_MIRROR:-https://fl.us.mirror.archlinuxarm.org}
[[ $mirror =~ ^https://[a-zA-Z0-9.-]+$ ]]
work=$(mktemp -d)
chmod 755 "$work"
stage=$work/arch-plasma-mobile-aarch64
mkdir -p "$work/source" "$stage"/{shell,packages}
chmod 755 "$work/source"

cat > /etc/pacman.conf <<CONF
[options]
Architecture = aarch64
SigLevel = Required DatabaseOptional
LocalFileSigLevel = Optional
[core]
Server = $mirror/\$arch/\$repo
[extra]
Server = $mirror/\$arch/\$repo
[alarm]
Server = $mirror/\$arch/\$repo
CONF
pacman-key --init
pacman-key --populate archlinuxarm
if [[ -f /usr/share/pacman/keyrings/archlinux.gpg ]]; then
  pacman-key --populate archlinux
fi
pacman -Syu --needed --noconfirm base-devel curl python gnupg archlinuxarm-keyring archlinux-keyring
pacman-key --populate archlinuxarm archlinux

python /kit/scripts/source.py "$work/source"
mapfile -t source_info < "$work/source/source-info"
version=${source_info[0]}
series=${version%.*}
cp /kit/packaging/PKGBUILD.in "$work/source/PKGBUILD"
sed -i -e "s/@VERSION@/$version/" -e "s/@SHA256@/${source_info[1]}/" "$work/source/PKGBUILD"

{
  printf 'Plasma Mobile %s\nSource %s\nSHA256 %s\nMirror %s\nContainer %s\n' \
    "$version" "${source_info[2]}" "${source_info[1]}" "$mirror" "${ARM_IMAGE:-unknown}"
  for name in kwin kpipewire layer-shell-qt libkscreen libplasma plasma-workspace \
              plasma-keyboard plasma-nano qt6-base qt6-declarative qt6-wayland; do
    candidate=$(pacman -Sp --print-format '%n %v' "$name" | awk -v name="$name" '$1 == name {print $2}')
    [[ $candidate =~ ^[[:alnum:].:+_~-]+$ ]] || { echo "Cannot find $name" >&2; exit 1; }
    case $name in
      qt6-*) ;;
      *)
        upstream=${candidate#*:}
        if [[ $upstream != "$series".* ]]; then
          echo "KDE $version requires Plasma $series.x, but the mirror has $name $candidate." >&2
          echo 'Wait for Arch Linux ARM to catch up or select a KDE release on its current Plasma branch.' >&2
          exit 1
        fi
        ;;
    esac
    sed -i "s/@$name@/$candidate/g" "$work/source/PKGBUILD"
    printf 'Build dependency %s %s\n' "$name" "$candidate"
  done
} > "$stage/BUILD-INFO.txt"
cat "$stage/BUILD-INFO.txt"
useradd --create-home --shell /bin/bash builder
chown -R builder:builder "$work/source"
cd "$work/source"
runuser -u builder -- makepkg --printsrcinfo > "$work/srcinfo"
mapfile -t deps < <(awk '$1 == "depends" || $1 == "makedepends" {print $3}' "$work/srcinfo")
(("${#deps[@]}" > 0))
pacman -S --needed --noconfirm "${deps[@]}"
runuser -u builder -- env CMAKE_BUILD_PARALLEL_LEVEL="$jobs" MAKEFLAGS="-j$jobs" \
  makepkg --nodeps --noconfirm
shopt -s nullglob
shell_archives=("$work/source"/plasma-mobile-"$version"-100-aarch64.pkg.tar.*)
(("${#shell_archives[@]}" == 1))
cp "${shell_archives[0]}" "$stage/shell/"
repo-add "$stage/shell/plasma-mobile-local.db.tar.gz" "$stage"/shell/*.pkg.tar.*

# Resolve with the same mirror metadata used to build, and with no installed packages.
empty_db=$work/empty-db
mkdir -p "$empty_db"/{local,sync}
cp /var/lib/pacman/sync/{core,extra,alarm}.db "$empty_db/sync/"
cp "$stage/shell/plasma-mobile-local.db" "$empty_db/sync/"
{
  sed '/^\[core\]/,$d' /etc/pacman.conf
  printf '[plasma-mobile-local]\nSigLevel = Optional\nServer = file://%s/shell\n' "$stage"
  sed -n '/^\[core\]/,$p' /etc/pacman.conf
} > "$work/resolve.conf"

cp /kit/packaging/targets.txt "$stage/TARGETS.txt"
cp /kit/scripts/install.sh /kit/OFFLINE.md "$stage/"
mapfile -t targets < "$stage/TARGETS.txt"
pacman --config "$work/resolve.conf" --dbpath "$empty_db" \
  -Sp --print-format '%n %f %r' "${targets[@]}" > "$work/transaction"
python /kit/scripts/collect.py "$work/transaction" "$empty_db/sync" "$stage/packages" "$mirror"
archives=("$stage"/packages/*.pkg.tar.zst "$stage"/packages/*.pkg.tar.xz "$stage"/packages/*.pkg.tar.gz)
(("${#archives[@]}" > 0))
repo-add --include-sigs "$stage/packages/plasma-mobile-deps.db.tar.gz" "${archives[@]}"

printf '%s\n' "$version" > "$stage/PLASMA_VERSION"
cp "$work/source/PKGBUILD" "$stage/PKGBUILD"
(
  cd "$stage"
  find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS
)
tar --numeric-owner -cf /out/arch-plasma-mobile-aarch64.tar -C "$work" "${stage##*/}"
cd /out
sha256sum arch-plasma-mobile-aarch64.tar > arch-plasma-mobile-aarch64.tar.sha256
