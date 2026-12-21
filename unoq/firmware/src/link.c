/* SPDX-License-Identifier: Apache-2.0 */
#include "link.h"

#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/crc.h>
#include <zephyr/sys/ring_buffer.h>

#include "cobs.h"
#include "proto.h"

LOG_MODULE_REGISTER(link, LOG_LEVEL_INF);

#define TX_RING_SIZE (32 * 1024)
#define RX_RING_SIZE 4096
#define ENC_MAX      (COBS_MAX_ENCODED(CANLINK_MAX_PACKET) + 1)

static const struct device *const uart = DEVICE_DT_GET(DT_ALIAS(canlink_uart));

RING_BUF_DECLARE(tx_ring, TX_RING_SIZE);
RING_BUF_DECLARE(rx_ring, RX_RING_SIZE);
static struct k_spinlock tx_lock;
static struct k_spinlock rx_lock;

static void (*wake_cb)(void);
static struct link_stats stats;

/* Receive-side frame assembly (thread context only) */
static uint8_t enc_buf[ENC_MAX];
static size_t enc_len;
static bool enc_overflow;

static void uart_isr(const struct device *dev, void *user_data)
{
	ARG_UNUSED(user_data);

	uart_irq_update(dev);
	{
		if (uart_irq_rx_ready(dev)) {
			uint8_t buf[16];
			int n = uart_fifo_read(dev, buf, sizeof(buf));

			if (n > 0) {
				k_spinlock_key_t key = k_spin_lock(&rx_lock);
				uint32_t put = ring_buf_put(&rx_ring, buf, n);

				k_spin_unlock(&rx_lock, key);
				stats.rx_overflow += n - put;
				if (wake_cb != NULL) {
					wake_cb();
				}
			}
		}

		if (uart_irq_tx_ready(dev)) {
			k_spinlock_key_t key = k_spin_lock(&tx_lock);
			uint8_t *data;
			uint32_t avail = ring_buf_get_ptr(&tx_ring, &data, 0);

			if (avail == 0) {
				uart_irq_tx_disable(dev);
			} else {
				int sent = uart_fifo_fill(dev, data, MIN(avail, 16));

				if (sent > 0) {
					ring_buf_consume(&tx_ring, sent);
				}
			}
			k_spin_unlock(&tx_lock, key);
		}
	}
}

int link_init(void (*wake)(void))
{
	const struct uart_config cfg = {
		.baudrate = CONFIG_CANLINK_UART_BAUD,
		.parity = UART_CFG_PARITY_NONE,
		.stop_bits = UART_CFG_STOP_BITS_1,
		.data_bits = UART_CFG_DATA_BITS_8,
		.flow_ctrl = IS_ENABLED(CONFIG_CANLINK_UART_FLOW_CONTROL) ? UART_CFG_FLOW_CTRL_RTS_CTS
									 : UART_CFG_FLOW_CTRL_NONE,
	};
	int err;

	if (!device_is_ready(uart)) {
		LOG_ERR("UART not ready");
		return -ENODEV;
	}
	err = uart_configure(uart, &cfg);
	if (err != 0) {
		LOG_ERR("uart_configure failed: %d", err);
		return err;
	}

	wake_cb = wake;
	uart_irq_callback_user_data_set(uart, uart_isr, NULL);
	uart_irq_rx_enable(uart);
	LOG_INF("link: %d baud, flow control %s", cfg.baudrate,
		cfg.flow_ctrl == UART_CFG_FLOW_CTRL_RTS_CTS ? "RTS/CTS" : "off");
	return 0;
}

size_t link_encoded_size(size_t payload_len)
{
	return COBS_MAX_ENCODED(1 + payload_len + 2) + 1;
}

size_t link_tx_free(void)
{
	k_spinlock_key_t key = k_spin_lock(&tx_lock);
	size_t space = ring_buf_space_get(&tx_ring);

	k_spin_unlock(&tx_lock, key);
	return space;
}

bool link_send(uint8_t type, const uint8_t *payload, size_t len)
{
	static uint8_t raw[CANLINK_MAX_PACKET];
	static uint8_t enc[ENC_MAX];
	size_t raw_len = 1 + len + 2;

	if (raw_len > sizeof(raw)) {
		return false;
	}

	raw[0] = type;
	memcpy(&raw[1], payload, len);
	sys_put_le16(crc16_itu_t(0xFFFF, raw, 1 + len), &raw[1 + len]);

	size_t enc_len_out = cobs_encode(raw, raw_len, enc);

	enc[enc_len_out++] = 0x00;

	k_spinlock_key_t key = k_spin_lock(&tx_lock);
	bool fits = ring_buf_space_get(&tx_ring) >= enc_len_out;

	if (fits) {
		ring_buf_put(&tx_ring, enc, enc_len_out);
	}
	k_spin_unlock(&tx_lock, key);

	if (fits) {
		uart_irq_tx_enable(uart);
	}
	return fits;
}

static size_t decode_frame(uint8_t *pkt, size_t size)
{
	uint8_t raw[CANLINK_MAX_PACKET];
	int n = cobs_decode(enc_buf, enc_len, raw, sizeof(raw));

	if (n < 3) {
		stats.rx_bad++;
		return 0;
	}
	uint16_t crc = sys_get_le16(&raw[n - 2]);

	if (crc != crc16_itu_t(0xFFFF, raw, n - 2) || (size_t)(n - 2) > size) {
		stats.rx_bad++;
		return 0;
	}
	memcpy(pkt, raw, n - 2);
	return n - 2;
}

size_t link_poll(uint8_t *pkt, size_t size)
{
	/* Bytes taken from the RX ring but not yet examined */
	static uint8_t chunk[64];
	static size_t chunk_pos;
	static size_t chunk_len;

	for (;;) {
		if (chunk_pos == chunk_len) {
			k_spinlock_key_t key = k_spin_lock(&rx_lock);

			chunk_len = ring_buf_get(&rx_ring, chunk, sizeof(chunk));
			k_spin_unlock(&rx_lock, key);
			chunk_pos = 0;
			if (chunk_len == 0) {
				return 0;
			}
		}

		uint8_t b = chunk[chunk_pos++];

		if (b != 0x00) {
			if (enc_len < sizeof(enc_buf)) {
				enc_buf[enc_len++] = b;
			} else {
				enc_overflow = true;
			}
			continue;
		}

		/* Delimiter: a complete frame (empty if two delimiters follow each other) */
		size_t len = 0;

		if (enc_overflow) {
			stats.rx_bad++;
		} else if (enc_len > 0) {
			len = decode_frame(pkt, size);
		}
		enc_len = 0;
		enc_overflow = false;
		if (len > 0) {
			return len;
		}
	}
}

void link_get_stats(struct link_stats *out)
{
	*out = stats;
}

void link_reset_stats(void)
{
	memset(&stats, 0, sizeof(stats));
}
