"""Use the recovered factory bootloader's own Flash routines via SWD.

This avoids guessing/debugging the PY32 Flash controller from the AHB-AP.
Factory routines recovered from bootloader_8k.bin:
  0x080007C0(r0=block_address, r1=0): erase an 8-KiB block
  0x08000844(r0=flash_address, r1=ram_source, r2=256): program 256 bytes

The CPU executes the original code, so this is the closest possible SWD
recovery to the manufacturer's own programming path.
"""
import argparse
import os
import sys
import time

from pyocd.core.helpers import ConnectHelper
from pyocd.core.target import Target

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
IMAGE = os.path.join(ROOT, 'work', 'restore', 'app_official_8.01.49.bin')
APP = 0x08002000
ERASE_FUNC = 0x080007C0
PROGRAM_FUNC = 0x08000844
RAM_SOURCE = 0x20003000
RAM_RETURN = 0x20003FF0
RAM_END = 0x20003FFF
BLOCK = 0x2000
CHUNK = 256


def connect(wait_s, freq):
    t0 = time.time(); last = ''
    while time.time() - t0 < wait_s:
        s = ConnectHelper.session_with_chosen_probe(
            target_override='cortex_m', options={'auto_unlock': True, 'frequency': freq})
        if s:
            try:
                s.open(); print('\n连接成功，用时 %.1f 秒' % (time.time()-t0), flush=True); return s
            except Exception as e:
                last = str(e).splitlines()[0]
                try: s.close()
                except Exception: pass
        print('\r等待 SWD 连接… 剩余 %.0f 秒 %s' %
              (max(0, wait_s-time.time()+t0), last[:50]), end='', flush=True)
        time.sleep(.25)
    raise RuntimeError('连接失败: '+last)


def call(t, fn, r0=0, r1=0, r2=0, timeout=5.0):
    """Run one factory bootloader routine until BKPT return."""
    t.halt()
    # Thumb BKPT #0 at return address; LR points to it with Thumb bit.
    t.write_memory_block8(RAM_RETURN, [0x00, 0xBE, 0xFE, 0xE7])
    t.write_core_register('r0', r0)
    t.write_core_register('r1', r1)
    t.write_core_register('r2', r2)
    t.write_core_register('lr', RAM_RETURN | 1)
    t.write_core_register('pc', fn | 1)
    # preserve current SP; factory routine uses a small stack frame
    t.resume()
    t0 = time.time()
    while time.time()-t0 < timeout:
        state = t.get_state()
        if state == Target.State.HALTED:
            pc = t.read_core_register('pc')
            # BKPT is normally reported as PC at return or the next instruction.
            return pc
        time.sleep(.002)
    t.halt()
    raise RuntimeError('factory routine timeout fn=%#010x pc=%#010x' %
                       (fn, t.read_core_register('pc')))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--probe', action='store_true')
    p.add_argument('--write', action='store_true')
    p.add_argument('--wait', type=float, default=600)
    p.add_argument('--freq', type=int, default=100000)
    p.add_argument('--image', default=IMAGE)
    args = p.parse_args()
    if not (args.probe or args.write): p.error('指定 --probe 或 --write')
    data = open(args.image,'rb').read()
    print('镜像 %d B: %s' % (len(data), args.image))
    s = connect(args.wait, args.freq)
    try:
        t=s.target; t.halt()
        print('PC=%#010x SP=%#010x vectors=%#010x/%#010x' %
              (t.read_core_register('pc'), t.read_core_register('sp'),
               t.read32(0x08000000), t.read32(0x08000004)))
        if args.probe:
            print('探测完成，未擦写任何 Flash。')
            return 0
        # Erase only app blocks; factory bootloader block at 0x08000000 is untouched.
        blocks=(len(data)+BLOCK-1)//BLOCK
        print('调用原厂擦除函数：%d 个 8KiB 应用块' % blocks)
        for i in range(blocks):
            addr=APP+i*BLOCK
            # Factory updater calls erase with r1=1 (see bootloader 0x08000368
            # and 0x080007C0). r1=0 selects a different controller mode.
            call(t, ERASE_FUNC, r0=addr, r1=1, timeout=6)
            print('\r擦除 %d/%d' % (i+1,blocks), end='', flush=True)
        print('\n调用原厂编程函数：%d 个 256B 块' % ((len(data)+255)//256))
        total=(len(data)+255)//256
        for i in range(total):
            part=data[i*CHUNK:(i+1)*CHUNK].ljust(CHUNK,b'\xFF')
            t.halt(); t.write_memory_block8(RAM_SOURCE, part)
            call(t, PROGRAM_FUNC, r0=APP+i*CHUNK, r1=RAM_SOURCE, r2=CHUNK, timeout=6)
            if i%8==0 or i==total-1:
                print('\r写入 %.1f%% (%d/%d)'%(100*(i+1)/total,i+1,total),end='',flush=True)
        print('\n回读校验…')
        for off in range(0,len(data),2048):
            n=min(2048,len(data)-off)
            got=bytes(t.read_memory_block8(APP+off,n))
            if got!=data[off:off+n]:
                bad=next(i for i in range(n) if got[i]!=data[off+i])
                raise RuntimeError('校验失败 @ %#010x flash=%02x file=%02x'%
                                   (APP+off+bad,got[bad],data[off+bad]))
        print('校验通过，复位…')
        t.reset(); print('恢复完成，请断开 SWD 后开机。')
    finally:
        s.close()

if __name__=='__main__':
    try: sys.exit(main())
    except Exception as e: print('\n失败:',e); sys.exit(1)
