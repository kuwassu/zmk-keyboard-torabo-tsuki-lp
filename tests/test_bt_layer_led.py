"""Run the central LED driver against a deterministic clock and simulated GPIO."""
from pathlib import Path
import subprocess
import tempfile

source = (Path(__file__).resolve().parents[1] / "src/bt_layer_led.c").read_text()
driver = "\n".join(line for line in source.splitlines() if not line.startswith("#include"))
shim = r"""
#include <stdbool.h>
#include <assert.h>
#include <stddef.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
struct gpio_dt_spec { int pin; };
struct k_work { int dummy; };
struct zmk_layer_state_changed { int layer; bool state; };
struct zmk_activity_state_changed { int state; };
typedef struct { struct zmk_layer_state_changed *layer; struct zmk_activity_state_changed *activity; } zmk_event_t;
enum { ZMK_ACTIVITY_IDLE, ZMK_ACTIVITY_SLEEP, ZMK_ACTIVITY_ACTIVE };
typedef int atomic_t;
static int atomic_set(int *p,int value) {int was=*p; *p=value; return was;}
#define atomic_get(p) (*(p))
#define atomic_clear(p) atomic_set(p,0)
#define GPIO_DT_SPEC_GET(...) {0}
#define gpio_is_ready_dt(p) true
#define gpio_pin_configure_dt(...) 0
#define gpio_pin_set_dt(p,v) (light=(v))
#define K_WORK_DELAYABLE_DEFINE(n,f) int n
#define ARRAY_SIZE(a) (sizeof(a)/sizeof(*a))
#define K_MSEC(ms) (ms)
#define K_NO_WAIT 0
#define k_work_schedule(w,ms) (scheduled_ms=(ms))
#define k_work_reschedule(w,ms) (scheduled_ms=(ms))
#define as_zmk_layer_state_changed(e) ((e)->layer)
#define as_zmk_activity_state_changed(e) ((e)->activity)
#define ZMK_EV_EVENT_BUBBLE 0
#define ZMK_LISTENER(...)
#define ZMK_SUBSCRIPTION(...)
#define SYS_INIT(...)
#define zmk_battery_state_of_charge() 50
#define bt_is_ready() true
#define zmk_ble_active_profile_is_connected() host
static int light, scheduled_ms;
static bool host=true;
"""
test = r"""
static void tick(int value, int ms) {
    scheduled_ms=-1;
    update(NULL);
    if(light!=value || scheduled_ms!=ms) fprintf(stderr,"want %d %d got %d %d\n",value,ms,light,scheduled_ms);
    assert(light==value && scheduled_ms==ms);
}
static void layer(bool active) {
    struct zmk_layer_state_changed ev={2,active};
    led_event(&(zmk_event_t){.layer=&ev});
    assert(scheduled_ms==0);
}
static void profile(bool online) {
    host=online;
    led_event(&(zmk_event_t){0});
}
int main(void) {
    assert(init_led()==0 && scheduled_ms==500);
    tick(1,100); tick(0,150); tick(1,100); tick(0,150); tick(0,0); tick(0,-1);
    layer(true); tick(1,240); profile(false); assert(scheduled_ms==240);
    tick(0,1260); tick(1,240); layer(false);
    tick(0,160); tick(1,180); profile(false); assert(scheduled_ms==180);
    tick(0,150); tick(1,180); tick(0,1100); tick(0,0);
    tick(1,70); tick(0,50); tick(1,70); tick(0,3000);
    profile(true); tick(1,1000); tick(0,0); tick(0,-1);
    layer(true); tick(1,240); layer(false); tick(0,160);
    layer(true); tick(1,240);
    struct zmk_activity_state_changed ev={ZMK_ACTIVITY_SLEEP};
    led_event(&(zmk_event_t){.activity=&ev}); tick(0,-1);
    ev.state=ZMK_ACTIVITY_ACTIVE;
    led_event(&(zmk_event_t){.activity=&ev}); tick(1,240);
    layer(false); tick(0,160); tick(1,180); tick(0,150); tick(1,180);
    tick(0,1100); tick(0,0); tick(0,-1);
    puts("PASS: battery, BT layer priority, exit pulses, reconnect, re-entry, sleep and wake");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / "led"
    subprocess.run(["cc", "-std=c11", "-x", "c", "-", "-o", str(exe)],
                   input=shim + driver + test, text=True, check=True)
    subprocess.run([str(exe)], check=True)
