"""Minimaler IPP/1.1–2.0-Codec (RFC 8010) – genug für einen IPP-Everywhere-Drucker."""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

# Gruppen-Tags
OPERATION, JOB, END, PRINTER, UNSUPPORTED = 0x01, 0x02, 0x03, 0x04, 0x05
# Wert-Tags
UNKNOWN, NO_VALUE = 0x12, 0x13
INTEGER, BOOLEAN, ENUM = 0x21, 0x22, 0x23
OCTET, DATETIME, RESOLUTION, RANGE = 0x30, 0x31, 0x32, 0x33
BEGIN_COLL, END_COLL, MEMBER = 0x34, 0x37, 0x4A
TEXT, NAME, KEYWORD, URI, URISCHEME, CHARSET, LANG, MIME = 0x41, 0x42, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49
TEXTLANG, NAMELANG = 0x35, 0x36

# Operationen
PRINT_JOB, VALIDATE_JOB, CREATE_JOB, SEND_DOCUMENT = 0x02, 0x04, 0x05, 0x06
CANCEL_JOB, GET_JOB_ATTRIBUTES, GET_JOBS, GET_PRINTER_ATTRIBUTES = 0x08, 0x09, 0x0A, 0x0B
CANCEL_MY_JOBS, CLOSE_JOB, IDENTIFY_PRINTER = 0x39, 0x3B, 0x3C

# Status
OK, OK_IGNORED = 0x0000, 0x0001
BAD_REQUEST, NOT_FOUND, NOT_POSSIBLE = 0x0400, 0x0406, 0x0404
FORMAT_UNSUPPORTED, OP_UNSUPPORTED, INTERNAL = 0x040A, 0x0501, 0x0500

STRING_TAGS = {TEXT, NAME, KEYWORD, URI, URISCHEME, CHARSET, LANG, MIME, OCTET, TEXTLANG, NAMELANG}


@dataclass
class Attr:
    tag: int
    name: str
    values: list = field(default_factory=list)  # Collections: list[list[Attr]]


@dataclass
class Message:
    version: tuple[int, int]
    code: int  # operation-id bzw. status-code
    request_id: int
    groups: list[tuple[int, list[Attr]]]
    data: bytes = b""

    def group(self, tag: int) -> dict[str, Attr]:
        out = {}
        for t, attrs in self.groups:
            if t == tag:
                out.update({a.name: a for a in attrs})
        return out

    def op(self, name: str, default=None):
        a = self.group(OPERATION).get(name)
        return a.values[0] if a and a.values else default


# ---------------------------------------------------------------- Dekodierung
def _decode_value(tag: int, raw: bytes):
    if tag in (INTEGER, ENUM):
        return struct.unpack(">i", raw)[0]
    if tag == BOOLEAN:
        return raw != b"\x00"
    if tag == RANGE:
        return struct.unpack(">ii", raw)
    if tag == RESOLUTION:
        return struct.unpack(">iib", raw)
    if tag in STRING_TAGS:
        if tag in (TEXTLANG, NAMELANG):
            n = struct.unpack(">H", raw[:2])[0]
            m = struct.unpack(">H", raw[2 + n:4 + n])[0]
            raw = raw[4 + n:4 + n + m]
        return raw.decode("utf-8", "replace") if tag != OCTET else raw
    return raw


def _read(buf: bytes, pos: int):
    tag = buf[pos]
    nlen = struct.unpack(">H", buf[pos + 1:pos + 3])[0]
    name = buf[pos + 3:pos + 3 + nlen].decode("utf-8", "replace")
    pos += 3 + nlen
    vlen = struct.unpack(">H", buf[pos:pos + 2])[0]
    raw = buf[pos + 2:pos + 2 + vlen]
    return tag, name, raw, pos + 2 + vlen


def _read_collection(buf: bytes, pos: int):
    members: list[Attr] = []
    current = None
    while True:
        tag, _name, raw, pos = _read(buf, pos)
        if tag == END_COLL:
            return members, pos
        if tag == MEMBER:
            current = Attr(0, raw.decode("utf-8", "replace"))
            members.append(current)
            continue
        if current is None:
            raise ValueError("Collection ohne memberAttrName")
        if tag == BEGIN_COLL:
            value, pos = _read_collection(buf, pos)
        else:
            value = _decode_value(tag, raw)
        current.tag = tag
        current.values.append(value)


def decode(buf: bytes) -> Message:
    if len(buf) < 9:
        raise ValueError("IPP-Nachricht zu kurz")
    version = (buf[0], buf[1])
    code, req_id = struct.unpack(">Hi", buf[2:8])
    pos, groups, attr = 8, [], None
    while pos < len(buf):
        tag = buf[pos]
        if tag <= 0x0F:  # Gruppen-Begrenzer
            pos += 1
            if tag == END:
                return Message(version, code, req_id, groups, buf[pos:])
            groups.append((tag, []))
            attr = None
            continue
        tag, name, raw, pos = _read(buf, pos)
        value = None
        if tag == BEGIN_COLL:
            value, pos = _read_collection(buf, pos)
        else:
            value = _decode_value(tag, raw)
        if name:
            attr = Attr(tag, name, [value])
            groups[-1][1].append(attr)
        elif attr is not None:
            attr.values.append(value)
    raise ValueError("end-of-attributes-tag fehlt")


# ---------------------------------------------------------------- Kodierung
def _encode_value(tag: int, v) -> bytes:
    if tag in (INTEGER, ENUM):
        return struct.pack(">i", v)
    if tag == BOOLEAN:
        return b"\x01" if v else b"\x00"
    if tag == RANGE:
        return struct.pack(">ii", *v)
    if tag == RESOLUTION:
        return struct.pack(">iib", *v)
    if tag == DATETIME:
        return v
    if tag in (NO_VALUE, UNKNOWN):
        return b""
    return v if isinstance(v, bytes) else str(v).encode("utf-8")


def _encode_attr(a: Attr, out: bytearray, as_member: bool = False) -> None:
    for i, v in enumerate(a.values or [None]):
        name = b"" if (i or as_member) else a.name.encode()
        if a.tag == BEGIN_COLL:
            out += struct.pack(">BH", BEGIN_COLL, len(name)) + name + b"\x00\x00"
            for m in v:
                mn = m.name.encode()
                out += struct.pack(">BHH", MEMBER, 0, len(mn)) + mn
                _encode_attr(m, out, as_member=True)
            out += struct.pack(">BHH", END_COLL, 0, 0)
        else:
            raw = _encode_value(a.tag, v) if v is not None else b""
            out += struct.pack(">BH", a.tag, len(name)) + name + struct.pack(">H", len(raw)) + raw


def encode(msg: Message) -> bytes:
    out = bytearray(struct.pack(">BBHi", *msg.version, msg.code, msg.request_id))
    for tag, attrs in msg.groups:
        out.append(tag)
        for a in attrs:
            _encode_attr(a, out)
    out.append(END)
    return bytes(out) + msg.data


def coll(**members) -> list[Attr]:
    """Hilfsfunktion: coll(x_dimension=(INTEGER, 21000)) → Collection-Wert."""
    return [Attr(t, k.replace("_", "-"), v if isinstance(v, list) else [v]) for k, (t, v) in members.items()]
