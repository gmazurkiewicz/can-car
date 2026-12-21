/* SPDX-License-Identifier: Apache-2.0 */
#include "canif.h"

#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/drivers/counter.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/byteorder.h>

#include "proto.h"

LOG_MODULE_REGISTER(canif, LOG_LEVEL_INF);

#define RX_RING_LEN  4096 /* power of two */
#define TXD_RING_LEN 64   /* power of two */
#define MAX_FILTERS  16

static const struct device *const can_dev = DEVICE_DT_GET(DT_CHOSEN(zephyr_canbus));
static const struct device *const counter_dev = DEVICE_DT_GET(DT_ALIAS(canlink_counter));

static void (*wake_cb)(void);
static uint32_t counter_hz;

/* RX ring: producers are interrupts (CAN RX, test generator), consumer the main loop */
static struct canif_rx rx_ring[RX_RING_LEN];
static uint32_t rx_head;
static uint32_t rx_tail;
static struct k_spinlock rx_lock;

static struct canif_txdone txd_ring[TXD_RING_LEN];
static uint32_t txd_head;
static uint32_t txd_tail;
static struct k_spinlock txd_lock;

static int filter_ids[MAX_FILTERS + 2];
static int filter_count;

static bool started;
static bool host_lost;
static bool tx_guard;
static uint8_t mode = MODE_LISTEN_ONLY;
static uint32_t bitrate = 500000;
static uint16_t sample_point;
static atomic_t status_changed;

static struct {
	uint32_t rx_frames;
	uint32_t tx_frames;
	uint32_t rx_dropped;
	uint32_t tx_errors;
	uint32_t gen_frames;
} stats;

/*
 * The controller's statistics restart from zero on every can_start() (the
 * MCAN driver calls CAN_STATS_RESET) and cannot be reset on request, so they
 * are accumulated here: *_last is the raw value already counted.
 */
static uint32_t overrun_last, overrun_acc;
static uint32_t bus_err_last, bus_err_acc;

/* Test generator */
static struct k_timer gen_timer;
static uint32_t gen_rate;
static uint32_t gen_left; /* 0 = endless */
static bool gen_endless;
static uint8_t gen_len;
static uint32_t gen_seq;
static uint32_t gen_acc;

uint32_t canif_now_us(void)
{
	uint32_t ticks = 0;

	(void)counter_get_value(counter_dev, &ticks);
	if (counter_hz == 1000000) {
		return ticks;
	}
	return (uint32_t)(((uint64_t)ticks * 1000000U) / counter_hz);
}

static void rx_push(const struct canif_rx *rec)
{
	k_spinlock_key_t key = k_spin_lock(&rx_lock);

	if (rx_head - rx_tail < RX_RING_LEN) {
		rx_ring[rx_head % RX_RING_LEN] = *rec;
		rx_head++;
	} else {
		stats.rx_dropped++;
	}
	k_spin_unlock(&rx_lock, key);
}

static void rx_cb(const struct device *dev, struct can_frame *frame, void *user_data)
{
	struct canif_rx rec;

	ARG_UNUSED(dev);
	ARG_UNUSED(user_data);

	rec.ts_us = canif_now_us();
	rec.id = frame->id & CANLINK_ID_MASK;
	if ((frame->flags & CAN_FRAME_IDE) != 0U) {
		rec.id |= CANLINK_ID_EFF;
	}
	if ((frame->flags & CAN_FRAME_RTR) != 0U) {
		rec.id |= CANLINK_ID_RTR;
	}
	rec.len = MIN(can_dlc_to_bytes(frame->dlc), 8);
	memcpy(rec.data, frame->data, rec.len);

	stats.rx_frames++;
	rx_push(&rec);
	if (rx_head - rx_tail >= 24 && wake_cb != NULL) {
		wake_cb();
	}
}

static void txd_push(uint16_t seq, uint8_t result)
{
	k_spinlock_key_t key = k_spin_lock(&txd_lock);

	if (txd_head - txd_tail < TXD_RING_LEN) {
		struct canif_txdone *ev = &txd_ring[txd_head % TXD_RING_LEN];

		ev->seq = seq;
		ev->result = result;
		ev->ts_us = canif_now_us();
		txd_head++;
	}
	k_spin_unlock(&txd_lock, key);
	if (wake_cb != NULL) {
		wake_cb();
	}
}

