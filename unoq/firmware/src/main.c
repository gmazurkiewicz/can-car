/* SPDX-License-Identifier: Apache-2.0 */
/*
 * canlink: bridges FDCAN1 to Linux on the Arduino UNO Q.
 *
 * One thread does all the work: it decodes host commands, batches received
 * frames into RX_BATCH packets (flushed every millisecond or when a packet is
 * full), forwards TX completions, reports bus status, and runs the host
 * watchdog. Interrupt handlers only fill rings and wake it.
 */

#include <string.h>

#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/byteorder.h>

#include "canif.h"
#include "link.h"
#include "proto.h"

LOG_MODULE_REGISTER(canlink, LOG_LEVEL_INF);

#define FW_MAJOR 0
#define FW_MINOR 2
#define FW_PATCH 0

#define STATUS_PERIOD_MS 1000
#define BATCH_PERIOD_MS  1

static K_SEM_DEFINE(wake_sem, 0, 1);

static const struct gpio_dt_spec led_green = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
static const struct gpio_dt_spec led_red = GPIO_DT_SPEC_GET(DT_ALIAS(led1), gpios);

static int64_t last_heartbeat;
static bool host_seen;

static void wake(void)
{
	k_sem_give(&wake_sem);
}

static void send_ack(uint16_t seq, int err)
{
	uint8_t buf[3];

	sys_put_le16(seq, buf);
	if (err == 0) {
		link_send(MSG_ACK, buf, 2);
	} else {
		buf[2] = (uint8_t)err;
		link_send(MSG_NAK, buf, 3);
	}
}

static void send_hello(void)
{
	uint8_t buf[10] = {CANLINK_PROTO_VERSION, FW_MAJOR, FW_MINOR, FW_PATCH, 1, CAP_TEST_GEN};

	sys_put_le32(1000000, &buf[6]);
	link_send(MSG_HELLO, buf, sizeof(buf));
}

static bool send_status(void)
{
	struct canif_status st;
	struct link_stats ls;
	uint8_t buf[50];
	uint8_t *p = buf;

	canif_get_status(&st);
	link_get_stats(&ls);

	*p++ = 0; /* channel */
	*p++ = st.state;
	*p++ = st.tec;
	*p++ = st.rec;
	*p++ = st.flags;
	*p++ = st.mode;
	sys_put_le32(st.bitrate, p);
	p += 4;
	sys_put_le32(st.rx_frames, p);
	p += 4;
	sys_put_le32(st.tx_frames, p);
	p += 4;
	sys_put_le32(st.rx_overrun, p);
	p += 4;
	sys_put_le32(st.rx_dropped, p);
	p += 4;
	sys_put_le32(st.tx_errors, p);
	p += 4;
	sys_put_le32(st.bus_errors, p);
	p += 4;
	sys_put_le32(st.gen_frames, p);
	p += 4;
	sys_put_le32(ls.rx_bad, p);
	p += 4;
	sys_put_le32(ls.rx_overflow, p);
	p += 4;
	sys_put_le32(k_uptime_get_32(), p);
	p += 4;

	return link_send(MSG_STATUS, buf, p - buf);
}

static int check_channel(const uint8_t *payload, size_t len)
{
	if (len < 1) {
		return ERR_BAD_LENGTH;
	}
	return payload[0] == 0 ? 0 : ERR_BAD_CHANNEL;
}

static void handle_command(const uint8_t *pkt, size_t len)
{
	uint8_t type = pkt[0];
	uint16_t seq;
	const uint8_t *pl;
	size_t pl_len;
	int err = 0;

	if (len < 3) {
		return;
	}
	seq = sys_get_le16(&pkt[1]);
	pl = &pkt[3];
	pl_len = len - 3;

	last_heartbeat = k_uptime_get();
	host_seen = true;

	switch (type) {
	case CMD_HEARTBEAT:
		return;

	case CMD_HELLO:
		send_hello();
		break;

	case CMD_TX: {
		uint8_t result;
		uint8_t buf[7];

		if (pl_len < 7 || pl_len < 7U + pl[6]) {
			result = TX_BAD_FRAME;
		} else if (pl[0] != 0) {
			result = TX_BAD_FRAME;
		} else {
			result = canif_send(seq, sys_get_le32(&pl[1]), pl[6], &pl[7]);
		}
		if (result != TX_OK) {
			sys_put_le16(seq, buf);
			sys_put_le32(canif_now_us(), &buf[2]);
			buf[6] = result;
			link_send(MSG_TX_DONE, buf, sizeof(buf));
		}
		return;
	}

	case CMD_CONFIG:
		err = check_channel(pl, pl_len);
		if (err == 0 && pl_len < 8) {
			err = ERR_BAD_LENGTH;
		}
		if (err == 0) {
			err = canif_config(sys_get_le32(&pl[1]), sys_get_le16(&pl[5]), pl[7]);
		}
		break;

	case CMD_FILTERS:
		err = check_channel(pl, pl_len);
		if (err == 0 && (pl_len < 2 || pl_len != 2U + 8U * pl[1])) {
			err = ERR_BAD_LENGTH;
		}
		if (err == 0) {
			err = canif_set_filters(&pl[2], pl[1]);
		}
		break;

	case CMD_START:
		err = check_channel(pl, pl_len);
		if (err == 0) {
			err = canif_start();
		}
		break;

	case CMD_STOP:
		err = check_channel(pl, pl_len);
		if (err == 0) {
			err = canif_stop();
		}
		break;

	case CMD_BUS_SELECT:
		err = ERR_UNSUPPORTED;
		break;

	case CMD_TEST_GEN:
		if (pl_len < 9) {
			err = ERR_BAD_LENGTH;
		} else {
			canif_test_gen(sys_get_le32(&pl[0]), sys_get_le32(&pl[4]), pl[8]);
		}
		break;

	case CMD_RESET_STATS:
		canif_reset_stats();
		link_reset_stats();
		break;

	default:
		err = ERR_UNKNOWN_CMD;
		break;
	}

	send_ack(seq, err);
	if (type == CMD_CONFIG || type == CMD_START || type == CMD_STOP ||
	    type == CMD_RESET_STATS) {
		send_status();
	}
}

