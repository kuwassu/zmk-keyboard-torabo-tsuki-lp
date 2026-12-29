/*
 * Copyright (c) 2026 cormoran
 *
 * SPDX-License-Identifier: MIT
 */

#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/uuid.h>

#include <zmk/ble.h>

#include "os_detection_internal.h"

LOG_MODULE_DECLARE(zmk, CONFIG_ZMK_LOG_LEVEL);

/* See docs/fingerprints.md for what's real vs. placeholder here. Real
 * captures (2026-07-05: Windows, a real Linux/BlueZ desktop, and real
 * Android) found GAP Appearance is the one signal that actually splits
 * them: Windows and desktop Linux both read it, Android doesn't (even
 * though Android - like desktop Linux - reads Report Map + HIDS Info + DIS
 * PnP ID). PnP ID presence/absence, the original assumed Windows/Linux
 * split, turned out NOT to distinguish anything - all three read it.
 *
 * Unlike over USB (where Android shares desktop Linux's kernel-level USB
 * stack and is deliberately reported as ZMK_OS_LINUX, see
 * os_detection_usb.c), Android's BLE GATT read pattern IS distinguishable
 * from desktop Linux's - so it gets its own ZMK_OS_ANDROID value here
 * instead of folding into ZMK_OS_LINUX. One consequence worth knowing: with
 * only Windows/Android/iPhone real captures backing this logic,
 * `zmk_os_classify_ble()` currently has no path that returns ZMK_OS_LINUX
 * at all - a real desktop Linux capture (which reads Appearance) lands on
 * the Windows rule below instead, per the existing ambiguity decision. */
enum zmk_os zmk_os_classify_ble(const struct ble_fp_stats *stats) {
    if (stats->ancs_or_ams_present) {
        /* ANCS/AMS (Apple Notification Center/Media Service) are exposed by
         * iPhones/iPads pairing with accessories, not by macOS acting as a
         * BLE peripheral - if the opt-in GATT client probe saw them, that's
         * decisive over every other signal, and specifically means iOS. */
        return ZMK_OS_IOS;
    }

    if (stats->report_map_reads == 0 && stats->hids_info_reads == 0 && stats->pnp_id_reads == 0 &&
        stats->appearance_reads == 0) {
        return ZMK_OS_UNKNOWN;
    }

    /* Windows (VERIFIED, 2026-07-05 real capture) reads GAP Appearance in
     * addition to DIS PnP ID and the HIDS report map. Checked first because
     * a real Linux/BlueZ desktop capture the same day showed this exact
     * same pattern too (see module comment) - Windows has the larger
     * install base, so this genuinely ambiguous case deliberately resolves
     * to Windows rather than Linux (per module owner, 2026-07-05). */
    if (stats->pnp_id_reads > 0 && stats->appearance_reads > 0) {
        return ZMK_OS_WINDOWS;
    }

    /* Android (VERIFIED, 2026-07-05 real capture): Report Map + HIDS Info +
     * (usually) DIS PnP ID get read, but GAP Appearance never does - the
     * one signal that actually separated it from the real Windows/Linux
     * desktop captures above (both of which DO read Appearance). "No
     * Appearance" is the real Android signal, not "no PnP ID" as originally
     * (wrongly) assumed - see the module comment. Per module owner
     * (2026-07-05): reported as its own ZMK_OS_ANDROID rather than folded
     * into ZMK_OS_LINUX, since this pattern - unlike over USB - actually
     * distinguishes it from real desktop Linux. */
    if (stats->report_map_reads > 0 && stats->hids_info_reads > 0 && stats->appearance_reads == 0) {
        return ZMK_OS_ANDROID;
    }

    /* Fallback: some HIDS access happened but didn't match a clearer
     * pattern above. This is also where real iOS lands today (VERIFIED,
     * 2026-07-05 real iPhone capture: only HIDS Report Map was read, same
     * as macOS) since `ancs_or_ams_present` is never actually set - see the
     * comment above `zmk_os_classify_ble()`. Defaulting this ambiguous case
     * to macOS rather than iOS is deliberate (per module owner, 2026-07-05):
     * same reasoning as defaulting the Windows/Linux ambiguity to Windows -
     * pick the platform value more likely to be right/more common when the
     * signals genuinely can't tell them apart. */
    return ZMK_OS_MACOS;
}

