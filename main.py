from machine import I2C, Pin
import math
import network
import requests
import rp2
import struct
import time

QMC5883L = 0x0D
HMC5883L = 0x1E

SENSOR_ID = "sensor-1"
AP_SSID = "pico-sensor-1-hotspot"
AP_PASSWORD = "picotime"
SERVER_URL = "http://192.168.4.16:3000/api/sensor-data"  # first laptop to join the AP
HEARTBEAT_MS = 10_000
POST_TIMEOUT_S = 1  # caps how long a post can pause the readings
CALIBRATION_SAMPLES = 50
CALIBRATION_INTERVAL_MS = 20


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


def calibrate(read):
    # keep magnets away during boot, or the resting value is off
    sx = sy = sz = 0
    for sample in range(CALIBRATION_SAMPLES):
        x, y, z = read()
        sx += x
        sy += y
        sz += z
        time.sleep_ms(CALIBRATION_INTERVAL_MS)
    n = CALIBRATION_SAMPLES
    return sx / n, sy / n, sz / n


def deviation(reading, rest):
    x, y, z = reading
    rx, ry, rz = rest
    return math.sqrt((x - rx) ** 2 + (y - ry) ** 2 + (z - rz) ** 2)


def start_ap():
    ap = network.WLAN(network.AP_IF)
    ap.config(ssid=AP_SSID, key=AP_PASSWORD)
    ap.active(True)
    while not ap.active():
        time.sleep_ms(100)
    print("ap up:", AP_SSID, ap.ifconfig()[0])
    return ap


def send_heartbeat():
    # with nobody on the AP, connecting blocks for a long time
    if not ap.status("stations"):
        print("heartbeat skipped: no one on the ap")
        return
    try:
        r = requests.post(
            SERVER_URL,
            json={"sensorId": SENSOR_ID, "battery": 100, "events": []},
            timeout=POST_TIMEOUT_S,
        )
        print("heartbeat:", r.status_code)
        r.close()
    except OSError as e:
        print("heartbeat failed:", e)


ap = start_ap()

read1 = setup(I2C(0, sda=Pin(16), scl=Pin(17), freq=400_000))
read2 = setup(I2C(1, sda=Pin(18), scl=Pin(19), freq=400_000))

rest1 = calibrate(read1)
rest2 = calibrate(read2)
print("rest #1:", rest1, "rest #2:", rest2)

last_heartbeat = time.ticks_ms() - HEARTBEAT_MS
button_was_down = False

while True:
    if time.ticks_diff(time.ticks_ms(), last_heartbeat) >= HEARTBEAT_MS:
        send_heartbeat()
        last_heartbeat = time.ticks_ms()

    # FOR DEBUGGING PURPOSES: marks the start and end of a test pass in the log
    # print once per press, not every loop while held
    button_down = rp2.bootsel_button()
    if button_down and not button_was_down:
        print("BUTTON t={}".format(time.ticks_ms()))
    button_was_down = button_down

    d1 = deviation(read1(), rest1)
    d2 = deviation(read2(), rest2)
    print("t={} #1 {:6.0f} | #2 {:6.0f}".format(time.ticks_ms(), d1, d2))
    time.sleep_ms(20)
