"""Command line flasher for the UV-K10 Pro bootloader (hold PTT at power-on).

Protocol (reverse engineered from CPS 8.01.47 + verified on 8.01.50 hardware):
  handshake : 0x2D8  payload = u16 type | u16 24 | char version[16]
  block     : 0x2C1  payload = u16 type | u16 272 | u32 seq | u16 index |
                               u16 total | u16 count | u16 reserved | data[count]

IMPORTANT: the bootloader parses a *16-byte* block header even though the
managed CPS K7 structure exposes only 14 named bytes. The final u16 is padding.
The earlier experimental flasher omitted it; the Bootloader consequently wrote
each block beginning at image byte +2. The SWD dump proves this exact shift.
  ack       : 0x2C2  payload[10] == 0  -> success
All payloads are XOR-masked and CRC'd by k10serial.build().

usage:
  python k10flash.py <COM7> <package.bin> [--version 8.01.50] [--dry]
"""
import struct
import sys
import time
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k10serial as k
import fw

BLOCK = 256


def flash(port, image, version, dry=False, ack_timeout=3000, block_delay=0.12):
    dev = k.K10(port)
    try:
        # 1) 确认在 bootloader
        print('等待 Bootloader 广播 0x2C0 ...')
        got = None
        t0 = time.time()
        while time.time() - t0 < 20:
            raw = dev.read_frame(300)
            p = k.parse(raw) if raw else None
            if p and struct.unpack_from('<H', p, 0)[0] == 0x2C0:
                got = p
                break
        if got is None:
            raise SystemExit('未收到 0x2C0：设备不在升级模式？')
        print('  Bootloader 版本: %r' % got[20:36].split(b'\x00')[0].decode('ascii', 'replace'))

        blocks = (len(image) + BLOCK - 1) // BLOCK
        data = image + b'\x00' * (blocks * BLOCK - len(image))
        seq = int.from_bytes(os.urandom(4), 'little') & 0x7FFFFFFF or 1
        print('  镜像 %d B -> %d 块, seq=%d' % (len(image), blocks, seq))
        if dry:
            print('  --dry 模式：不写入')
            return

        # 2) 握手
        hs = struct.pack('<HH', 0x2D8, 24) + version.encode('ascii').ljust(16, b'\x00')
        dev.purge()
        dev.write(k.build(hs))
        print('  握手已发送 (version=%s)' % version)
        time.sleep(0.3)

        # 3) 分块
        t0 = time.time()
        for i in range(blocks):
            # The reserved u16 is mandatory. It is padding in the old CPS struct;
            # omit it and the bootloader treats the first two image bytes as padding.
            payload = (struct.pack('<HHIHHHH', 0x2C1, 272, seq, i, blocks, BLOCK, 0)
                       + data[i * BLOCK:(i + 1) * BLOCK])
            ok = False
            for attempt in range(6):
                ack = dev.xfer(payload, ack_timeout, retries=0)
                if ack and struct.unpack_from('<H', ack, 0)[0] == 0x2C2 and len(ack) > 10 and ack[10] == 0:
                    ok = True
                    break
                time.sleep(0.2)
            if not ok:
                raise SystemExit('\n块 %d/%d 失败，已中止（设备仍可用 PTT 进升级模式重刷）' % (i + 1, blocks))
            # ACK comes before the internal erase/program operation has fully
            # settled. The official CPS is deliberately slow; maintain a safe
            # 120 ms inter-block gap (about one minute for this image).
            time.sleep(block_delay)
            if i % 16 == 0 or i == blocks - 1:
                pct = 100.0 * (i + 1) / blocks
                sys.stdout.write('\r  %5.1f%%  block %d/%d  %.0fs' % (pct, i + 1, blocks, time.time() - t0))
                sys.stdout.flush()
        print('\n  完成，用时 %.1fs' % (time.time() - t0))
        print('  现在请断电重启设备')
    finally:
        dev.close()


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else 'COM7'
    pkg = sys.argv[2]
    version = sys.argv[4] if len(sys.argv) > 4 and sys.argv[3] == '--version' else None
    dry = '--dry' in sys.argv
    raw = open(pkg, 'rb').read()
    image, ver = fw.unpack(raw)
    print('包 %s: version=%s image=%d B' % (pkg, ver, len(image)))
    flash(port, image, version or ver, dry=dry)


if __name__ == '__main__':
    main()
