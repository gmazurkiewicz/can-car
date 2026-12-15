/*
 * can-car status LED.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef CAN_CAR_STATUS_LED_H_
#define CAN_CAR_STATUS_LED_H_

#include <stdbool.h>

/*
 * Fault codes. The LED blinks the lowest active code: N blinks, then a pause.
 * Channel numbers are the devicetree order of the cannectivity channels (0 = HS-CAN, 1 = MS-CAN).
 */
enum status_fault {
	STATUS_FAULT_CHANNEL0_INIT = 1, /* HS-CAN controller (bxCAN) failed to initialize */
	STATUS_FAULT_CHANNEL1_INIT = 2, /* MS-CAN controller (MCP2515 / SPI) failed to initialize */
	STATUS_FAULT_USB = 3,           /* gs_usb registration or USB stack start failed */
	STATUS_FAULT_CAN_BUS = 4,       /* a started channel is error-passive or bus-off */
	STATUS_FAULT_MAX = STATUS_FAULT_CAN_BUS,
};

/* Fault code for a channel that failed to initialize, by devicetree channel index. */
#define STATUS_FAULT_CHANNEL_INIT(ch) ((enum status_fault)(STATUS_FAULT_CHANNEL0_INIT + (ch)))

#ifdef CONFIG_CAN_CAR_STATUS_LED

void status_led_set_fault(enum status_fault fault, bool active);
void status_led_activity(void);

#else

static inline void status_led_set_fault(enum status_fault fault, bool active)
{
	(void)fault;
	(void)active;
}

static inline void status_led_activity(void)
{
}

#endif /* CONFIG_CAN_CAR_STATUS_LED */

#endif /* CAN_CAR_STATUS_LED_H_ */
