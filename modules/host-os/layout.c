// SPDX-License-Identifier: MIT
#define DT_DRV_COMPAT torabo_behavior_host_os
#include <string.h>
#include <stddef.h>
#include <zmk/usb.h>
#include <zephyr/settings/settings.h>
#include <drivers/behavior.h>
#include <zmk/behavior.h>
#include <zmk/ble.h>
#include <zmk/keymap.h>
#include <zmk/endpoints.h>
#include <zmk/events/endpoint_changed.h>
#include <zmk/events/ble_active_profile_changed.h>
#include "os_detection_internal.h"

BUILD_ASSERT(ZMK_BLE_PROFILE_COUNT == 5);

/* This ZMK revision checks saved profile records but not the active index.
 * Reject old indices before BLE startup can dereference profiles[5/6]. */
static int (*ble_set)(const char *, size_t, settings_read_cb, void *);
static ssize_t read_index(void *src, void *dst, size_t len) {
    if (len != 1) {
        return -EINVAL;
    }
    memcpy(dst, src, 1);
    return 1;
}

static int checked_ble_set(const char *name, size_t len, settings_read_cb read, void *arg) {
    if (name && !strcmp(name, "active_profile") && len == 1) {
        uint8_t id;
        int rc = read(arg, &id, 1);
        if (rc != 1) {
            return rc < 0 ? rc : -EINVAL;
        }
        if (id >= ZMK_BLE_PROFILE_COUNT) {
            id = 0;
        }
        return ble_set(name, len, read_index, &id);
    }
    return ble_set(name, len, read, arg);
}

int __real_settings_register(struct settings_handler *);
int __wrap_settings_register(struct settings_handler *h) {
    if (!strcmp(h->name, "ble") && h->h_set && h->h_set != checked_ble_set) {
        ble_set = h->h_set;
        h->h_set = checked_ble_set;
    }
    return __real_settings_register(h);
}

struct choice {
    bt_addr_le_t peer;
    uint8_t detected;
    // Previous firmware stored a zero here. Reuse that byte for the fallback
    // so the peer and its detected OS remain readable after the update.
    uint8_t fallback;
    uint8_t manual; // session only, never written to settings
};
#define STORED_SIZE offsetof(struct choice, manual)
static atomic_t settings_ready;
static struct choice profiles[ZMK_BLE_PROFILE_COUNT];
static struct choice usb;
static K_MUTEX_DEFINE(lock);
static atomic_t dirty;

static int load_profile(const char *name, size_t len, settings_read_cb read, void *arg) {
    if (!name || strlen(name) != 1 || name[0] < '0' || name[0] >= '0' + ARRAY_SIZE(profiles) ||
        len != STORED_SIZE) {
        return -EINVAL;
    }
    struct choice value = {0};
    if (read(arg, &value, len) != len) {
        return -EIO;
    }
    profiles[name[0] - '0'] = value;
    return 0;
}

static struct choice *profile(int i) {
    if (i < 0 || i >= ARRAY_SIZE(profiles) || zmk_ble_profile_is_open(i)) {
        return NULL;
    }
    struct choice *p = &profiles[i];
    bt_addr_le_t *addr = zmk_ble_profile_address(i);
    if (bt_addr_le_cmp(&p->peer, addr)) {
        *p = (struct choice){.peer = *addr};
    }
    return p;
}

static struct choice *selected(void) {
    struct zmk_endpoint_instance ep = zmk_endpoints_selected();
    // Endpoints are initialized before settings_load(). Until a link comes
    // up, the cached endpoint can still be the default transport or BT0.
    if (ep.transport == ZMK_TRANSPORT_USB && zmk_usb_is_hid_ready()) {
        return &usb;
    }
    return profile(zmk_ble_active_profile_index());
}

static void apply(enum zmk_os os) {
    // Layer 0 is always present. Never clear held layers or the BT menu.
    if (os == ZMK_OS_MACOS && !zmk_keymap_layer_active(1)) {
        zmk_keymap_layer_activate(1);
    } else if (os == ZMK_OS_WINDOWS && zmk_keymap_layer_active(1)) {
        zmk_keymap_layer_deactivate(1);
    }
}

