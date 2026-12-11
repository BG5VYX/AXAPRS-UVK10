"""Full read-only backup of the UV-K10 Pro CPS address space (0xD7000 = 880,640 B).

Reads 128-byte blocks (device maximum), 3 retries per block, then verifies by
re-reading a random sample of 32 blocks and comparing.

usage: python backup_eeprom.py [COMx] [out.bin] [size_hex]
"""
import hashlib
import os
import random
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k10serial as k

BLOCK = 128


def backup(port, size, out):
    dev = k.K10(port)
    buf = bytearray()
    fails = []
    t0 = time.time()
    try:
        for addr in range(0, size, BLOCK):
            d = None
            for attempt in range(3):
                d = dev.read_mem(addr, BLOCK, 1500)
                if d and len(d) == BLOCK:
                    break
                time.sleep(0.05)
            if not d or len(d) != BLOCK:
                fails.append(addr)
                d = b'\x00' * BLOCK
            buf += d
            if addr % (BLOCK * 256) == 0:
                pct = addr * 100 // size
                sys.stdout.write('\r  %5.1f%%  %#08x  %.0fs' % (pct, addr, time.time() - t0))
                sys.stdout.flush()
        # verify a random sample
        bad = []
        for _ in range(32):
            a = random.randrange(0, size - BLOCK) & ~(BLOCK - 1)
            d = dev.read_mem(a, BLOCK, 1500)
            if d != bytes(buf[a:a + BLOCK]):
                bad.append(a)
    finally:
        dev.close()
    data = bytes(buf)
    open(out, 'wb').write(data)
    print('\n  written %s  %d bytes  %.1fs' % (out, len(data), time.time() - t0))
    print('  sha256  %s' % hashlib.sha256(data).hexdigest())
    print('  block failures %d %s' % (len(fails), fails[:8]))
    print('  verify mismatches %d %s' % (len(bad), bad[:8]))
    return data


if __name__ == '__main__':
    port = sys.argv[1] if len(sys.argv) > 1 else 'COM7'
    size = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0xD7000
    out = sys.argv[2] if len(sys.argv) > 2 else 'eeprom_backup_%s.bin' % time.strftime('%Y%m%d_%H%M%S')
    backup(port, size, out)
