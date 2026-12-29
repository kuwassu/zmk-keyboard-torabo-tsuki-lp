# Automatic host layout (ZMK 4493783)
USB observation and the BLE classifier are adapted from
[cormoran/zmk-feature-os-detection](https://github.com/cormoran/zmk-feature-os-detection/tree/3052679f645b8fc1997275c2eaa6b86bdd55ca01)
under MIT (see LICENSE). This port targets the pinned v0.3 fork only.

* USB wraps usb_handle_bos and registers the 12-byte BOS descriptor.
* The older Zephyr stack lacks GATT authorization callbacks. The wrapper
  returns the original permission result unchanged and samples successful
  reads. Only connections with a ZMK host profile can affect a layout.
* The settings wrapper limits the legacy active profile index to BT0–4.
  The peer address, inferred OS and last manual fallback persist in host_os/N.
* Only L1 changes. L0 remains the base, and held layers, including L2, survive.
  After settings load, restore the active peer even without new BLE reads.
  Priority: temporary override, detected OS, last manual fallback, current layout.
  USB overrides last until unplug. BLE overrides expire on profile change or reboot.
* Before changing Zephyr, recheck the wrapped APIs, layer calls and BOS.
