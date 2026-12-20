# can-car-modules (DKMS)

The Arduino UNO Q kernel does not build `vcan` (`CONFIG_CAN_VCAN`) or `can-isotp`
(`CONFIG_CAN_ISOTP`). This package builds both, unchanged, from the mainline sources in `src/`
(taken from the stable kernel tag v7.2.11, the version of the board's kernel at the time).

Install on the board (needs the headers of the running kernel). From the PC:

```bash
rsync -a --delete unoq/dkms/can-car-modules/ unoq:/tmp/can-car-modules/
```

Then on the board:

```bash
sudo apt install dkms build-essential linux-headers-$(uname -r)
sudo cp -r /tmp/can-car-modules /usr/src/can-car-modules-7.2.11
sudo dkms install can-car-modules/7.2.11
```

Both modules load on demand: `vcan` on `ip link add ... type vcan`, `can-isotp` when a program opens
an ISO-TP socket. Quick check:

```bash
sudo ip link add dev vtest type vcan && ip -details link show vtest && sudo ip link del vtest
```

After a kernel update, install the new kernel's headers (there is no headers metapackage that
follows `linux-image-arduino`), and DKMS rebuilds the modules on the next boot or with
`sudo dkms autoinstall`. If a much newer kernel no longer compiles these sources, refresh `src/`
from the matching kernel tag and bump `PACKAGE_VERSION` in `dkms.conf`.