// Track the connection, not the currently selected slot. Discovery can
// start before ZMK has stored the peer address during a new pairing.
struct discovery {
    struct k_work_delayable timer;
    struct bt_conn *pending;
    struct ble_fp_stats stats;
    bool settled;
    uint8_t retries;
};
static struct discovery sessions[CONFIG_BT_MAX_CONN];
static struct k_spinlock guard;

static void settle(struct k_work *work) {
    struct discovery *s = CONTAINER_OF(k_work_delayable_from_work(work), struct discovery, timer);
    k_spinlock_key_t key = k_spin_lock(&guard);
    struct bt_conn *conn = s->pending;
    if (!conn || k_work_delayable_is_pending(&s->timer)) {
        k_spin_unlock(&guard, key);
        return;
    }
    int index = zmk_ble_profile_index(bt_conn_get_dst(conn));
    if (index < 0 && s->retries++ < 8) {
        k_work_reschedule(&s->timer, K_MSEC(500));
        k_spin_unlock(&guard, key);
        return;
    }
    struct ble_fp_stats snapshot = s->stats;
    s->pending = NULL;
    s->settled = true;
    k_spin_unlock(&guard, key);
    if (index >= 0 && index < ZMK_BLE_PROFILE_COUNT) {
        zmk_os_detection_report_ble_detected(index, zmk_os_classify_ble(&snapshot));
    }
    bt_conn_unref(conn);
}

static void observe(struct bt_conn *conn, const struct bt_gatt_attr *attr) {
    struct discovery *s = &sessions[bt_conn_index(conn)];
    k_spinlock_key_t key = k_spin_lock(&guard);
    struct ble_fp_stats *stats = &s->stats;
    if (s->settled) {
        k_spin_unlock(&guard, key);
        return;
    }
    if (!bt_uuid_cmp(attr->uuid, BT_UUID_HIDS_REPORT_MAP)) {
        stats->report_map_reads = 1;
    } else if (!bt_uuid_cmp(attr->uuid, BT_UUID_HIDS_INFO)) {
        stats->hids_info_reads = 1;
    } else if (!bt_uuid_cmp(attr->uuid, BT_UUID_DIS_PNP_ID)) {
        stats->pnp_id_reads = 1;
    } else if (!bt_uuid_cmp(attr->uuid, BT_UUID_GAP_APPEARANCE)) {
        stats->appearance_reads = 1;
    } else {
        k_spin_unlock(&guard, key);
        return;
    }
    if (!s->pending) {
        s->pending = bt_conn_ref(conn);
    }
    k_work_reschedule(&s->timer, K_SECONDS(1));
    k_spin_unlock(&guard, key);
}

/* Zephyr 3.5 has no GATT authorization callback. Observe permitted ATT
 * reads without changing the permissions or status returned by Zephyr. */
uint8_t __real_bt_gatt_check_perm(struct bt_conn *, const struct bt_gatt_attr *, uint16_t);
uint8_t __wrap_bt_gatt_check_perm(struct bt_conn *conn, const struct bt_gatt_attr *attr,
                                  uint16_t mask) {
    uint8_t result = __real_bt_gatt_check_perm(conn, attr, mask);
    if (conn && result == 0 && (mask & BT_GATT_PERM_READ)) {
        observe(conn, attr);
    }
    return result;
}

static void disconnected(struct bt_conn *conn, uint8_t reason) {
    struct discovery *s = &sessions[bt_conn_index(conn)];
    k_spinlock_key_t key = k_spin_lock(&guard);
    k_work_cancel_delayable(&s->timer);
    struct bt_conn *pending = s->pending;
    s->pending = NULL;
    s->settled = false;
    s->retries = 0;
    s->stats = (struct ble_fp_stats){0};
    k_spin_unlock(&guard, key);
    if (pending) {
        bt_conn_unref(pending);
    }
}

static struct bt_conn_cb callbacks = {.disconnected = disconnected};

static int init_sessions(void) {
    for (int i = 0; i < ARRAY_SIZE(sessions); ++i) {
        k_work_init_delayable(&sessions[i].timer, settle);
    }
    bt_conn_cb_register(&callbacks);
    return 0;
}
SYS_INIT(init_sessions, APPLICATION, 45);
