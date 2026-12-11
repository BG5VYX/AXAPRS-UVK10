"""Minimal CMSIS-DAP / SWD client with zero third-party dependencies.

Uses Win32 HID API through ctypes. Enough to read/write target memory via
the AHB-AP, and to drive the PY32F0 flash controller registers.

usage:
    python dap.py list
    python dap.py id
    python dap.py read32 0x08000000 [count]
    python dap.py dump  0x08000000 0x20000 out.bin
"""
import ctypes
import ctypes.wintypes as wt
import sys
import time

# ---------------------------------------------------------------- Win32 setup
setupapi = ctypes.WinDLL('setupapi', use_last_error=True)
hid = ctypes.WinDLL('hid', use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

GUID_DEVINTERFACE_HID = ctypes.c_ubyte * 16
# {4D1E55B2-F16F-11CF-88CB-001111000030}
GUID_HID = (0xB2, 0x55, 0x1E, 0x4D, 0x6F, 0xF1, 0xCF, 0x11,
            0x88, 0xCB, 0x00, 0x11, 0x11, 0x00, 0x00, 0x30)
DIGCF_PRESENT = 0x02
DIGCF_DEVICEINTERFACE = 0x10


class GUID(ctypes.Structure):
    _fields_ = [('Data1', wt.DWORD), ('Data2', wt.WORD), ('Data3', wt.WORD),
                ('Data4', ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [('cbSize', wt.DWORD), ('InterfaceClassGuid', GUID),
                ('Flags', wt.DWORD), ('Reserved', ctypes.c_void_p)]


class SP_DEVICE_INTERFACE_DETAIL_DATA_W(ctypes.Structure):
    _fields_ = [('cbSize', wt.DWORD), ('DevicePath', ctypes.c_wchar * 1024)]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [('Size', wt.ULONG), ('VendorID', wt.USHORT),
                ('ProductID', wt.USHORT), ('VersionNumber', wt.USHORT)]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [('Usage', wt.USHORT), ('UsagePage', wt.USHORT),
                ('InputReportByteLength', wt.USHORT),
                ('OutputReportByteLength', wt.USHORT),
                ('FeatureReportByteLength', wt.USHORT),
                ('Reserved', wt.USHORT * 17),
                ('NumberLinkCollectionNodes', wt.USHORT),
                ('NumberInputButtonCaps', wt.USHORT),
                ('NumberInputValueCaps', wt.USHORT),
                ('NumberInputDataIndices', wt.USHORT),
                ('NumberOutputButtonCaps', wt.USHORT),
                ('NumberOutputValueCaps', wt.USHORT),
                ('NumberOutputDataIndices', wt.USHORT),
                ('NumberFeatureButtonCaps', wt.USHORT),
                ('NumberFeatureValueCaps', wt.USHORT),
                ('NumberFeatureDataIndices', wt.USHORT)]


INVALID_HANDLE = ctypes.c_void_p(-1).value


def _setup_prototypes():
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), ctypes.c_void_p,
                                              ctypes.c_void_p, wt.DWORD]
    setupapi.SetupDiEnumDeviceInterfaces.restype = wt.BOOL
    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(GUID), wt.DWORD,
        ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
    setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wt.BOOL
    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA), ctypes.c_void_p,
        wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p,
                                     wt.DWORD, wt.DWORD, ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.DWORD,
                                  ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
    kernel32.WriteFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.DWORD,
                                   ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
    hid.HidD_GetAttributes.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDD_ATTRIBUTES)]
    hid.HidD_GetPreparsedData.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
    hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
    hid.HidD_GetProductString.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, wt.ULONG]


_setup_prototypes()


def open_path(path, access=0xC0000000):
    h = kernel32.CreateFileW(path, access, 3, None, 3, 0, None)
    return h


