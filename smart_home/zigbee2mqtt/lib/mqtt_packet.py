import asyncio
import struct

CONNECT, CONNACK, PUBLISH, SUBSCRIBE, SUBACK, PINGREQ, PINGRESP, DISCONNECT = 1, 2, 3, 8, 9, 12, 13, 14


class MqttPacket:
    """MQTT 3.1.1 packets as bytes, the few a client needs: connect, publish (QoS 0), subscribe, ping,
    disconnect, and reading one packet. Own code because a plugin can't bring a library with it."""

    @staticmethod
    def text(value: str) -> bytes:
        data = value.encode("utf-8")
        return struct.pack("!H", len(data)) + data

    @staticmethod
    def whole(kind: int, flags: int, body: bytes) -> bytes:
        size, length = len(body), bytearray()
        while True:
            byte, size = size % 128, size // 128
            length.append(byte | (0x80 if size else 0))
            if not size:
                break
        return bytes([kind << 4 | flags]) + bytes(length) + body

    @classmethod
    def connect(cls, client_id: str, username: str = "", password: str = "", keepalive: int = 30) -> bytes:
        flags = 0x02 | (0x80 if username else 0) | (0x40 if username and password else 0)
        body = cls.text("MQTT") + bytes([4, flags]) + struct.pack("!H", keepalive) + cls.text(client_id)
        if username:
            body += cls.text(username)
            if password:
                body += cls.text(password)
        return cls.whole(CONNECT, 0, body)

    @classmethod
    def publish(cls, topic: str, payload: bytes, retain: bool = False) -> bytes:
        return cls.whole(PUBLISH, 1 if retain else 0, cls.text(topic) + payload)

    @classmethod
    def subscribe(cls, packet_id: int, topics: tuple[str, ...]) -> bytes:
        body = struct.pack("!H", packet_id) + b"".join(cls.text(topic) + b"\x00" for topic in topics)
        return cls.whole(SUBSCRIBE, 2, body)

    @classmethod
    def ping(cls) -> bytes:
        return cls.whole(PINGREQ, 0, b"")

    @classmethod
    def disconnect(cls) -> bytes:
        return cls.whole(DISCONNECT, 0, b"")

    @staticmethod
    async def read(reader: asyncio.StreamReader) -> tuple[int, int, bytes]:
        """One packet: (kind, flags, body). IncompleteReadError when the other side closed."""
        first = (await reader.readexactly(1))[0]
        size, shift = 0, 0
        while True:
            byte = (await reader.readexactly(1))[0]
            size += (byte & 0x7F) << shift
            if not byte & 0x80:
                break
            shift += 7
            if shift > 21:
                raise ValueError("a broken MQTT packet length")
        return first >> 4, first & 0x0F, await reader.readexactly(size) if size else b""

    @staticmethod
    def published(flags: int, body: bytes) -> tuple[str, bytes]:
        """A PUBLISH packet's topic and payload."""
        length = struct.unpack("!H", body[:2])[0]
        topic = body[2:2 + length].decode("utf-8", "replace")
        start = 2 + length + (2 if (flags >> 1) & 0x03 else 0)  # QoS 1 and 2 carry a packet id
        return topic, body[start:]
