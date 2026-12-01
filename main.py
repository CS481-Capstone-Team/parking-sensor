from machine import I2C, Pin
import struct
import time

QMC5883L = 0x0D
HMC5883L = 0x1E


def setup(i2c):
    devices = i2c.scan()
    print("i2c scan:", [hex(d) for d in devices])

    if QMC5883L in devices:
        addr = QMC5883L
        i2c.writeto_mem(addr, 0x0B, b"\x01")  # set/reset period
        i2c.writeto_mem(addr, 0x09, b"\x1D")  # continuous, 200Hz, 8G, OSR 512

        def read():
            x, y, z = struct.unpack("<hhh", i2c.readfrom_mem(addr, 0x00, 6))
            return x, y, z

    elif HMC5883L in devices:
        addr = HMC5883L
        i2c.writeto_mem(addr, 0x00, b"\x70")  # 8 samples avg, 15Hz
        i2c.writeto_mem(addr, 0x01, b"\x20")  # gain 1.3Ga
        i2c.writeto_mem(addr, 0x02, b"\x00")  # continuous

        def read():
            x, z, y = struct.unpack(">hhh", i2c.readfrom_mem(addr, 0x03, 6))
            return x, y, z

    else:
        raise RuntimeError("no magnetometer found")

    print("using", hex(addr))
    time.sleep_ms(100)  # wait for first conversion
    return read


read1 = setup(I2C(0, sda=Pin(16), scl=Pin(17), freq=400_000))
read2 = setup(I2C(1, sda=Pin(18), scl=Pin(19), freq=400_000))

while True:
    x1, y1, z1 = read1()
    x2, y2, z2 = read2()
    print("#1 x={:6d} y={:6d} z={:6d} | #2 x={:6d} y={:6d} z={:6d}".format(x1, y1, z1, x2, y2, z2))
    time.sleep_ms(500)