def enumerate_hid():
    guid = GUID()
    ctypes.memmove(ctypes.byref(guid), bytes(GUID_HID), 16)
    hdev = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None,
                                         DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if not hdev or hdev == INVALID_HANDLE:
        raise OSError('SetupDiGetClassDevs failed: %d' % ctypes.get_last_error())
    out = []
    idx = 0
    while True:
        did = SP_DEVICE_INTERFACE_DATA()
        did.cbSize = ctypes.sizeof(did)
        ok = setupapi.SetupDiEnumDeviceInterfaces(hdev, None, ctypes.byref(guid),
                                                  idx, ctypes.byref(did))
        if not ok:
            break
        idx += 1
        need = wt.DWORD(0)
        setupapi.SetupDiGetDeviceInterfaceDetailW(
            hdev, ctypes.byref(did), None, 0, ctypes.byref(need), None)
        det = SP_DEVICE_INTERFACE_DETAIL_DATA_W()
        det.cbSize = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
        if not setupapi.SetupDiGetDeviceInterfaceDetailW(
                hdev, ctypes.byref(did), ctypes.byref(det), need,
                ctypes.byref(need), None):
            continue
        path = det.DevicePath
        h = open_path(path, 0)
        if not h or h == INVALID_HANDLE:
            continue
        attrs = HIDD_ATTRIBUTES()
        attrs.Size = ctypes.sizeof(attrs)
        vid = pid = None
        if hid.HidD_GetAttributes(h, ctypes.byref(attrs)):
            vid, pid = attrs.VendorID, attrs.ProductID
        pp = ctypes.c_void_p()
        caps = None
        if hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
            c = HIDP_CAPS()
            if hid.HidP_GetCaps(pp, ctypes.byref(c)):
                caps = c
            hid.HidD_FreePreparsedData(pp)
        name = ''
        buf = ctypes.create_unicode_buffer(256)
        if hid.HidD_GetProductString(h, buf, 256):
            name = buf.value
        kernel32.CloseHandle(h)
        out.append(dict(path=path, vid=vid, pid=pid, name=name, caps=caps))
    setupapi.SetupDiDestroyDeviceInfoList(hdev)
    return out


