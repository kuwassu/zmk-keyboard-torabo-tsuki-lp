/*
 * Copyright (c) 2026 cormoran
 *
 * SPDX-License-Identifier: MIT
 */

#pragma once



#include <zephyr/kernel.h>
#include <zmk/event_manager.h>

/* Keep values stable: used in custom settings persistence (0 doubles as
 * "no override"/AUTO) and mapped one-to-one to the RPC proto's Os enum.
 * Append new values at the end - never renumber existing ones. */
enum zmk_os {
    ZMK_OS_UNKNOWN = 0,
    ZMK_OS_WINDOWS = 1,
    ZMK_OS_MACOS = 2,
    ZMK_OS_LINUX = 3,
    ZMK_OS_IOS = 4,
    ZMK_OS_ANDROID = 5,
};



/* --- USB fingerprint (os_detection_usb.c -> classifier) --- */

/* Small fixed set of "interesting" wLength values seen in real captures;
 * anything else falls into `string_wlength_other`. See docs/fingerprints.md
 * for the data these buckets are derived from. */
enum usb_fp_wlength_bucket {
    USB_FP_WLENGTH_255 = 0, /* Linux tends to request the full 255-byte buffer once */
    USB_FP_WLENGTH_2,       /* both OSes probe the descriptor header (2 bytes) first */
    USB_FP_WLENGTH_COUNT,
};

struct usb_fp_stats {
    uint16_t string_wlength_hist[USB_FP_WLENGTH_COUNT];
    uint16_t string_wlength_other;
    uint16_t string_request_count;
    bool bos_requested;
    uint16_t bos_wlength;
};

enum zmk_os zmk_os_classify_usb(const struct usb_fp_stats *stats);

/* Called by os_detection_usb.c once a USB enumeration cycle has settled. */
void zmk_os_detection_report_usb(enum zmk_os detected);

/* --- BLE fingerprint (os_detection_ble.c -> classifier) --- */

struct ble_fp_stats {
    uint16_t att_mtu;
    uint16_t initial_conn_interval; /* 1.25ms units, as reported by bt_conn_cb */
    uint8_t report_map_reads;
    uint8_t hids_info_reads;
    uint8_t report_ref_reads;
    uint8_t pnp_id_reads;
    uint8_t appearance_reads;
    bool ancs_or_ams_present; /* only meaningful when the GATT client probe ran */
};

enum zmk_os zmk_os_classify_ble(const struct ble_fp_stats *stats);

/* Called by os_detection_ble.c once a BLE fingerprint has settled for a profile. */
void zmk_os_detection_report_ble_detected(uint8_t profile_index, enum zmk_os detected);
