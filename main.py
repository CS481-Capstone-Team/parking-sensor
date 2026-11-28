from machine import I2C, Pin
import struct
import time

QMC5883L = 0x0D
HMC5883L = 0x1E

i2c = I2C(0, sda=Pin(16), scl=Pin(17), freq=400_000)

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

while True:
    x, y, z = read()
    print("x={:6d} y={:6d} z={:6d}".format(x, y, z))
    time.sleep_ms(500)