class DAP:
    # ---- command ids
    ID_DAP_INFO = 0x00
    ID_DAP_HOST_STATUS = 0x01
    ID_DAP_CONNECT = 0x02
    ID_DAP_DISCONNECT = 0x03
    ID_DAP_TRANSFER_CONFIGURE = 0x04
    ID_DAP_TRANSFER = 0x05
    ID_DAP_TRANSFER_BLOCK = 0x06
    ID_DAP_SWJ_PINS = 0x10
    ID_DAP_SWJ_CLOCK = 0x11
    ID_DAP_SWJ_SEQUENCE = 0x12
    ID_DAP_SWJ_IDLE = 0x13

    def __init__(self, path):
        self.h = open_path(path, 0xC0000000)
        if not self.h or self.h == INVALID_HANDLE:
            raise OSError('CreateFile failed: %d' % ctypes.get_last_error())
        pp = ctypes.c_void_p()
        hid.HidD_GetPreparsedData(self.h, ctypes.byref(pp))
        c = HIDP_CAPS()
        hid.HidP_GetCaps(pp, ctypes.byref(c))
        hid.HidD_FreePreparsedData(pp)
        self.in_len = max(c.InputReportByteLength, 64)
        self.out_len = max(c.OutputReportByteLength, 64)

    def close(self):
        kernel32.CloseHandle(self.h)

    def _cmd(self, data, timeout=2.0):
        buf = (ctypes.c_ubyte * self.out_len)()
        buf[0] = 0
        for i, b in enumerate(data):
            if i + 1 >= self.out_len:
                break
            buf[i + 1] = b
        n = wt.DWORD(0)
        if not kernel32.WriteFile(self.h, buf, self.out_len, ctypes.byref(n), None):
            raise OSError('WriteFile failed: %d' % ctypes.get_last_error())
        t0 = time.time()
        rbuf = (ctypes.c_ubyte * self.in_len)()
        while time.time() - t0 < timeout:
            got = wt.DWORD(0)
            if not kernel32.ReadFile(self.h, rbuf, self.in_len, ctypes.byref(got), None):
                raise OSError('ReadFile failed: %d' % ctypes.get_last_error())
            if got.value > 0:
                return bytes(bytearray(rbuf[:got.value]))
        raise TimeoutError('no response from probe')

    # ---- DAP layer
    def info(self, what):
        r = self._cmd([self.ID_DAP_INFO, what])
        return r[2:2 + r[1]].rstrip(b'\x00')

    def connect_swd(self):
        r = self._cmd([self.ID_DAP_CONNECT, 1])   # 1 = SWD
        return r[1]

    def disconnect(self):
        self._cmd([self.ID_DAP_DISCONNECT])

    def transfer_configure(self, idle=0, wait=200, match=0):
        self._cmd([self.ID_DAP_TRANSFER_CONFIGURE, idle,
                   wait & 0xFF, wait >> 8, match & 0xFF, match >> 8])

    def swj_clock(self, hz):
        self._cmd([self.ID_DAP_SWJ_CLOCK, hz & 0xFF, (hz >> 8) & 0xFF,
                   (hz >> 16) & 0xFF, (hz >> 24) & 0xFF])

    def swj_sequence(self, bits, value_bytes):
        self._cmd([self.ID_DAP_SWJ_SEQUENCE, bits] + list(value_bytes))

    def transfer(self, reqs):
        """reqs: list of (ap(bool), addr, rnw(bool), value_or_None)"""
        last = None
        for attempt in range(6):
            cmd = [self.ID_DAP_TRANSFER, 0, len(reqs) & 0xFF, len(reqs) >> 8]
            for ap, addr, rnw, val in reqs:
                b = (addr & 0x0C) | (0x01 if ap else 0) | (0x02 if rnw else 0)
                cmd.append(b)
                if not rnw:
                    cmd += [(val >> 0) & 0xFF, (val >> 8) & 0xFF,
                            (val >> 16) & 0xFF, (val >> 24) & 0xFF]
            r = self._cmd(cmd)
            count, status = r[1], r[2]
            if status & 0x02:
                raise RuntimeError('protocol error, status=%#04x' % status)
            ack = status & 0x07
            if ack == 0x02:            # WAIT -> retry
                last = 'WAIT'
                time.sleep(0.005)
                continue
            if ack != 0x01:
                last = 'ack=%d' % ack
                break
            if count != len(reqs):
                last = 'short %d/%d' % (count, len(reqs))
                continue
            out = []
            i = 3
            for ap, addr, rnw, val in reqs:
                if rnw:
                    out.append(int.from_bytes(r[i:i + 4], 'little'))
                    i += 4
            return out
        raise RuntimeError('SWD 传输失败: %s (0=无应答 2=WAIT 4=FAULT)' % last)

    # ---- SWD / MEM-AP layer
    def dp_read(self, addr):
        return self.transfer([(False, addr, True, None)])[0]

    def dp_write(self, addr, val):
        self.transfer([(False, addr, False, val)])

    def ap_read(self, addr):
        return self.transfer([(True, addr, True, None)])[0]

    def ap_write(self, addr, val):
        self.transfer([(True, addr, False, val)])

    def init_ahb_ap(self):
        self.dp_write(0x04, 0x50000000)          # power up debug + system
        for _ in range(50):
            st = self.dp_read(0x04)
            if (st & 0xA0000000) == 0xA0000000:
                break
        else:
            raise RuntimeError('debug power-up not acknowledged: %#010x' % st)
        self.dp_write(0x08, 0x00000000)          # SELECT: AP0
        self.ap_write(0x00, 0x23000012)          # CSW: 32-bit, addr++, secure
        return st

    def read32(self, addr):
        self.ap_write(0x04, addr & 0xFFFFFFFC)   # TAR
        return self.ap_read(0x0C)                # DRW

    def write32(self, addr, val):
        self.ap_write(0x04, addr & 0xFFFFFFFC)
        self.ap_write(0x0C, val)

    def read_block(self, addr, n):
        return [self.read32(addr + 4 * i) for i in range(n)]


