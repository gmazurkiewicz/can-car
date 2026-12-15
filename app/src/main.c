/*
 * can-car firmware main(): CANnectivity's main() with fault tolerance and a boot report.
 *
 * Differences from CANnectivity's app/src/main.c:
 *   - Channels whose CAN controller failed to initialize (e.g. MCP2515 missing or miswired) are
 *     left out instead of aborting, so the remaining channels still work over USB.
 *   - Every step is logged (RTT in the debug build) and faults are shown on the status LED.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/util.h>

#include <cannectivity/usb/class/gs_usb.h>

#include "cannectivity.h"
#include "status_led.h"
#include "zephyr/app_version.h"

LOG_MODULE_REGISTER(can_car, CONFIG_CANNECTIVITY_LOG_LEVEL);

BUILD_ASSERT(CANNECTIVITY_DT_HAS_CHANNEL, "can-car needs cannectivity-channel nodes");

#define CHANNEL_DEV(node_id)  DEVICE_DT_GET(DT_PHANDLE(node_id, can_controller))
#define CHANNEL_NAME(node_id) DT_NODE_FULL_NAME(node_id)

/* All channels, in devicetree order (0 = HS-CAN, 1 = MS-CAN). */
static const struct device *const dt_channels[] = {
	CANNECTIVITY_DT_FOREACH_CHANNEL_SEP(CHANNEL_DEV, (,))
};
static const char *const dt_channel_names[] = {
	CANNECTIVITY_DT_FOREACH_CHANNEL_SEP(CHANNEL_NAME, (,))
};

#define NUM_DT_CHANNELS ARRAY_SIZE(dt_channels)

BUILD_ASSERT(NUM_DT_CHANNELS <= STATUS_FAULT_CHANNEL1_INIT - STATUS_FAULT_CHANNEL0_INIT + 1,
	     "status LED has fault codes for two channels only");

/* gs_usb channel number -> devicetree channel index. */
static uint8_t gs_to_dt[NUM_DT_CHANNELS];

/* Bit per devicetree channel that reported a bus error (error-passive or bus-off). */
static atomic_t bus_errors;

static int event_cb(const struct device *dev, uint16_t ch, enum gs_usb_event event,
		    void *user_data)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(user_data);

	if (ch >= NUM_DT_CHANNELS) {
		return -EINVAL;
	}

	uint8_t dt_ch = gs_to_dt[ch];

	switch (event) {
	case GS_USB_EVENT_CHANNEL_ACTIVITY_RX:
	case GS_USB_EVENT_CHANNEL_ACTIVITY_TX:
		status_led_activity();
		break;
	case GS_USB_EVENT_CHANNEL_STARTED:
		LOG_INF("ch%u (%s) started", dt_ch, dt_channel_names[dt_ch]);
		break;
	case GS_USB_EVENT_CHANNEL_STOPPED:
		LOG_INF("ch%u (%s) stopped", dt_ch, dt_channel_names[dt_ch]);
		atomic_clear_bit(&bus_errors, dt_ch);
		status_led_set_fault(STATUS_FAULT_CAN_BUS, atomic_get(&bus_errors) != 0);
		break;
	case GS_USB_EVENT_CHANNEL_ERROR_ON:
		LOG_WRN("ch%u (%s) bus error (error-passive or bus-off)", dt_ch,
			dt_channel_names[dt_ch]);
		atomic_set_bit(&bus_errors, dt_ch);
		status_led_set_fault(STATUS_FAULT_CAN_BUS, true);
		break;
	case GS_USB_EVENT_CHANNEL_ERROR_OFF:
		LOG_INF("ch%u (%s) bus error cleared", dt_ch, dt_channel_names[dt_ch]);
		atomic_clear_bit(&bus_errors, dt_ch);
		status_led_set_fault(STATUS_FAULT_CAN_BUS, atomic_get(&bus_errors) != 0);
		break;
	default:
		break;
	}

	return 0;
}

static const struct gs_usb_ops gs_usb_ops = {
#ifdef CONFIG_CANNECTIVITY_TIMESTAMP
	.timestamp = cannectivity_timestamp_get,
#endif
#ifdef CONFIG_CANNECTIVITY_TERMINATION_GPIO
	.set_termination = cannectivity_set_termination,
	.get_termination = cannectivity_get_termination,
#endif
	.event = event_cb,
};

static void fail(enum status_fault fault)
{
	status_led_set_fault(fault, true);
}

int main(void)
{
	const struct device *gs_usb = DEVICE_DT_GET(DT_NODELABEL(gs_usb0));
	const struct device *channels[NUM_DT_CHANNELS];
	size_t nchannels = 0;
	int err;

	LOG_INF("can-car firmware %s (CANnectivity app), variant %s, core clock %u Hz",
		APP_VERSION_STRING, CAN_CAR_VARIANT, sys_clock_hw_cycles_per_sec());

	for (size_t i = 0; i < NUM_DT_CHANNELS; i++) {
		const struct device *dev = dt_channels[i];

		if (!device_is_ready(dev)) {
			LOG_ERR("ch%u (%s, %s): controller FAILED to initialize, channel disabled "
				"(see the driver error above)",
				(unsigned int)i, dt_channel_names[i], dev->name);
			fail(STATUS_FAULT_CHANNEL_INIT(i));
			continue;
		}

		LOG_INF("ch%u (%s, %s): OK, gs_usb channel %u", (unsigned int)i,
			dt_channel_names[i], dev->name, (unsigned int)nchannels);
		gs_to_dt[nchannels] = (uint8_t)i;
		channels[nchannels++] = dev;
	}

	if (nchannels == 0) {
		LOG_ERR("no working CAN channel, USB not started");
		return 0;
	}

	if (!device_is_ready(gs_usb)) {
		LOG_ERR("gs_usb USB device not ready");
		fail(STATUS_FAULT_USB);
		return 0;
	}

	if (IS_ENABLED(CONFIG_CANNECTIVITY_TERMINATION_GPIO)) {
		err = cannectivity_termination_init();
		if (err != 0) {
			LOG_ERR("failed to initialize termination GPIOs (err %d)", err);
		}
	}

	if (IS_ENABLED(CONFIG_CANNECTIVITY_TIMESTAMP)) {
		err = cannectivity_timestamp_init();
		if (err != 0) {
			LOG_ERR("failed to initialize timestamp counter (err %d)", err);
			fail(STATUS_FAULT_USB);
			return 0;
		}
	}

	err = gs_usb_register(gs_usb, channels, nchannels, &gs_usb_ops, NULL);
	if (err != 0) {
		LOG_ERR("failed to register gs_usb (err %d)", err);
		fail(STATUS_FAULT_USB);
		return 0;
	}

	err = cannectivity_usb_init();
	if (err != 0) {
		LOG_ERR("failed to enable USB device (err %d)", err);
		fail(STATUS_FAULT_USB);
		return 0;
	}

	if (IS_ENABLED(CONFIG_CANNECTIVITY_DFU_SUPPORT)) {
		err = cannectivity_dfu_init();
		if (err != 0) {
			LOG_ERR("failed to initialize DFU (err %d)", err);
		}
	}

	LOG_INF("USB started with %u of %u CAN channel(s); waiting for the host",
		(unsigned int)nchannels, (unsigned int)NUM_DT_CHANNELS);

	return 0;
}
