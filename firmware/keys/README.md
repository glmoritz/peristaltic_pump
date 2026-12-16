# MCUboot signing key

`mcuboot-ecdsa-p256.pem` (not in git) signs every firmware image. Its public
half is built into MCUboot, which is flashed once over USB and never updated
over the air. So **this key is fixed for the life of every pump flashed with
it**:

- lose it: the pump can only be updated over USB again;
- leak it: anyone can sign firmware the pump will boot.

It was generated for this project on 2026-12-16. It is not hello_eink's key.

| Copy | Location |
|---|---|
| Working copy | `firmware/keys/mcuboot-ecdsa-p256.pem`, mode 600 |
| **Backup** | Guilherme's personal KeePass, entry **"Key Firmware Peristaltic Pump"** |

On another machine, **restore it from the KeePass entry**, save it as
`keys/mcuboot-ecdsa-p256.pem` and `chmod 600` it; never generate a new one.
Check it, in the container:

    python /opt/toolchains/bootloader/mcuboot/scripts/imgtool.py getpub \
        -k keys/mcuboot-ecdsa-p256.pem | sha256sum

Expected: `1ba6f35188c4d11fc26aaecb1f6eb744086e6273db5c7493677b0b76f072215b`
