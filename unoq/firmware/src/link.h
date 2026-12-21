/* SPDX-License-Identifier: Apache-2.0 */
/* Packet link to Linux over LPUART1: COBS framing, CRC, interrupt-driven UART. */
#ifndef CANLINK_LINK_H_
#define CANLINK_LINK_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

struct link_stats {
	uint32_t rx_bad;      /* host packets dropped: bad COBS, CRC or length */
	uint32_t rx_overflow; /* host bytes dropped: RX ring full */
};

/* wake() is called from interrupt context when received bytes are waiting. */
int link_init(void (*wake)(void));

/* Queue one packet. Returns false, without queuing anything, if it does not fit. */
bool link_send(uint8_t type, const uint8_t *payload, size_t len);

/* Free space in the TX ring, in bytes of encoded data. */
size_t link_tx_free(void);

/* Encoded size of a packet with this payload length, including the delimiter. */
size_t link_encoded_size(size_t payload_len);

/*
 * Return the next valid received packet (type + payload, CRC stripped) in pkt.
 * Returns its length, or 0 if no complete packet is waiting.
 */
size_t link_poll(uint8_t *pkt, size_t size);

void link_get_stats(struct link_stats *stats);
void link_reset_stats(void);

#endif /* CANLINK_LINK_H_ */