/* Move received frames into RX_BATCH packets while the link has room. */
static void flush_rx(bool force)
{
	static uint8_t batch[CANLINK_MAX_PACKET - 3];
	struct canif_rx rec;

	/* Wait for a fuller batch unless the period expired */
	if (!force && canif_rx_pending() < 24) {
		return;
	}

	while (canif_rx_pending() > 0) {
		size_t len = 1;
		uint8_t count = 0;

		/* Stop while the TX ring cannot take a full batch: frames wait in the RX ring */
		if (link_tx_free() < link_encoded_size(sizeof(batch))) {
			return;
		}
		while (len + CANLINK_FRAME_HDR + 8 <= sizeof(batch) && count < 255 &&
		       canif_rx_pop(&rec)) {
			uint8_t *p = &batch[len];

			sys_put_le32(rec.ts_us, p);
			sys_put_le32(rec.id, p + 4);
			p[8] = 0; /* channel */
			p[9] = 0; /* flags */
			p[10] = rec.len;
			memcpy(p + CANLINK_FRAME_HDR, rec.data, rec.len);
			len += CANLINK_FRAME_HDR + rec.len;
			count++;
		}
		batch[0] = count;
		link_send(MSG_RX_BATCH, batch, len);
	}
}

static void flush_txdone(void)
{
	struct canif_txdone ev;
	uint8_t buf[7];

	while (link_tx_free() >= link_encoded_size(sizeof(buf)) && canif_txdone_pop(&ev)) {
		sys_put_le16(ev.seq, buf);
		sys_put_le32(ev.ts_us, &buf[2]);
		buf[6] = ev.result;
		link_send(MSG_TX_DONE, buf, sizeof(buf));
	}
}

static void update_leds(int64_t now)
{
	struct canif_status st;
	bool lost = host_seen && now - last_heartbeat > CONFIG_CANLINK_HOST_TIMEOUT_MS;

	canif_get_status(&st);
	/* Green: slow blink when running, steady when stopped. Red: bus-off, error passive or
	 * host lost.
	 */
	gpio_pin_set_dt(&led_green, (st.flags & STATUS_STARTED) ? (now / 500) % 2 : 1);
	gpio_pin_set_dt(&led_red, st.state == STATE_BUS_OFF || st.state == STATE_ERROR_PASSIVE ||
					  lost);
}

int main(void)
{
	static uint8_t pkt[CANLINK_MAX_PACKET];
	int64_t next_batch = 0;
	int64_t next_status = 0;
	int64_t next_led = 0;

	gpio_pin_configure_dt(&led_green, GPIO_OUTPUT_INACTIVE);
	gpio_pin_configure_dt(&led_red, GPIO_OUTPUT_INACTIVE);

	if (link_init(wake) != 0 || canif_init(wake) != 0) {
		LOG_ERR("init failed");
		gpio_pin_set_dt(&led_red, 1);
		return 0;
	}
	LOG_INF("canlink %d.%d.%d, protocol %d", FW_MAJOR, FW_MINOR, FW_PATCH,
		CANLINK_PROTO_VERSION);
	send_hello();

	for (;;) {
		k_sem_take(&wake_sem, K_MSEC(BATCH_PERIOD_MS));
		int64_t now = k_uptime_get();
		size_t len;

		while ((len = link_poll(pkt, sizeof(pkt))) > 0) {
			handle_command(pkt, len);
		}

		flush_txdone();
		flush_rx(now >= next_batch);
		if (now >= next_batch) {
			next_batch = now + BATCH_PERIOD_MS;
		}

		if (host_seen && now - last_heartbeat > CONFIG_CANLINK_HOST_TIMEOUT_MS) {
			canif_host_lost(); /* no-op once in listen-only mode */
		}
		canif_poll_guard();

		if (canif_status_changed() || now >= next_status) {
			if (send_status()) {
				next_status = now + STATUS_PERIOD_MS;
			}
		}

		if (now >= next_led) {
			update_leds(now);
			next_led = now + 100;
		}
	}
	return 0;
}
