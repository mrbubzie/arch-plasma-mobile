#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C

case ${1:-} in
  '') options=() ;;
  --check) options=(--print --print-format '%r/%n %v') ;;
  --noninteractive) options=(--noconfirm) ;;
  *) echo "Usage: $0 [--check|--noninteractive]" >&2; exit 2 ;;
esac
[[ $# -le 1 ]]
if [[ $EUID != 0 || $(uname -m) != aarch64 ||
      ! -f /usr/share/pacman/keyrings/archlinuxarm.gpg ]]; then
  echo 'Run this as root on an existing AArch64 Arch Linux ARM system.' >&2
  exit 1
fi

bundle=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
cd "$bundle"
sha256sum --check --strict --quiet SHA256SUMS
mapfile -t targets < TARGETS.txt
(("${#targets[@]}" > 0))

temp=$(mktemp -d /tmp/plasma-mobile.XXXXXXXX)
trap 'rm -rf -- "$temp"' EXIT
ln -s "$bundle" "$temp/bundle"
config=$temp/pacman.conf
cat > "$config" <<CONF
[options]
Architecture = aarch64
SigLevel = Required DatabaseOptional
[plasma-mobile-local]
SigLevel = Optional
Server = file://$temp/bundle/shell
[plasma-mobile-deps]
Server = file://$temp/bundle/packages
CONF

pacman --config "$config" -Syy

# A newer installed package may be incompatible with the build snapshot.
# Stop before pacman can downgrade part of a more recent system.
declare -A bundled_versions
pacman --config "$config" -Sl > "$temp/available"
while read -r repo name version status; do
  bundled_versions[$name]=$version
done < "$temp/available"
pacman -Q > "$temp/installed"
ahead=0
while read -r name installed; do
  bundled=${bundled_versions[$name]:-}
  if [[ -n "$bundled" && $(vercmp "$installed" "$bundled") == 1 ]]; then
    printf '%s is newer on this system (%s) than in the bundle (%s).\n' \
      "$name" "$installed" "$bundled" >&2
    ahead=1
  fi
done < "$temp/installed"
if ((ahead)); then
  echo 'Build a newer offline bundle for this system.' >&2
  exit 1
fi

pacman --config "$config" -Su "${options[@]}" "${targets[@]}"
