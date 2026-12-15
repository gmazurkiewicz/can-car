/*
 * can-car status LED.
 *
 *   no fault: 60 ms heartbeat every 2 s, plus a short flash on CAN RX/TX activity
 *   fault:    N blinks (200 ms on, 300 ms off), 1.5 s pause, repeated; N = lowest active fault code
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/util.h>

#include "status_led.h"

#define HEARTBEAT_ON_MS     60
#define HEARTBEAT_PERIOD_MS 2000
#define ACTIVITY_ON_MS      15
#define ACTIVITY_OFF_MS     35
#define BLINK_ON_MS         200
#define BLINK_OFF_MS        300
#define CODE_PAUSE_MS       1500

BUILD_ASSERT(STATUS_FAULT_MAX <= ATOMIC_BITS, "fault codes must fit in one atomic word");

static const struct gpio_dt_spec led = GPIO_DT_SPEC_GET(DT_ALIAS(status_led), gpios);

/* Bit (code - 1) is set while fault `code` is active. */
static atomic_t faults;

/* Given on CAN activity and on fault changes; wakes the LED thread from its heartbeat pause. */
static K_SEM_DEFINE(wakeup, 0, 1);

void status_led_set_fault(enum status_fault fault, bool active)
{
	if (fault < 1 || fault > STATUS_FAULT_MAX) {
		return;
	}

	if (active) {
		atomic_set_bit(&faults, fault - 1);
	} else {
		atomic_clear_bit(&faults, fault - 1);
	}

	k_sem_give(&wakeup);
}

void status_led_activity(void)
{
	k_sem_give(&wakeup);
}

/* Lowest active fault code, or 0 if none. */
static int active_fault(void)
{
	return find_lsb_set((uint32_t)atomic_get(&faults));
}

static void led_on_for(int32_t ms)
{
	gpio_pin_set_dt(&led, 1);
	k_msleep(ms);
	gpio_pin_set_dt(&led, 0);
}

static void show_fault(int code)
{
	for (int i = 0; i < code; i++) {
		led_on_for(BLINK_ON_MS);
		k_msleep(BLINK_OFF_MS);
	}

	k_msleep(CODE_PAUSE_MS);

	/* Activity during the blink code is not shown. */
	k_sem_reset(&wakeup);
}

static void show_heartbeat(void)
{
	led_on_for(HEARTBEAT_ON_MS);

	int64_t end = k_uptime_get() + HEARTBEAT_PERIOD_MS - HEARTBEAT_ON_MS;
	int64_t remaining;

	while ((remaining = end - k_uptime_get()) > 0) {
		if (k_sem_take(&wakeup, K_MSEC(remaining)) != 0) {
			break;
		}

		if (active_fault() != 0) {
			return;
		}

		/* CAN activity */
		k_msleep(ACTIVITY_OFF_MS);
		led_on_for(ACTIVITY_ON_MS);
	}
}

static void status_led_thread(void *p1, void *p2, void *p3)
{
	ARG_UNUSED(p1);
	ARG_UNUSED(p2);
	ARG_UNUSED(p3);

	if (!gpio_is_ready_dt(&led) || gpio_pin_configure_dt(&led, GPIO_OUTPUT_INACTIVE) != 0) {
		return;
	}

	while (true) {
		int code = active_fault();

		if (code != 0) {
			show_fault(code);
		} else {
			show_heartbeat();
		}
	}
}

K_THREAD_DEFINE(status_led, CONFIG_CAN_CAR_STATUS_LED_THREAD_STACK_SIZE, status_led_thread, NULL,
		NULL, NULL, K_LOWEST_APPLICATION_THREAD_PRIO, 0, 0);