static void tx_cb(const struct device *dev, int error, void *user_data)
{
	uint16_t seq = (uint16_t)(uintptr_t)user_data;
	uint8_t result;

	ARG_UNUSED(dev);

	switch (error) {
	case 0:
		stats.tx_frames++;
		result = TX_OK;
		break;
	case -ENETDOWN:
		result = TX_ABORTED;
		break;
	case -ENETUNREACH:
		result = TX_BUS_OFF;
		break;
	default:
		result = TX_ERROR;
		break;
	}
	if (result != TX_OK) {
		stats.tx_errors++;
	}
	txd_push(seq, result);
}

static struct can_state_change_callback state_cb_data;

static void state_cb(const struct device *dev, struct can_state_change_callback *callback,
		     enum can_state state, struct can_bus_err_cnt err_cnt)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(callback);
	ARG_UNUSED(state);
	ARG_UNUSED(err_cnt);

	/* Wakes the main loop, which also runs canif_poll_guard() */
	atomic_set(&status_changed, 1);
	if (wake_cb != NULL) {
		wake_cb();
	}
}

static void gen_tick(struct k_timer *timer)
{
	struct canif_rx rec;

	ARG_UNUSED(timer);

	gen_acc += gen_rate;
	while (gen_acc >= 1000U) {
		gen_acc -= 1000U;
		if (!gen_endless) {
			if (gen_left == 0U) {
				k_timer_stop(&gen_timer);
				break;
			}
			gen_left--;
		}
		rec.ts_us = canif_now_us();
		rec.id = 0x5A5;
		rec.len = gen_len;
		memset(rec.data, 0xA5, sizeof(rec.data));
		sys_put_le32(gen_seq, rec.data); /* the first min(len, 4) bytes carry the sequence */
		gen_seq++;
		stats.gen_frames++;
		rx_push(&rec);
	}
	if (wake_cb != NULL) {
		wake_cb();
	}
}

static int remove_filters(void)
{
	for (int i = 0; i < filter_count; i++) {
		can_remove_rx_filter(can_dev, filter_ids[i]);
	}
	filter_count = 0;
	return 0;
}

static int add_filter(const struct can_filter *f)
{
	int id = can_add_rx_filter(can_dev, rx_cb, NULL, f);

	if (id < 0) {
		LOG_ERR("can_add_rx_filter failed: %d", id);
		return ERR_DRIVER;
	}
	filter_ids[filter_count++] = id;
	return 0;
}

static int accept_all(void)
{
	const struct can_filter std = {.id = 0, .mask = 0, .flags = 0};
	const struct can_filter ext = {.id = 0, .mask = 0, .flags = CAN_FILTER_IDE};
	int err;

	remove_filters();
	err = add_filter(&std);
	return err != 0 ? err : add_filter(&ext);
}

static can_mode_t zephyr_mode(uint8_t m)
{
	switch (m) {
	case MODE_NORMAL:
		return CAN_MODE_NORMAL;
	case MODE_LOOPBACK:
		/* Internal loopback: the TX pin stays recessive, the bus is never driven */
		return CAN_MODE_LOOPBACK | CAN_MODE_LISTENONLY;
	default:
		return CAN_MODE_LISTENONLY;
	}
}

static uint32_t bus_errors_total(void)
{
	return can_stats_get_bit_errors(can_dev) + can_stats_get_stuff_errors(can_dev) +
	       can_stats_get_crc_errors(can_dev) + can_stats_get_form_errors(can_dev) +
	       can_stats_get_ack_errors(can_dev);
}

static void fold(uint32_t raw, uint32_t *last, uint32_t *acc)
{
	/* A raw value below the last one means the driver reset its statistics */
	*acc += raw >= *last ? raw - *last : raw;
	*last = raw;
}

static void fold_controller_stats(void)
{
	fold(can_stats_get_rx_overruns(can_dev), &overrun_last, &overrun_acc);
	fold(bus_errors_total(), &bus_err_last, &bus_err_acc);
}

/* can_start() that keeps the accumulated statistics across the driver's reset */
static int controller_start(void)
{
	fold_controller_stats();
	int err = can_start(can_dev);

	overrun_last = can_stats_get_rx_overruns(can_dev);
	bus_err_last = bus_errors_total();
	return err;
}

