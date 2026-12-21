/* SPDX-License-Identifier: Apache-2.0 */
#include "cobs.h"

size_t cobs_encode(const uint8_t *in, size_t len, uint8_t *out)
{
	size_t code_at = 0;
	size_t w = 1;
	uint8_t code = 1;

	for (size_t r = 0; r < len; r++) {
		if (in[r] == 0) {
			out[code_at] = code;
			code = 1;
			code_at = w++;
		} else {
			out[w++] = in[r];
			/* A full block: start the next one, unless the input ends here */
			if (++code == 0xFF && r + 1 < len) {
				out[code_at] = code;
				code = 1;
				code_at = w++;
			}
		}
	}
	out[code_at] = code;
	return w;
}

int cobs_decode(const uint8_t *in, size_t len, uint8_t *out, size_t out_size)
{
	size_t r = 0;
	size_t w = 0;

	while (r < len) {
		uint8_t code = in[r++];

		if (code == 0) {
			return -1;
		}
		for (uint8_t i = 1; i < code; i++) {
			if (r >= len || w >= out_size || in[r] == 0) {
				return -1;
			}
			out[w++] = in[r++];
		}
		if (code != 0xFF && r < len) {
			if (w >= out_size) {
				return -1;
			}
			out[w++] = 0;
		}
	}
	return (int)w;
}
