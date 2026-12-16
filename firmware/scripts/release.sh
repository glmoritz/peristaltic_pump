#!/usr/bin/env bash
# Build, sign and publish a firmware release (README.md "Firmware updates").
#
#   scripts/release.sh "What changed"      publish the version in VERSION
#   scripts/release.sh --withdraw          take the release off offer
#
# Run on the host. Settings from scripts/release.env (see release.env.example)
# or the environment; the broker's user and password go in
# ~/.config/mosquitto_pub, where mosquitto_pub reads them.
set -euo pipefail

here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
fw="$(dirname -- "$here")"
root="${fw%/workspace/projects/*}"          # the zephyr_container clone
in_container="/workspace/${fw#"$root"/workspace/}"
die() { echo "release: $*" >&2; exit 1; }

# shellcheck source=/dev/null
[[ -f "$here/release.env" ]] && source "$here/release.env"
: "${MQTT_HOST:?set it in scripts/release.env (release.env.example)}"
topic="${OTA_TOPIC:-condpump/firmware}"     # CONFIG_PUMP_OTA_MANIFEST_TOPIC
publish() { mosquitto_pub -h "$MQTT_HOST" -p "${MQTT_PORT:-1883}" -q 1 -r -t "$topic" "$@"; }

if [[ "${1:-}" == "--withdraw" ]]; then
    publish -n
    echo "No release on offer on $topic."
    exit 0
fi

: "${OTA_WWW:?set it in scripts/release.env (release.env.example)}"
: "${OTA_URL_BASE:?set it in scripts/release.env (release.env.example)}"
summary="${1:?usage: release.sh \"What changed\"}"
[[ "$summary" != *[\"\\$'\n']* ]] || die 'no quotes, backslashes or newlines in the note'
(( $(printf %s "$summary" | wc -c) < 128 )) || die "note too long (CONFIG_PUMP_OTA_SUMMARY_SIZE)"

# OTA_WWW is a folder here, or host:/folder over ssh.
if [[ "$OTA_WWW" == *:/* ]]; then
    www_host="${OTA_WWW%%:*}"
    www_dir="${OTA_WWW#*:}"
    www() { ssh -o BatchMode=yes "$www_host" "$1"; }
else
    www_dir="$OTA_WWW"
    www() { bash -c "$1"; }
fi
www_dir="$(printf %q "$www_dir")"
www true || die "cannot log in to $www_host"
www "test -d $www_dir" || die "$OTA_WWW does not exist. Home Assistant serves <config>/www at /local/, but only if it existed when HA started: create it, then restart HA once."
[[ -f "$fw/keys/mcuboot-ecdsa-p256.pem" ]] || die "signing key missing: restore it, see keys/README.md"

zephyr() { docker compose -f "$root/compose.yml" exec -T zephyr bash -c "cd $in_container && $1"; }

# Pristine: the image version is fixed when CMake first configures.
echo "Building..."
zephyr "west build -p always --sysbuild -b esp32c3_supermini -d build-release . > build-release.log 2>&1" ||
    { tail -n 20 "$fw/build-release.log" >&2; die "build failed, see build-release.log"; }
bin="$fw/build-release/firmware/zephyr/zephyr.signed.bin"

# Checks the signature with our key; prints the version and the image digest.
verify() { zephyr "cat > /tmp/verify.bin && python /opt/toolchains/bootloader/mcuboot/scripts/imgtool.py verify -k keys/mcuboot-ecdsa-p256.pem /tmp/verify.bin" < "$1"; } # $1: local file
digest() { sed -n 's/^Image digest: //p' <<<"$1"; }

# The pump would refuse a badly signed image only after the download.
info="$(verify "$bin")" || die "the image is not signed with our key"
version="$(sed -n 's/^Image version: \([0-9.]*\)+0$/\1/p' <<<"$info")"
[[ -n "$version" ]] || die "no x.y.z version in the image (keep VERSION_TWEAK = 0)"

name="condpump-$version.bin"
image="$bin"
if www "test -e $www_dir/$name"; then
    # Released before. ECDSA signatures are random, so two builds of the same
    # source differ as files: compare what is signed, and keep the old file.
    image="$fw/build-release/$name"
    www "cat $www_dir/$name" > "$image"
    old="$(verify "$image")" || die "$OTA_WWW/$name is not signed with our key"
    [[ "$(digest "$old")" == "$(digest "$info")" ]] ||
        die "$version was already released with other contents: bump VERSION"
    echo "$version is already there: offering it again."
else
    # Renamed once complete: the pump never sees half a file.
    www "cat > $www_dir/.$name.tmp && chmod 644 $www_dir/.$name.tmp && mv $www_dir/.$name.tmp $www_dir/$name" < "$bin"
fi
sha="$(sha256sum "$image" | cut -d' ' -f1)"

# Fetch it as the pump will, before telling the pump.
url="$OTA_URL_BASE/$name"
[[ "$url" == http://* ]] || die "the pump only speaks plain http: $url"
got="$(curl -fsS --max-time 60 "$url" | sha256sum | cut -d' ' -f1)" || die "$url is not being served"
[[ "$got" == "$sha" ]] || die "$url serves something else"

publish -m "{\"version\":\"$version\",\"url\":\"$url\",\"sha256\":\"$sha\",\"summary\":\"$summary\"}"
echo "Firmware $version ($(stat -c %s "$image") bytes) is on offer on $topic: $url"
