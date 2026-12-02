from machine import I2C, Pin
import json
import math
import network
import requests
import rp2
import struct
import time

QMC5883L = 0x0D
HMC5883L = 0x1E

# True: print posts over USB for tools/bridge.py to forward; False: post over the wifi AP
USE_BRIDGE = False
BRIDGE_PREFIX = "POST "  # must match tools/bridge.py

SENSOR_ID = "sensor-1"
AP_SSID = "pico-sensor-1-hotspot"
AP_PASSWORD = "picotime"
SERVER_URL = "http://192.168.4.16:3000/api/sensor-data"  # first laptop to join the AP
HEARTBEAT_MS = 5_000
POST_TIMEOUT_S = 1  # caps how long a post can pause the readings
CALIBRATION_SAMPLES = 50
CALIBRATION_INTERVAL_MS = 20
TRIGGER_LEVEL = 300  # deviation above this means something is over the sensor
RELEASE_LEVEL = 150  # lower than trigger, so small dips mid-pass don't release
RELEASE_HOLD_MS = 1000  # must stay below release this long to count as gone
MAX_PASS_MS = 10_000  # triggered longer than this means the resting value shifted, not a car
SENSOR_SPACING_M = 0.205  # distance between the two sensors, used for speed
MAX_EVENTS = 50  # oldest events are dropped past this if the server can't be reached
BLINK_MS = 200  # how long the onboard led stays on after a car is detected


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


class Detector:
    # Watches one magnetometer and decides when something is over it.
    # Triggers when the deviation rises above TRIGGER_LEVEL.
    # Releases only after the deviation stays below RELEASE_LEVEL for RELEASE_HOLD_MS.

    def __init__(self, name):
        # name is only used in the printed lines, e.g. "#1"
        self.name = name
        # True while something is over the sensor
        self.triggered = False
        # tick when the sensor last triggered; kept until the pass ends so direction can use it
        self.trigger_ms = None
        # tick when the deviation first dropped below RELEASE_LEVEL; None while it's above
        self.below_since = None

    def update(self, d, now):
        # d is the deviation from the resting value, now is the current tick

        if not self.triggered:
            # nothing over the sensor yet: check whether something just arrived
            if d > TRIGGER_LEVEL:
                # something arrived: remember when, and start a fresh release countdown
                self.triggered = True
                self.trigger_ms = now
                self.below_since = None
                print("{} triggered t={}".format(self.name, now))
        elif d < RELEASE_LEVEL:
            # triggered, and the deviation is low: it may be leaving, or just dipping mid-pass
            if self.below_since is None:
                # first low reading: start the countdown
                self.below_since = now
            elif time.ticks_diff(now, self.below_since) >= RELEASE_HOLD_MS:
                # low for long enough: it's really gone
                self.triggered = False
                # report when it first dropped low, not when the countdown finished
                print("{} released t={}".format(self.name, self.below_since))
        else:
            # triggered, and the deviation is high again: it was only a dip, cancel the countdown
            self.below_since = None

    def unstick(self, rest, reading, now):
        # a strong field (e.g. a magnet) can shift a sensor's resting value for good, leaving it
        # stuck between the release and trigger levels so no pass ever ends.
        # past MAX_PASS_MS, take the current reading as the new rest and drop the pass.
        # returns the resting value to use from now on.
        if not self.triggered or time.ticks_diff(now, self.trigger_ms) <= MAX_PASS_MS:
            return rest
        print("{} stuck, new rest {} t={}".format(self.name, reading, now))
        self.triggered = False
        self.trigger_ms = None
        self.below_since = None
        return reading


def start_ap():
    ap = network.WLAN(network.AP_IF)
    ap.config(ssid=AP_SSID, key=AP_PASSWORD)
    ap.active(True)
    while not ap.active():
        time.sleep_ms(100)
    print("ap up:", AP_SSID, ap.ifconfig()[0])
    return ap


def make_event(t1, t2):
    # t1, t2: when #1 and #2 triggered; None if that sensor never did
    # returns None when direction can't be told
    if t1 is None or t2 is None:
        return None
    dt = time.ticks_diff(t2, t1)  # positive: #1 triggered first
    if dt == 0:
        return None
    first_is_1 = dt > 0
    return {
        "t": t1 if first_is_1 else t2,
        "direction": "AB" if first_is_1 else "BA",  # A is #1, B is #2
        "speed": round(SENSOR_SPACING_M * 1000 / abs(dt), 2),
    }


def send_heartbeat():
    # the server turns ageMs back into a datetime, so the pico never needs a clock
    now = time.ticks_ms()
    events = [
        {"ageMs": time.ticks_diff(now, e["t"]), "direction": e["direction"], "speed": e["speed"]}
        for e in pending_events
    ]
    payload = {"sensorId": SENSOR_ID, "battery": 100, "events": events}
    if USE_BRIDGE:
        print(BRIDGE_PREFIX + json.dumps(payload))
        pending_events.clear()
        return
    # with nobody on the AP, connecting blocks for a long time
    if ap is None or not ap.status("stations"):
        print("heartbeat skipped: no one on the ap")
        return
    # catch everything: requests raises ValueError when the connection closes before
    # a reply (e.g. a wifi hiccup), and an uncaught error would stop the whole loop
    try:
        r = requests.post(SERVER_URL, json=payload, timeout=POST_TIMEOUT_S)
        try:
            print("heartbeat:", r.status_code)
            # keep the events for the next heartbeat unless the server took them
            if 200 <= r.status_code < 300:
                pending_events.clear()
        finally:
            r.close()
    except Exception as e:
        print("heartbeat failed:", repr(e))


ap = None if USE_BRIDGE else start_ap()

read1 = setup(I2C(0, sda=Pin(16), scl=Pin(17), freq=400_000))
read2 = setup(I2C(1, sda=Pin(18), scl=Pin(19), freq=400_000))

rest1 = calibrate(read1)
rest2 = calibrate(read2)
print("rest #1:", rest1, "rest #2:", rest2)

last_heartbeat = time.ticks_ms() - HEARTBEAT_MS
button_was_down = False
detector1 = Detector("#1")
detector2 = Detector("#2")
pass_active = False
pending_events = []
led = Pin("LED", Pin.OUT)
led.off()
led_off_at = None  # tick when the led should turn off; None while it's off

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

    now = time.ticks_ms()
    reading1 = read1()
    reading2 = read2()
    detector1.update(deviation(reading1, rest1), now)
    detector2.update(deviation(reading2, rest2), now)
    rest1 = detector1.unstick(rest1, reading1, now)
    rest2 = detector2.unstick(rest2, reading2, now)

    # a pass lasts from the first trigger until both sensors are released
    if detector1.triggered or detector2.triggered:
        pass_active = True
    elif pass_active:
        pass_active = False
        print("PASS #2 t={} #1 t={}".format(detector2.trigger_ms, detector1.trigger_ms))
        event = make_event(detector1.trigger_ms, detector2.trigger_ms)
        if event is None:
            print("pass dropped: direction unknown")
        else:
            print("event:", event["direction"], event["speed"], "m/s")
            pending_events.append(event)
            if len(pending_events) > MAX_EVENTS:
                pending_events.pop(0)
            # turn the led on here, the loop turns it off later so nothing waits
            led.on()
            led_off_at = time.ticks_add(time.ticks_ms(), BLINK_MS)
        detector1.trigger_ms = None
        detector2.trigger_ms = None

    if led_off_at is not None and time.ticks_diff(time.ticks_ms(), led_off_at) >= 0:
        led.off()
        led_off_at = None

    time.sleep_ms(20)
