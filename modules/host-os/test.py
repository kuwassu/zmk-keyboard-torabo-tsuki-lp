"""Run the firmware's classifiers on representative discovery sequences without Zephyr."""
from pathlib import Path
import subprocess
import tempfile

here = Path(__file__).resolve().parent
header = (here / 'os_detection_internal.h').read_text()
source = '#include <assert.h>\n#include <stdint.h>\n#include <stdbool.h>\n'
source += header[header.index('enum zmk_os {'):]
for spec in ('ble', 'usb'):
    code = (here / f'{spec}.c').read_text()
    begin = code.index(f'enum zmk_os zmk_os_classify_{spec}(')
    source += code[begin:code.index('\n}', begin)+2] + '\n'

source += """
int main(void) {
    struct usb_fp_stats usb = {0};
    assert(zmk_os_classify_usb(&usb) == ZMK_OS_UNKNOWN);
    usb.string_request_count = 3;
    usb.string_wlength_hist[USB_FP_WLENGTH_255] = 3;
    usb.bos_requested = true;
    usb.bos_wlength = 255;
    assert(zmk_os_classify_usb(&usb) == ZMK_OS_WINDOWS);
    usb.bos_wlength = 12;
    assert(zmk_os_classify_usb(&usb) == ZMK_OS_LINUX);
    usb.string_wlength_hist[USB_FP_WLENGTH_2] = 1;
    usb.string_wlength_other = 1;
    assert(zmk_os_classify_usb(&usb) == ZMK_OS_MACOS);
    struct ble_fp_stats ble = {0};
    assert(zmk_os_classify_ble(&ble) == ZMK_OS_UNKNOWN);
    ble.report_map_reads = 1;
    assert(zmk_os_classify_ble(&ble) == ZMK_OS_MACOS);
    ble.hids_info_reads = ble.pnp_id_reads = 1;
    assert(zmk_os_classify_ble(&ble) == ZMK_OS_ANDROID);
    ble.appearance_reads = 1;
    assert(zmk_os_classify_ble(&ble) == ZMK_OS_WINDOWS);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / 'test'
    subprocess.run(['cc','-Wall','-Werror','-std=c11','-x','c','-','-o',binary],
                   input=source, text=True, check=True)
    subprocess.run([binary],check=True)
print('PASS: USB and BLE fingerprints')
