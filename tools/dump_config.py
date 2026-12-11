"""Decode / annotate a UV-K10 Pro CPS address-space image (0xD7000).

usage: python dump_config.py <image.bin> [--channels N]
"""
import struct
import sys

CH_ADDR, CH_SIZE, CH_N = 0x00000, 0x40, 999
VFO_ADDR, VFO_N = 0x10000, 14
FLAG_ADDR, FLAG_N = 0x11000, 999
FMH_ADDR = 0x12000
FMP_ADDR, FMP_SIZE, FMP_N = 0x12100, 0x200, 3
SW_ADDR = 0x12700
GEN_ADDR, GEN_SIZE = 0x13000, 296
GEN2_ADDR, GEN2_SIZE = 0x14000, 112
IDX_ADDR, IDX_SIZE = 0x15000, 16
SCAN_ADDR, SCAN_SIZE, SCAN_N = 0x16000, 0x80, 32
PWD_ADDR = 0x17000
CPW_ADDR = 0x18000
HIDE_ADDR, HIDE_SIZE = 0x19000, 168
DTMF_ADDR, DTMF_N = 0x1A000, 16
T5_ADDR, T5_N = 0x1A800, 16
UHP_ADDR = 0x1B000
LOCK_ADDR, LOCK_SIZE, LOCK_N = 0x1C000, 0x110, 8
APRS_ADDR = 0x1E000
SMS_ADDR, SMS_N = 0x2E000, 64
PIC_ADDR = 0x45000
RES_ADDR = 0x50000

QT_RX = ['无', 'CTCSS', 'DCS', 'DCS?']


def gb(b):
    return b.split(b'\x00')[0].decode('gb2312', 'replace')


def u16(b, o):
    return struct.unpack_from('<H', b, o)[0]


def u32(b, o):
    return struct.unpack_from('<I', b, o)[0]


def main():
    img = open(sys.argv[1], 'rb').read()
    print('image %d bytes (0x%X)\n' % (len(img), len(img)))

    # ---- channels -------------------------------------------------------
    used = [i for i in range(CH_N) if u32(img, CH_ADDR + i * CH_SIZE) not in (0, 0xFFFFFFFF)]
    print('== channels: %d used of %d ==' % (len(used), CH_N))
    for i in used[:12]:
        o = CH_ADDR + i * CH_SIZE
        rx = u32(img, o); tx = rx
        d = img[o + 0x0C]
        diff = u32(img, o + 0x04)
        tx = rx + diff if d == 1 else (rx - diff if d == 2 else rx)
        name = gb(img[o + 0x18:o + 0x28])
        print('  CH%03d rx=%.5f tx=%.5f name=%-10s power=%d bw=%d scan=%d qt=%d/%d sq=%d' % (
            i + 1, rx / 1e5, tx / 1e5, name, img[o + 0x10], img[o + 0x0D],
            img[o + 0x16], img[o + 0x0A], img[o + 0x0B], img[o + 0x17]))
    if len(used) > 12:
        print('  ...')

    # ---- flags ----------------------------------------------------------
    fl = img[FLAG_ADDR:FLAG_ADDR + FLAG_N + 7]
    on = [i for i, v in enumerate(fl[:FLAG_N]) if v < 7]
    print('\n== channel flags @0x11000: %d enabled, values %s ==' % (
        len(on), sorted(set(fl[:FLAG_N]))[:8]))
    print('   vfo flags(7) @0x113E7:', fl[FLAG_N:FLAG_N + 7].hex())

    # ---- FM -------------------------------------------------------------
    print('\n== FM ==')
    print('  0x12000 demod mode byte: %d   head 32B: %s' % (img[FMH_ADDR], img[FMH_ADDR:FMH_ADDR + 32].hex()))
    for i in range(FMP_N):
        o = FMP_ADDR + i * FMP_SIZE
        print('  preset%d @%#x first 32B: %s' % (i, o, img[o:o + 32].hex()))
    print('  SW table @0x12700 first 48B: %s' % img[SW_ADDR:SW_ADDR + 48].hex())

    # ---- misc blocks ----------------------------------------------------
    print('\n== indexes / misc ==')
    print('  0x15000 (16B): %s' % img[IDX_ADDR:IDX_ADDR + 16].hex())
    print('    as u16[]: %s' % [u16(img, IDX_ADDR + 2 * i) for i in range(8)])
    print('  0x17000 pwd: %s  u32=%d' % (img[PWD_ADDR:PWD_ADDR + 6].hex(), u32(img, PWD_ADDR)))
    print('  0x18000 cps pwd: %s' % img[CPW_ADDR:CPW_ADDR + 16].hex())
    print('  0x1B000 ultra-high-power: %s' % img[UHP_ADDR:UHP_ADDR + 8].hex())
    print('  0x13000 gen1 %d B, nonzero=%d' % (GEN_SIZE, sum(1 for x in img[GEN_ADDR:GEN_ADDR + GEN_SIZE] if x)))
    print('  0x14000 gen2 %d B: %s' % (GEN2_SIZE, img[GEN2_ADDR:GEN2_ADDR + 32].hex()))
    print('  0x19000 hide %d B: %s' % (HIDE_SIZE, img[HIDE_ADDR:HIDE_ADDR + 32].hex()))

    # ---- contacts -------------------------------------------------------
    print('\n== contacts ==')
    for base, n, tag in ((DTMF_ADDR, DTMF_N, 'DTMF'), (T5_ADDR, T5_N, '5TONE')):
        cnt = 0
        for i in range(n):
            o = base + i * 24
            if img[o:o + 24] != b'\xff' * 24 and img[o:o + 24] != b'\x00' * 24:
                cnt += 1
        print('  %s: %d non-empty of %d, rec0=%s name=%r' % (
            tag, cnt, n, img[base:base + 24].hex(), gb(img[base:base + 16])))

    # ---- lock freq ------------------------------------------------------
    print('\n== lock freq @0x1C000 (8 x 0x110) ==')
    for i in range(LOCK_N):
        o = LOCK_ADDR + i * LOCK_SIZE
        mag = u32(img, o)
        print('  slot%d magic=%#010x %s  head=%s' % (i, mag, 'OK' if mag == 0x5A5A9876 else 'empty/other', img[o:o + 16].hex()))

    # ---- APRS -----------------------------------------------------------
    print('\n== APRS @0x1E000 (256B) ==')
    print('  head64: %s' % img[APRS_ADDR:APRS_ADDR + 64].hex())
    print('  sms @0x2E000:')
    for i in range(SMS_N):
        o = SMS_ADDR + i * 256
        blob = img[o:o + 256]
        if blob != b'\xff' * 256:
            print('    [%02d] @%#x %r' % (i, o, gb(blob)[:40]))
            if i > 3:
                break

    # ---- picture --------------------------------------------------------
    print('\n== boot picture @0x45000 ==')
    print('  head16: %s' % img[PIC_ADDR:PIC_ADDR + 16].hex())
    print('  magic  %#010x  len %d' % (u32(img, PIC_ADDR), u32(img, PIC_ADDR + 4)))

    # ---- resources ------------------------------------------------------
    res = img[RES_ADDR:]
    nz = sum(1 for x in res if x != 0xFF)
    print('\n== resources @0x50000: %d bytes, non-FF %d (%.1f%%) ==' % (len(res), nz, 100.0 * nz / len(res)))


if __name__ == '__main__':
    main()
