"""Minimal Win32 serial client for the Quansheng UV-K10 Pro (CPS protocol).

Read-only helpers (ReadMem).  No pyserial needed: uses ctypes + kernel32.

Frame (verified against CPS IL):
    0xAB 0xCD | len u16le | payload ^MASK16 | crc ^MASK16 | 0xDC 0xBA
    crc = CRC-16/X-25 (poly 0x8408 reflected, init 0xFFFF, xorout 0xFFFF)
          computed over the *plain* payload
"""
import ctypes
import ctypes.wintypes as wt
import struct
import time

MASK16 = bytes.fromhex('166c14e62e910d402135d5401303e980')
MAGIC = 0x1234

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3
INVALID_HANDLE_VALUE = wt.HANDLE(-1).value
PURGE_RXCLEAR = 0x0008
PURGE_TXCLEAR = 0x0004

k32 = ctypes.WinDLL('kernel32', use_last_error=True)


class DCB(ctypes.Structure):
    _fields_ = [('DCBlength', wt.DWORD), ('BaudRate', wt.DWORD), ('flags', wt.DWORD),
                ('wReserved', wt.WORD), ('XonLim', wt.WORD), ('XoffLim', wt.WORD),
                ('ByteSize', ctypes.c_ubyte), ('Parity', ctypes.c_ubyte),
                ('StopBits', ctypes.c_ubyte), ('XonChar', ctypes.c_char),
                ('XoffChar', ctypes.c_char), ('ErrorChar', ctypes.c_char),
                ('EofChar', ctypes.c_char), ('EvtChar', ctypes.c_char),
                ('wReserved1', wt.WORD)]


class COMMTIMEOUTS(ctypes.Structure):
    _fields_ = [('ReadIntervalTimeout', wt.DWORD), ('ReadTotalTimeoutMultiplier', wt.DWORD),
                ('ReadTotalTimeoutConstant', wt.DWORD), ('WriteTotalTimeoutMultiplier', wt.DWORD),
                ('WriteTotalTimeoutConstant', wt.DWORD)]


def crc_x25(data, crc=0xFFFF):
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return (~crc) & 0xFFFF


def build(payload):
    body = bytes(c ^ MASK16[i % 16] for i, c in enumerate(payload + struct.pack('<H', crc_x25(payload))))
    return b'\xab\xcd' + struct.pack('<H', len(payload)) + body + b'\xdc\xba'


LAST_CRC_ZERO = [False]


def parse(frame):
    """-> payload (plain) or None."""
    if len(frame) < 8 or frame[0] != 0xAB or frame[1] != 0xCD:
        return None
    if frame[-2] != 0xDC or frame[-1] != 0xBA:
        return None
    n = struct.unpack_from('<H', frame, 2)[0]
    if len(frame) != n + 8:
        return None
    body = frame[4:4 + n + 2]
    plain = bytes(c ^ MASK16[i % 16] for i, c in enumerate(body))
    payload, crc = plain[:n], struct.unpack('<H', plain[n:n + 2])[0]
    if crc_x25(payload) != crc and crc != 0xFFFF:
        return None
    LAST_CRC_ZERO[0] = (crc == 0xFFFF)
    return payload


class K10:
    def __init__(self, port, baud=38400):
        self.h = k32.CreateFileW('\\\\.\\%s' % port, GENERIC_READ | GENERIC_WRITE, 0, None,
                                 OPEN_EXISTING, 0, None)
        if self.h == INVALID_HANDLE_VALUE or not self.h:
            raise OSError('CreateFile(%s) failed: %d' % (port, ctypes.get_last_error()))
        dcb = DCB()
        dcb.DCBlength = ctypes.sizeof(DCB)
        dcb.BaudRate = baud
        dcb.flags = 1                              # fBinary; DTR/RTS disabled like CPS (RtsEnable=false)
        dcb.ByteSize = 8
        dcb.Parity = 0
        dcb.StopBits = 0
        if not k32.SetCommState(self.h, ctypes.byref(dcb)):
            raise OSError('SetCommState failed: %d' % ctypes.get_last_error())
        # ReadIntervalTimeout=MAXDWORD -> ReadFile returns immediately with whatever is queued
        to = COMMTIMEOUTS(0xFFFFFFFF, 0, 0, 0, 1000)
        k32.SetCommTimeouts(self.h, ctypes.byref(to))
        self.port = port

    def close(self):
        if self.h:
            k32.CloseHandle(self.h)
            self.h = None

    def purge(self):
        k32.PurgeComm(self.h, PURGE_RXCLEAR | PURGE_TXCLEAR)

    def write(self, data):
        n = wt.DWORD(0)
        k32.WriteFile(self.h, data, len(data), ctypes.byref(n), None)
        return n.value

    def read_frame(self, timeout_ms=2000, maxlen=2048):
        buf = bytearray()
        chunk = ctypes.create_string_buffer(512)
        got = wt.DWORD(0)
        t0 = time.time()
        while (time.time() - t0) * 1000 < timeout_ms:
            if not k32.ReadFile(self.h, chunk, 512, ctypes.byref(got), None):
                break
            if got.value:
                buf += chunk.raw[:got.value]
                if len(buf) >= 4:
                    n = struct.unpack_from('<H', bytes(buf), 2)[0]
                    if len(buf) >= n + 8:
                        return bytes(buf[:n + 8])
            elif buf:
                break
            else:
                time.sleep(0.001)
        return bytes(buf) if buf else None

    # ---- protocol helpers -------------------------------------------------
    def xfer(self, payload, timeout_ms=2000, retries=2):
        for _ in range(retries + 1):
            self.purge()
            self.write(build(payload))
            raw = self.read_frame(timeout_ms)
            p = parse(raw) if raw else None
            if p:
                return p
        return None

    def read_mem(self, addr, length, timeout_ms=2000):
        """Read `length` bytes at CPS address `addr`.

        Request payload (16 B, empirically verified on 8.01.47):
            u16 msgType=0x2C3 | u16 msgLen=12 | u32 addr | u16 len | u16 pad | u32 magic
        Reply payload: 12-byte header (u16 0x2C4 | u16 msgLen | u32 addr | u16 len | u16 pad)
                       followed by the data.  The device leaves the frame CRC at 0xFFFF.
        """
        req = struct.pack('<HHI', 0x2C3, 12, addr) + struct.pack('<H', length) + b'\0\0' + struct.pack('<I', MAGIC)
        p = self.xfer(req, timeout_ms)
        if not p or len(p) < 12:
            return None
        if struct.unpack_from('<H', p, 0)[0] != 0x2C4:
            return None
        return p[12:12 + length]


if __name__ == '__main__':
    # CLI:  python k10serial.py <COM7> <addr-hex> <len>
    import sys
    port = sys.argv[1] if len(sys.argv) > 1 else 'COM7'
    addr = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0
    ln = int(sys.argv[3], 0) if len(sys.argv) > 3 else 16
    dev = K10(port)
    try:
        data = dev.read_mem(addr, ln)
    finally:
        dev.close()
    if not data:
        raise SystemExit('read failed (no reply)')
    for i in range(0, len(data), 16):
        chunk = data[i:i + 16]
        print('%08X  %-48s  %s' % (addr + i, chunk.hex(' '),
                                   ''.join(chr(c) if 32 <= c < 127 else '.' for c in chunk)))