def find_probe():
    for d in enumerate_hid():
        c = d['caps']
        if c and c.UsagePage == 0xFF00:
            return d
    # fall back: any device whose product string mentions DAP
    for d in enumerate_hid():
        if d['name'] and any(k in d['name'].lower() for k in ('dap', 'link')):
            return d
    return None


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'list'
    if cmd == 'list':
        for d in enumerate_hid():
            c = d['caps']
            print('%-40s vid=%s pid=%s up=%s name=%r' % (
                d['path'][:40], d['vid'] and '%04x' % d['vid'],
                d['pid'] and '%04x' % d['pid'],
                c and '%04x/%04x' % (c.UsagePage, c.Usage), d['name']))
        return
    d = find_probe()
    if not d:
        print('未找到 CMSIS-DAP 调试器')
        return 1
    print('probe: %s vid=%04x pid=%04x %r' % (d['path'][:60], d['vid'], d['pid'], d['name']))
    p = DAP(d['path'])
    try:
        print('vendor :', p.info(1))
        print('product:', p.info(2))
        print('version:', p.info(4))
        print('connect SWD ->', p.connect_swd())
        clk = 1000000
        for i, a in enumerate(sys.argv):
            if a == '--clock':
                clk = int(sys.argv[i + 1], 0)
        p.swj_clock(clk)
        print('clock:', clk)
        p.transfer_configure()
        try:
            idcode = p.dp_read(0x00)
            print('DP IDCODE: %#010x' % idcode)
        except Exception as e:
            print('SWD 无应答，尝试 JTAG→SWD 切换序列 …')
            p.swj_sequence(64, bytes([0xFF] * 8))                  # ≥50 clocks high
            p.swj_sequence(16, bytes([0x9E, 0xE7]))                # 0xE79E, LSB first
            p.swj_sequence(64, bytes([0xFF] * 8))                  # ≥50 clocks high
            for attempt in range(3):
                try:
                    idcode = p.dp_read(0x00)
                    print('DP IDCODE: %#010x' % idcode)
                    break
                except Exception as e2:
                    if attempt == 2:
                        raise
                    time.sleep(0.05)
        st = p.init_ahb_ap()
        print('CTRL/STAT: %#010x' % st)

        if cmd == 'id':
            for a in (0x08000000, 0x08000004, 0x08002000, 0x08002004, 0x1FFF0000):
                try:
                    print('  %#010x = %#010x' % (a, p.read32(a)))
                except Exception as e:
                    print('  %#010x 读取失败: %s' % (a, e))
        elif cmd == 'read32':
            base = int(sys.argv[2], 0)
            n = int(sys.argv[3]) if len(sys.argv) > 3 else 8
            for i in range(n):
                print('%#010x  %#010x' % (base + 4 * i, p.read32(base + 4 * i)))
        elif cmd == 'dump':
            base = int(sys.argv[2], 0)
            size = int(sys.argv[3], 0)
            out = sys.argv[4]
            buf = bytearray()
            for off in range(0, size, 4):
                try:
                    buf += p.read32(base + off).to_bytes(4, 'little')
                except Exception as e:
                    print('读取 %#010x 失败: %s' % (base + off, e))
                    break
                if off % 4096 == 0:
                    sys.stdout.write('\r  %#08x / %#08x' % (off, size))
                    sys.stdout.flush()
            open(out, 'wb').write(buf)
            print('\n已保存 %d 字节 -> %s' % (len(buf), out))
        p.disconnect()
    finally:
        p.close()


if __name__ == '__main__':
    sys.exit(main() or 0)
