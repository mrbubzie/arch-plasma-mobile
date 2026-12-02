#!/usr/bin/env bash
set -euo pipefail
version=$1
upstream_name=$2
url="https://download.kde.org/stable/plasma/$version/$upstream_name-$version.tar.xz"
filename=${url##*/}
dl=(curl -fsSL --retry 4 --connect-timeout 20)
read -r digest name <<< "$("${dl[@]}" "$url.sha256")"
[[ $digest =~ ^[a-f0-9]{64}$ && $name == "$filename" ]]
"${dl[@]}" -o "$filename" "$url"
printf '%s  %s\n' "$digest" "$filename" | sha256sum -c -
blake=$(b2sum "$filename" | cut -d ' ' -f 1)
sed -i -E "s/^pkgver=.*/pkgver=$version/" PKGBUILD
# Use the verified KDE release tarball while retaining packaging patches.
cat >> PKGBUILD <<RECIPE

_plasma_verified_source='$filename'
_plasma_verified_sha256='$digest'
_plasma_verified_b2='$blake'
RECIPE
cat >> PKGBUILD <<'RECIPE'
for _source_index in "${!source[@]}"; do
  case ${source[_source_index]} in
    *download.kde.org/stable/plasma/*.tar.xz)
      source[_source_index]=$_plasma_verified_source
      for _sum in md5sums sha1sums sha224sums sha256sums sha384sums sha512sums b2sums; do
        if declare -p "$_sum" >/dev/null 2>&1; then
          case $_sum in
            sha256sums) _new_sum=$_plasma_verified_sha256 ;;
            b2sums) _new_sum=$_plasma_verified_b2 ;;
            *) _new_sum=SKIP ;;
          esac
          printf -v "$_sum[_source_index]" '%s' "$_new_sum"
        fi
      done
      _plasma_archive_selected=1
      ;;
    *download.kde.org/stable/plasma/*.tar.xz.sig)
      unset 'source[_source_index]'
      for _sum in md5sums sha1sums sha224sums sha256sums sha384sums sha512sums b2sums; do
        unset "$_sum[_source_index]"
      done
      ;;
  esac
done
# Removing the signature can leave a hole before downstream patches.
# Reindex sources and each checksum array in the same order.
source=("${source[@]}")
_compact_plasma_checksums() {
  local -n checksum_array=$1
  checksum_array=("${checksum_array[@]}")
}
for _sum in md5sums sha1sums sha224sums sha256sums sha384sums sha512sums b2sums; do
  if declare -p "$_sum" >/dev/null 2>&1; then
    _compact_plasma_checksums "$_sum"
  fi
done
unset -f _compact_plasma_checksums
if [[ ${_plasma_archive_selected:-0} != 1 ]]; then
  # The packaging recipe's source form changed and requires review.
  return 1
fi
RECIPE
# These Arch KWin backports are already in 6.8.4. Verify the reverse patch
# before skipping either one so an unrelated patch failure still stops CI.
if [[ $upstream_name == kwin ]]; then
  cat >> PKGBUILD <<'RECIPE'
patch() {
  local arg
  for arg in "$@"; do
    case $arg in
      */19404161bc367b87b794361915b85a14c034ec63.patch|*/47f038220448a57e3b071b9d1d70c835e7387128.patch)
        if command patch --batch --reverse --forward --dry-run "$@" >/dev/null 2>&1; then
          printf 'Upstream already contains %s\n' "${arg##*/}"
          return 0
        fi
        ;;
    esac
  done
  command patch "$@"
}
RECIPE
fi