static int apply_config(uint32_t new_bitrate, uint16_t new_sp, uint8_t new_mode)
{
	int err;

	err = can_set_mode(can_dev, zephyr_mode(new_mode));
	if (err != 0) {
		LOG_ERR("can_set_mode(%u) failed: %d", new_mode, err);
		return ERR_UNSUPPORTED;
	}

	if (new_sp == 0U) {
		err = can_set_bitrate(can_dev, new_bitrate);
	} else {
		struct can_timing timing;

		err = can_calc_timing(can_dev, &timing, new_bitrate, new_sp);
		if (err >= 0) {
			err = can_set_timing(can_dev, &timing);
		}
	}
	if (err != 0) {
		LOG_ERR("bit rate %u (sample point %u) not possible: %d", new_bitrate, new_sp, err);
		return ERR_BAD_VALUE;
	}

	bitrate = new_bitrate;
	sample_point = new_sp;
	mode = new_mode;
	return 0;
}

int canif_init(void (*wake)(void))
{
	int err;

	wake_cb = wake;

	if (!device_is_ready(counter_dev)) {
		LOG_ERR("counter not ready");
		return -ENODEV;
	}
	counter_hz = counter_get_frequency(counter_dev);
	counter_start(counter_dev);

	if (!device_is_ready(can_dev)) {
		LOG_ERR("CAN controller not ready");
		return -ENODEV;
	}
	can_init_state_change_callback(&state_cb_data, state_cb);
	err = can_add_state_change_callback(can_dev, &state_cb_data);
	if (err != 0) {
		LOG_ERR("can_add_state_change_callback failed: %d", err);
		return err;
	}

	err = apply_config(bitrate, 0, MODE_LISTEN_ONLY);
	if (err != 0) {
		return -EIO;
	}
	if (accept_all() != 0) {
		return -EIO;
	}
	k_timer_init(&gen_timer, gen_tick, NULL);
	LOG_INF("CAN ready, timestamp clock %u Hz, stopped, listen-only", counter_hz);
	return 0;
}

int canif_config(uint32_t new_bitrate, uint16_t new_sp, uint8_t new_mode)
{
	bool was_started = started;
	int err;

	if (new_mode > MODE_LOOPBACK || new_bitrate == 0U) {
		return ERR_BAD_VALUE;
	}
	if (was_started) {
		can_stop(can_dev);
		started = false;
	}
	err = apply_config(new_bitrate, new_sp, new_mode);
	if (err == 0) {
		host_lost = false;
		tx_guard = false;
	}
	if (was_started && controller_start() == 0) {
		started = true;
	}
	atomic_set(&status_changed, 1);
	return err;
}

int canif_set_filters(const uint8_t *entries, uint8_t count)
{
	int err = 0;

	if (count == 0U) {
		return accept_all();
	}
	if (count > MAX_FILTERS) {
		return ERR_BAD_VALUE;
	}
	remove_filters();
	for (uint8_t i = 0; i < count && err == 0; i++) {
		uint32_t id = sys_get_le32(&entries[i * 8]);
		uint32_t mask = sys_get_le32(&entries[i * 8 + 4]);
		struct can_filter f = {
			.id = id & CANLINK_ID_MASK,
			.mask = mask & CANLINK_ID_MASK,
			.flags = (id & CANLINK_ID_EFF) != 0U ? CAN_FILTER_IDE : 0,
		};

		if ((id & CANLINK_ID_EFF) == 0U) {
			f.id &= CAN_STD_ID_MASK;
			f.mask &= CAN_STD_ID_MASK;
		}
		err = add_filter(&f);
	}
	if (err != 0) {
		accept_all();
	}
	return err;
}

int canif_start(void)
{
	if (!started) {
		int err = controller_start();

		if (err != 0 && err != -EALREADY) {
			LOG_ERR("can_start failed: %d", err);
			return ERR_DRIVER;
		}
		started = true;
		atomic_set(&status_changed, 1);
	}
	return 0;
}

int canif_stop(void)
{
	if (started) {
		can_stop(can_dev); /* aborts pending transmissions: TX_DONE with TX_ABORTED */
		started = false;
		atomic_set(&status_changed, 1);
	}
	return 0;
}