static enum zmk_os effective_os(const struct choice *p) {
    if (p->manual != ZMK_OS_UNKNOWN) {
        return p->manual;
    }
    return p->detected != ZMK_OS_UNKNOWN ? p->detected : p->fallback;
}

static void refresh(struct k_work *work) {
    if (!atomic_get(&settings_ready)) {
        return;
    }
    k_mutex_lock(&lock, K_FOREVER);
    struct choice *p = selected();
    if (p) {
        apply(effective_os(p));
    }
    k_mutex_unlock(&lock);
    for (int i = 0; i < ARRAY_SIZE(profiles); i++) {
        if (atomic_test_and_clear_bit(&dirty, i)) {
            char key[] = "host_os/0";
            key[8] += i;
            k_mutex_lock(&lock, K_FOREVER);
            struct choice value = profiles[i];
            k_mutex_unlock(&lock);
            settings_save_one(key, &value, STORED_SIZE);
        }
    }
}
static K_WORK_DEFINE(update, refresh);

// Restore even if a bonded host skips service discovery on reconnect.
static int restore_layout(void) {
    atomic_set(&settings_ready, 1);
    k_work_submit(&update);
    return 0;
}
SETTINGS_STATIC_HANDLER_DEFINE(host_os, "host_os", NULL, load_profile, restore_layout, NULL);

void zmk_os_detection_report_usb(enum zmk_os os) {
    k_mutex_lock(&lock, K_FOREVER);
    usb.detected = os;
    if (os == ZMK_OS_UNKNOWN) {
        usb.manual = 0;
    }
    k_mutex_unlock(&lock);
    k_work_submit(&update);
}

void zmk_os_detection_report_ble_detected(uint8_t i, enum zmk_os os) {
    if (os != ZMK_OS_MACOS && os != ZMK_OS_WINDOWS) {
        return;
    }
    k_mutex_lock(&lock, K_FOREVER);
    struct choice *p = profile(i);
    if (p && p->detected != os) {
        p->detected = os;
        atomic_set_bit(&dirty, i);
    }
    k_mutex_unlock(&lock);
    k_work_submit(&update);
}

static int on_endpoint(const zmk_event_t *eh) {
    const struct zmk_ble_active_profile_changed *change =
        as_zmk_ble_active_profile_changed(eh);
    if (change) {
        // Clear on the event itself: rapid BT0 -> BT1 -> BT0 may coalesce
        // into a single refresh. Reconnecting the same slot is not a switch.
        k_mutex_lock(&lock, K_FOREVER);
        for (int i = 0; i < ARRAY_SIZE(profiles); ++i) {
            if (i != change->index) {
                profiles[i].manual = ZMK_OS_UNKNOWN;
            }
        }
        k_mutex_unlock(&lock);
    }
    k_work_submit(&update);
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(host_layout, on_endpoint);
ZMK_SUBSCRIPTION(host_layout, zmk_endpoint_changed);
ZMK_SUBSCRIPTION(host_layout, zmk_ble_active_profile_changed);

static int choose(struct zmk_behavior_binding *b, struct zmk_behavior_binding_event event) {
    enum zmk_os os = b->param1 == 0 ? ZMK_OS_WINDOWS :
                     b->param1 == 1 ? ZMK_OS_MACOS : ZMK_OS_UNKNOWN;
    k_mutex_lock(&lock, K_FOREVER);
    struct choice *p = selected();
    if (p) {
        p->manual = os;
        if (p != &usb && os != ZMK_OS_UNKNOWN && p->fallback != os) {
            p->fallback = os;
            atomic_set_bit(&dirty, p - profiles);
        }
    }
    apply(os);
    k_mutex_unlock(&lock);
    k_work_submit(&update);
    return ZMK_BEHAVIOR_OPAQUE;
}
static int release(struct zmk_behavior_binding *b, struct zmk_behavior_binding_event event) {
    return ZMK_BEHAVIOR_OPAQUE;
}
static const struct behavior_driver_api api = {
    .locality = BEHAVIOR_LOCALITY_CENTRAL,
    .binding_pressed = choose,
    .binding_released = release,
};
BEHAVIOR_DT_INST_DEFINE(0, NULL, NULL, NULL, NULL, POST_KERNEL,
                        CONFIG_KERNEL_INIT_PRIORITY_DEFAULT, &api);
