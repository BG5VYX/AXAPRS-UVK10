"""UV-K10 Pro firmware image helpers.

Usage:
  python fw.py unpack  <pkg.bin> [out_image.bin]
  python fw.py pack    <image.bin> <version> [out_pkg.bin]
  python fw.py info    <pkg.bin>
  python fw.py strings <image.bin>
"""
import sys, struct

# 128-byte XOR mask extracted from CPS K7.wfm_progress::ContentNorOr
# (static array field 0x04000911, RVA 0x7E7E8 in "UV-K10 Pro.exe" 8.01.47)
MASK = bytes.fromhex(
    "4722c0525d574894b16060db6fe34c7cd84ad68b30ec25e04cd9007fbfe35405"
    "e93a976bb06e0cfbb11ae2c9c15647e9baf142b6675f0f96f7c93c841b26e14e"
    "3b6f66e6a06ab0bfc6a5703aba189e271a535b71b1941e18f2d6810222fd5a28"
    "91dbba5d64c6fe86839c501c730311d6af30f42c77b27dbb3f29285722d6928b")

VER_POS = 0x2000      # CPS wfm_firmware::VER_POSITION
VER_LEN = 16          # CPS wfm_firmware::VER_STRING_LEN


def xor(data):
    return bytes(c ^ MASK[i % 128] for i, c in enumerate(data))


def crc16_xmodem(data, crc=0):
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def unpack(raw):
    """Return (image, version). Mirrors PareUpdataFile1()."""
    body, tail = raw[:-2], raw[-2:]
    if crc16_xmodem(body) != struct.unpack('<H', tail)[0]:
        raise ValueError('package CRC16 mismatch')
    buf = xor(raw)                                    # ContentNorOr(ref buf)
    ver = buf[VER_POS:VER_POS + VER_LEN].split(b'\0')[0].decode('ascii')
    image = buf[:VER_POS] + buf[VER_POS + VER_LEN:len(raw) - 2]
    return image, ver


def pack(image, version):
    """Inverse of unpack(). CRC16 is computed over the *scrambled* bytes,
    exactly like PareUpdataFile1()."""
    ver = version.encode('ascii').ljust(VER_LEN, b'\0')
    body = image[:VER_POS] + ver + image[VER_POS:]
    raw = xor(body)
    raw += struct.pack('<H', crc16_xmodem(raw))
    return raw


def main():
    cmd = sys.argv[1]
    if cmd == 'unpack':
        raw = open(sys.argv[2], 'rb').read()
        img, ver = unpack(raw)
        out = sys.argv[3] if len(sys.argv) > 3 else 'image.bin'
        open(out, 'wb').write(img)
        print('version %s  image %d bytes -> %s' % (ver, len(img), out))
    elif cmd == 'pack':
        img = open(sys.argv[2], 'rb').read()
        pkg = pack(img, sys.argv[3])
        out = sys.argv[4] if len(sys.argv) > 4 else 'package.bin'
        open(out, 'wb').write(pkg)
        print('package %d bytes -> %s' % (len(pkg), out))
    elif cmd == 'info':
        raw = open(sys.argv[2], 'rb').read()
        img, ver = unpack(raw)
        print('package  %d bytes (0x%X)' % (len(raw), len(raw)))
        print('version  %s' % ver)
        print('image    %d bytes (0x%X)' % (len(img), len(img)))
        print('load at  0x%08X .. 0x%08X' % (0x08002000, 0x08002000 + len(img)))
        print('SP      0x%08X' % struct.unpack_from('<I', img, 0)[0])
        print('reset   0x%08X' % struct.unpack_from('<I', img, 4)[0])
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
