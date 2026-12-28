// SPDX-License-Identifier: MIT
// Sole owner of the central status LED. No sleeps in input or BLE callbacks.
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/init.h>
#include <zephyr/kernel.h>
#include <zmk/battery.h>
#include <zmk/ble.h>
#include <zmk/event_manager.h>
#include <zmk/events/activity_state_changed.h>
#include <zmk/events/ble_active_profile_changed.h>
#include <zmk/events/layer_state_changed.h>

#define BT_LAYER 2
static const struct gpio_dt_spec led = GPIO_DT_SPEC_GET(DT_NODELABEL(status_led), gpios);
static atomic_t sleeping, in_bt, exit_pending, ready;
static void update(struct k_work *work);
static K_WORK_DELAYABLE_DEFINE(timer, update);

// Timings alternate on/off. The leading dark gap on exit separates both
// pulses from an in-progress slow blink, even when the host is disconnected.
static const uint16_t slow[] = {240, 1260};
static const uint16_t leaving[] = {160, 180, 150, 180, 1100};
static const uint16_t waiting[] = {70, 50, 70, 3000};
static const uint16_t battery[] = {100, 150, 100, 150, 100, 150};
static const uint16_t connected[] = {1000};

static void update(struct k_work *work) {
    static const uint16_t *pattern;
    static size_t step, battery_steps;
    static bool boot = true, was_connected;
    const uint16_t *next = NULL;
    size_t count = 0;

    if (atomic_get(&sleeping)) {
        pattern = NULL;
        gpio_pin_set_dt(&led, 0);
        return;
    }
    bool online = bt_is_ready() && zmk_ble_active_profile_is_connected();
    if (atomic_get(&in_bt)) {
        boot = false;
        next = slow;
        count = ARRAY_SIZE(slow);
    } else if (atomic_get(&exit_pending)) {
        boot = false;
        next = leaving;
        count = ARRAY_SIZE(leaving);
    } else if (boot) {
        if (pattern != battery) {
            int level = zmk_battery_state_of_charge();
            battery_steps = level > 70 ? 6 : level > 30 ? 4 : 2;
        }
        next = battery;
        count = battery_steps;
    } else if (online && (!was_connected || pattern == connected)) {
        next = connected;
        count = ARRAY_SIZE(connected);
    } else if (!online) {
        next = waiting;
        count = ARRAY_SIZE(waiting);
    }
    was_connected = online;
    if (next != pattern) {
        pattern = next;
        step = 0;
    }
    if (pattern && step == count) {
        if (pattern == leaving || pattern == battery || pattern == connected) {
            if (pattern == leaving) {
                atomic_clear(&exit_pending);
            }
            boot = false;
            pattern = NULL;
            gpio_pin_set_dt(&led, 0);
            k_work_schedule(&timer, K_NO_WAIT);
            return;
        }
        step = 0;
    }
    if (!pattern) {
        gpio_pin_set_dt(&led, 0);
        return;
    }
    gpio_pin_set_dt(&led, (pattern == leaving) ? step % 2 : !(step % 2));
    uint16_t delay = pattern[step++];
    k_work_schedule(&timer, K_MSEC(delay));
}

static int led_event(const zmk_event_t *eh) {
    const struct zmk_layer_state_changed *layer = as_zmk_layer_state_changed(eh);
    const struct zmk_activity_state_changed *activity = as_zmk_activity_state_changed(eh);
    if (layer) {
        if (layer->layer != BT_LAYER || atomic_set(&in_bt, layer->state) == layer->state) {
            return ZMK_EV_EVENT_BUBBLE;
        }
        atomic_set(&exit_pending, !layer->state);
    } else if (activity) {
        if (activity->state == ZMK_ACTIVITY_IDLE ||
            atomic_set(&sleeping, activity->state == ZMK_ACTIVITY_SLEEP) ==
                (activity->state == ZMK_ACTIVITY_SLEEP)) {
            return ZMK_EV_EVENT_BUBBLE;
        }
        atomic_clear(&exit_pending);
    } else if (atomic_get(&in_bt) || atomic_get(&exit_pending)) {
        // Profile changes must not advance the layer blink pattern.
        return ZMK_EV_EVENT_BUBBLE;
    }
    if (atomic_get(&ready)) {
        k_work_reschedule(&timer, K_NO_WAIT);
    }
    return ZMK_EV_EVENT_BUBBLE;
}

ZMK_LISTENER(bt_layer_led, led_event);
ZMK_SUBSCRIPTION(bt_layer_led, zmk_layer_state_changed);
ZMK_SUBSCRIPTION(bt_layer_led, zmk_activity_state_changed);
ZMK_SUBSCRIPTION(bt_layer_led, zmk_ble_active_profile_changed);

static int init_led(void) {
    if (!gpio_is_ready_dt(&led)) {
        return -ENODEV;
    }
    int err = gpio_pin_configure_dt(&led, GPIO_OUTPUT_INACTIVE);
    if (err) {
        return err;
    }
    atomic_set(&ready, 1);
    k_work_schedule(&timer, K_MSEC(500));
    return 0;
}
SYS_INIT(init_led, APPLICATION, CONFIG_APPLICATION_INIT_PRIORITY);
