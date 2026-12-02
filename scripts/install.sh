#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
case ${1:-} in
  '') options=() ;;
  --check) options=(--print --print-format '%r/%n %v') ;;
  --noninteractive) options=(--noconfirm) ;;
  *) echo "Usage: $0 [--check|--noninteractive]" >&2; exit 2 ;;
esac
if [[ $EUID != 0 || $(uname -m) != aarch64 ||
      ! -f /usr/share/pacman/keyrings/archlinuxarm.gpg ]]; then
  echo 'Run as root on an Arch Linux ARM AArch64 installation.' >&2
  exit 1
fi
bundle=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
cd "$bundle"
sha256sum --check --strict --quiet SHA256SUMS
mapfile -t targets < TARGETS.txt

temp=$(mktemp -d /tmp/kde-offline.XXXXXXXX)
trap 'rm -rf -- "$temp"' EXIT
ln -s "$bundle" "$temp/bundle"
cat > "$temp/pacman.conf" <<CONF
[options]
Architecture = aarch64
SigLevel = Required DatabaseOptional
[kde-source]
SigLevel = Optional
Server = file://$temp/bundle/source-packages
[kde-deps]
Server = file://$temp/bundle/mirror-packages
CONF
mkdir "$temp/cache"
p=(pacman --config "$temp/pacman.conf" --cachedir "$temp/cache")
"${p[@]}" -Syy
"${p[@]}" -Sl > "$temp/available"
pacman -Q > "$temp/installed"
declare -A bundled local_build
while read -r repo name version _; do
  bundled[$name]=$version
  if [[ $repo == kde-source ]]; then local_build[$name]=1; fi
done < "$temp/available"
while read -r name version; do
  snapshot=${bundled[$name]:-}
  if [[ -n $snapshot && $(vercmp "$version" "$snapshot") == 1 ]]; then
    printf 'Installed %s %s is newer than the bundle version %s.\n' \
      "$name" "$version" "$snapshot" >&2
    exit 1
  fi
done < "$temp/installed"
# Explicitly replace same-version mirror builds with the locally compiled packages.
for name in "${!local_build[@]}"; do
  targets+=("kde-source/$name")
done
"${p[@]}" -Su "${options[@]}" "${targets[@]}"
