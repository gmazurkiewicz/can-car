/* SPDX-License-Identifier: Apache-2.0 */
/* FDCAN1 wrapper: configuration, RX ring with timestamps, TX with completion events. */
#ifndef CANLINK_CANIF_H_
#define CANLINK_CANIF_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

struct canif_rx {
	uint32_t ts_us;
	uint32_t id; /* CANLINK_ID_* flags + identifier */
	uint8_t len;
	uint8_t data[8];
};

struct canif_txdone {
	uint16_t seq;
	uint8_t result; /* TX_* */
	uint32_t ts_us;
};

struct canif_status {
	uint8_t state; /* STATE_* */
	uint8_t tec;
	uint8_t rec;
	uint8_t flags; /* STATUS_* */
	uint8_t mode;  /* MODE_* */
	uint32_t bitrate;
	uint32_t rx_frames;
	uint32_t tx_frames;
	uint32_t rx_overrun; /* lost in the controller (RX FIFO full) */
	uint32_t rx_dropped; /* lost in the RX ring (link to Linux too slow) */
	uint32_t tx_errors;
	uint32_t bus_errors; /* bit, stuff, CRC, form and ACK errors */
	uint32_t gen_frames; /* frames made by the test generator */
};

/* wake() is called from interrupt context when there is work for the main loop. */
int canif_init(void (*wake)(void));

uint32_t canif_now_us(void);

/* Each returns 0 or an ERR_* code for a NAK. */
int canif_config(uint32_t bitrate, uint16_t sample_point, uint8_t mode);
int canif_set_filters(const uint8_t *entries, uint8_t count);
int canif_start(void);
int canif_stop(void);

/* Queue a frame. Returns TX_OK if queued (a TX_DONE event follows), else the TX_* result. */
uint8_t canif_send(uint16_t seq, uint32_t id, uint8_t len, const uint8_t *data);

/* Host watchdog expired: abort transmissions and fall back to listen-only. */
void canif_host_lost(void);

/* In normal mode, drop to listen-only once the bus left error-active (main loop) */
void canif_poll_guard(void);

void canif_test_gen(uint32_t rate, uint32_t count, uint8_t len);

bool canif_rx_pop(struct canif_rx *out);
size_t canif_rx_pending(void);
bool canif_txdone_pop(struct canif_txdone *out);

/* True once after the bus state or configuration changed. */
bool canif_status_changed(void);
void canif_get_status(struct canif_status *out);
void canif_reset_stats(void);

#endif /* CANLINK_CANIF_H_ */
