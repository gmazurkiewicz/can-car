/* SPDX-License-Identifier: Apache-2.0 */
/*
 * canlink protocol between the STM32U585 and Linux (canlinkd).
 *
 * Every packet is COBS-encoded and terminated by a 0x00 byte. Decoded:
 *
 *   type:u8  payload  crc16:u16
 *
 * crc16 is CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) over type + payload,
 * little-endian like every other integer. Commands from the host carry a
 * 16-bit sequence number right after the type; the MCU answers with ACK or NAK
 * (TX is answered by TX_DONE, HEARTBEAT is not answered).
 *
 * Keep in sync with unoq/canlinkd/canlink_proto.py.
 */

#ifndef CANLINK_PROTO_H_
#define CANLINK_PROTO_H_

#define CANLINK_PROTO_VERSION 1

/* Largest decoded packet (type + payload + crc). */
#define CANLINK_MAX_PACKET 512

/* MCU -> host */
#define MSG_HELLO    0x01 /* proto:u8 fw_major:u8 fw_minor:u8 fw_patch:u8 channels:u8 caps:u8 ts_hz:u32 */
#define MSG_RX_BATCH 0x02 /* count:u8, count x frame record (below) */
#define MSG_TX_DONE  0x03 /* seq:u16 ts:u32 result:u8 */
#define MSG_STATUS   0x04 /* see struct layout in canif.c: canif_status_payload() */
#define MSG_ACK      0x05 /* seq:u16 */
#define MSG_NAK      0x06 /* seq:u16 error:u8 */

/* host -> MCU, all start with seq:u16 */
#define CMD_HELLO       0x80 /* -> HELLO + ACK */
#define CMD_TX          0x81 /* ch:u8 id:u32 flags:u8 len:u8 data[len] -> TX_DONE */
#define CMD_CONFIG      0x82 /* ch:u8 bitrate:u32 sample_point:u16 (permille, 0 = default) mode:u8 */
#define CMD_FILTERS     0x83 /* ch:u8 count:u8, count x { id:u32 mask:u32 }; count 0 = accept all */
#define CMD_START       0x84 /* ch:u8 */
#define CMD_STOP        0x85 /* ch:u8 */
#define CMD_BUS_SELECT  0x86 /* bus:u8 (0 = HS, 1 = MS); not supported yet */
#define CMD_HEARTBEAT   0x87 /* (no payload, no answer) */
#define CMD_TEST_GEN    0x88 /* rate:u32 (frames/s, 0 = stop) count:u32 (0 = endless) len:u8 */
#define CMD_RESET_STATS 0x89 /* (no payload) */

/*
 * Frame record in RX_BATCH: ts_us:u32 id:u32 ch:u8 flags:u8 len:u8 data[len]
 * id bit 31 = extended (29-bit) ID, bit 30 = remote frame: the same bits as
 * struct can_frame's can_id in Linux SocketCAN.
 */
#define CANLINK_ID_EFF   0x80000000u
#define CANLINK_ID_RTR   0x40000000u
#define CANLINK_ID_MASK  0x1FFFFFFFu
#define CANLINK_FRAME_HDR 11

/* Frame flags: reserved for CAN FD (FDF/BRS/ESI), always 0 for now. */

/* HELLO caps */
#define CAP_TEST_GEN 0x01

/* Controller modes (CONFIG, STATUS) */
#define MODE_NORMAL      0
#define MODE_LISTEN_ONLY 1
#define MODE_LOOPBACK    2

/* Bus states (STATUS); same order as Zephyr's enum can_state */
#define STATE_ERROR_ACTIVE  0
#define STATE_ERROR_WARNING 1
#define STATE_ERROR_PASSIVE 2
#define STATE_BUS_OFF       3
#define STATE_STOPPED       4

/* STATUS flags */
#define STATUS_STARTED   0x01
#define STATUS_HOST_LOST 0x02 /* watchdog forced listen-only since the last CONFIG */
#define STATUS_TX_GUARD  0x04 /* bus errors in normal mode forced listen-only since the last CONFIG */

/* TX_DONE result */
#define TX_OK          0
#define TX_ERROR       1 /* error reported by the controller */
#define TX_QUEUE_FULL  2
#define TX_NOT_STARTED 3 /* stopped, or in listen-only mode */
#define TX_BUS_OFF     4
#define TX_ABORTED     5 /* aborted by a stop (host watchdog, CONFIG) */
#define TX_BAD_FRAME   6

/* NAK error */
#define ERR_UNKNOWN_CMD 1
#define ERR_BAD_LENGTH  2
#define ERR_BAD_CHANNEL 3
#define ERR_BAD_VALUE   4
#define ERR_UNSUPPORTED 5
#define ERR_DRIVER      6

#endif /* CANLINK_PROTO_H_ */
