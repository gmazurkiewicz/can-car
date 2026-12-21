/* SPDX-License-Identifier: Apache-2.0 */
#ifndef CANLINK_COBS_H_
#define CANLINK_COBS_H_

#include <stddef.h>
#include <stdint.h>

/* Worst-case encoded size of len bytes, without the 0x00 delimiter. */
#define COBS_MAX_ENCODED(len) ((len) + (len) / 254 + 1)

/* Encode len bytes; out must hold COBS_MAX_ENCODED(len). Returns the encoded size. */
size_t cobs_encode(const uint8_t *in, size_t len, uint8_t *out);

/* Decode; returns the decoded size, or -1 on malformed input or if it exceeds out_size. */
int cobs_decode(const uint8_t *in, size_t len, uint8_t *out, size_t out_size);

#endif /* CANLINK_COBS_H_ */