uint8_t canif_send(uint16_t seq, uint32_t id, uint8_t len, const uint8_t *data)
{
	struct can_frame frame = {0};
	int err;

	if (len > 8U) {
		return TX_BAD_FRAME;
	}
	if (!started || mode == MODE_LISTEN_ONLY) {
		return TX_NOT_STARTED;
	}

	frame.id = id & CANLINK_ID_MASK;
	if ((id & CANLINK_ID_EFF) != 0U) {
		frame.flags |= CAN_FRAME_IDE;
	} else if (frame.id > CAN_STD_ID_MASK) {
		return TX_BAD_FRAME;
	}
	if ((id & CANLINK_ID_RTR) != 0U) {
		frame.flags |= CAN_FRAME_RTR;
	} else {
		memcpy(frame.data, data, len);
	}
	frame.dlc = can_bytes_to_dlc(len);

	err = can_send(can_dev, &frame, K_NO_WAIT, tx_cb, (void *)(uintptr_t)seq);
	switch (err) {
	case 0:
		return TX_OK;
	case -EAGAIN:
		return TX_QUEUE_FULL;
	case -ENETDOWN:
		return TX_NOT_STARTED;
	case -ENETUNREACH:
		return TX_BUS_OFF;
	case -EINVAL:
	case -ENOTSUP:
		return TX_BAD_FRAME;
	default:
		return TX_ERROR;
	}
}

static void force_listen_only(void)
{
	bool was_started = started;

	if (was_started) {
		can_stop(can_dev); /* aborts pending transmissions */
	}
	apply_config(bitrate, sample_point, MODE_LISTEN_ONLY);
	if (was_started) {
		controller_start();
	}
	atomic_set(&status_changed, 1);
}

void canif_host_lost(void)
{
	if (mode == MODE_LISTEN_ONLY) {
		return;
	}
	LOG_WRN("host watchdog expired: listen-only");
	force_listen_only();
	host_lost = true;
}

/*
 * Transmitting while the bus is not error-active means our frames, or our
 * error frames, disturb it (wrong bit rate, wiring, termination). This also
 * catches a bus that was already error-passive when normal mode was set.
 */
void canif_poll_guard(void)
{
	enum can_state state;

	if (mode != MODE_NORMAL || !started || can_get_state(can_dev, &state, NULL) != 0 ||
	    state == CAN_STATE_ERROR_ACTIVE) {
		return;
	}
	LOG_WRN("bus not error-active while transmitting: listen-only");
	force_listen_only();
	tx_guard = true;
}

void canif_test_gen(uint32_t rate, uint32_t count, uint8_t len)
{
	k_timer_stop(&gen_timer);
	if (rate == 0U) {
		return;
	}
	gen_rate = rate;
	gen_left = count;
	gen_endless = count == 0U;
	gen_len = MIN(len, 8);
	gen_seq = 0;
	gen_acc = 0;
	k_timer_start(&gen_timer, K_MSEC(1), K_MSEC(1));
}

bool canif_rx_pop(struct canif_rx *out)
{
	k_spinlock_key_t key = k_spin_lock(&rx_lock);
	bool have = rx_tail != rx_head;

	if (have) {
		*out = rx_ring[rx_tail % RX_RING_LEN];
		rx_tail++;
	}
	k_spin_unlock(&rx_lock, key);
	return have;
}

size_t canif_rx_pending(void)
{
	return rx_head - rx_tail;
}

bool canif_txdone_pop(struct canif_txdone *out)
{
	k_spinlock_key_t key = k_spin_lock(&txd_lock);
	bool have = txd_tail != txd_head;

	if (have) {
		*out = txd_ring[txd_tail % TXD_RING_LEN];
		txd_tail++;
	}
	k_spin_unlock(&txd_lock, key);
	return have;
}

bool canif_status_changed(void)
{
	return atomic_cas(&status_changed, 1, 0);
}

void canif_get_status(struct canif_status *out)
{
	enum can_state state = CAN_STATE_STOPPED;
	struct can_bus_err_cnt cnt = {0};

	can_get_state(can_dev, &state, &cnt);

	out->state = (uint8_t)state;
	out->tec = cnt.tx_err_cnt;
	out->rec = cnt.rx_err_cnt;
	out->flags = (started ? STATUS_STARTED : 0) | (host_lost ? STATUS_HOST_LOST : 0) |
		     (tx_guard ? STATUS_TX_GUARD : 0);
	out->mode = mode;
	out->bitrate = bitrate;
	out->rx_frames = stats.rx_frames;
	out->tx_frames = stats.tx_frames;
	fold_controller_stats();
	out->rx_overrun = overrun_acc;
	out->rx_dropped = stats.rx_dropped;
	out->tx_errors = stats.tx_errors;
	out->bus_errors = bus_err_acc;
	out->gen_frames = stats.gen_frames;
}

void canif_reset_stats(void)
{
	memset(&stats, 0, sizeof(stats));
	fold_controller_stats();
	overrun_acc = 0;
	bus_err_acc = 0;
}
