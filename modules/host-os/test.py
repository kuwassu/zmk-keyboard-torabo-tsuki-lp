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

layout = (here / "layout.c").read_text()
source += """
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define k_mutex_lock(...)
#define k_mutex_unlock(...)
#define k_work_submit(...)
#define ZMK_EV_EVENT_BUBBLE 0
typedef struct zmk_ble_active_profile_changed { uint8_t index; } zmk_event_t;
#define as_zmk_ble_active_profile_changed(e) (e)
#include <string.h>
#include <stddef.h>
#include <errno.h>
#define ZMK_BLE_PROFILE_COUNT 5
#define K_MUTEX_DEFINE(x) int x __attribute__((unused))
#define K_WORK_DEFINE(x, fn) int x __attribute__((unused))
#define SETTINGS_STATIC_HANDLER_DEFINE(...)
#define ZMK_TRANSPORT_USB 0
#define ZMK_BEHAVIOR_OPAQUE 0
#define atomic_get(p) (*(p))
#define atomic_set(p,v) (*(p) = (v))
#define atomic_set_bit(p,i) (*(p) |= 1u << (i))
typedef unsigned atomic_t;
static bool atomic_test_and_clear_bit(atomic_t *p, unsigned i) {
    bool old = *p & (1u << i);
    *p &= ~(1u << i);
    return old;
}
typedef struct { uint8_t bytes[7]; } bt_addr_le_t;
#define bt_addr_le_cmp(a,b) memcmp(a,b,sizeof(bt_addr_le_t))
static int active;
static bool mac, usb_ready;
static bt_addr_le_t peers[5];
static uint8_t saved[5][9];
typedef int (*settings_read_cb)(void *, void *, size_t);
static int read_saved(void *arg, void *dst, size_t len) {
    memcpy(dst, arg, len);
    return len;
}
static void settings_save_one(const char *key, void *value, size_t len) {
    assert(len == 9 && strlen(key) == 9);
    memcpy(saved[key[8]-'0'], value, len);
}
struct k_work { int unused; };
struct zmk_endpoint_instance { int transport; };
struct zmk_behavior_binding { int param1; };
struct zmk_behavior_binding_event { int unused; };
#define zmk_endpoints_selected() ((struct zmk_endpoint_instance){0})
#define zmk_usb_is_hid_ready() usb_ready
#define zmk_ble_active_profile_index() active
#define zmk_ble_profile_address(i) (&peers[i])
#define zmk_ble_profile_is_open(i) false
#define zmk_keymap_layer_active(i) mac
#define zmk_keymap_layer_activate(i) (mac = true)
#define zmk_keymap_layer_deactivate(i) (mac = false)
"""
source += layout[layout.index('struct choice {'):layout.index('ZMK_LISTENER(host_layout')]
source += layout[layout.index('static int choose('):layout.index('static int release(')]
source += """
int main(void) {
    // Boot on a nonzero slot, with no new discovery and a stale USB endpoint.
    active = 3;
    peers[3].bytes[0] = 42;
    restore_layout();
    struct zmk_behavior_binding select_mac = {1};
    choose(&select_mac, (struct zmk_behavior_binding_event){0});
    refresh(NULL);
    memset(profiles, 0, sizeof(profiles));
    mac = false;
    settings_ready = 0;
    assert(load_profile("3", 9, read_saved, saved[3]) == 0);
    assert(profiles[3].manual == ZMK_OS_UNKNOWN);
    refresh(NULL);
    assert(!mac);
    restore_layout();
    refresh(NULL);
    assert(mac);
    zmk_os_detection_report_ble_detected(3, ZMK_OS_WINDOWS);
    refresh(NULL);
    assert(!mac);
    assert(profiles[3].fallback == ZMK_OS_MACOS);
    usb_ready = true;
    zmk_os_detection_report_usb(ZMK_OS_MACOS);
    refresh(NULL);
    assert(mac);
    usb_ready = false;
    refresh(NULL);
    assert(!mac);
    peers[3].bytes[0]++;
    refresh(NULL);
    assert(!profiles[3].fallback && !profiles[3].detected);
    const zmk_event_t bt0 = {0}, bt1 = {1}, bt4 = {4};
    profiles[0].detected = ZMK_OS_MACOS;
    profiles[0].manual = ZMK_OS_WINDOWS;
    on_endpoint(&bt0);
    assert(profiles[0].manual == ZMK_OS_WINDOWS);
    on_endpoint(&bt1);
    assert(profiles[0].manual == ZMK_OS_UNKNOWN);
    on_endpoint(&bt0);
    assert(profiles[0].manual == ZMK_OS_UNKNOWN && profiles[0].detected == ZMK_OS_MACOS);
    profiles[0].manual = ZMK_OS_WINDOWS;
    on_endpoint(&bt4);
    assert(profiles[0].manual == ZMK_OS_UNKNOWN);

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
print('PASS: USB and BLE fingerprints, reboot fallback, peer change, same-slot reconnect and temporary overrides')
