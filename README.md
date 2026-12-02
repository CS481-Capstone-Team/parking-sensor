# parking-sensor
Sensor firmware for detecting and reporting parking spot occupancy.

## Hardware
Raspberry Pi Pico 2 W + 2× GY-271 3-axis magnetometer (I2C).

| GY-271 | #1 (I2C0)       | #2 (I2C1)       |
|--------|-----------------|-----------------|
| VCC    | 3V3(OUT), pin 36 | 3V3(OUT), pin 36 |
| GND    | GND, pin 23     | GND, pin 28     |
| SCL    | GP17, pin 22    | GP19, pin 25    |
| SDA    | GP16, pin 21    | GP18, pin 24    |
| DRDY   | —               | —               |

Sensors are 205 mm apart.

## Running over USB
The Pico prints its posts over USB and `tools/bridge.py` forwards them to the server on the same laptop.

1. Install mpremote once: `pip install mpremote`, and set `USE_BRIDGE = True` in `main.py`.
2. Start [parking-server](https://github.com/CS481-Capstone-Team/parking-server) on port 3000.
3. Close MicroPico's terminal (only one program can use the Pico's COM port).
4. Keep magnets and metal away from the sensors, then from this folder run:
   ```
   python tools/bridge.py
   ```
5. `Ctrl+C` stops both.

The sensors calibrate at boot, so anything magnetic nearby during startup throws off detection.

## Running over Wi-Fi (default)
The Pico runs its own hotspot, `pico-sensor-1-hotspot` (password `picotime`), and posts to the server on the laptop that joins it.

1. On the server laptop, allow the Pico through the Windows firewall once. In PowerShell opened with "Run as administrator":
   ```
   New-NetFirewallRule -DisplayName "parking-server 3000" -Direction Inbound -Protocol TCP -LocalPort 3000 -Action Allow -Profile Any
   ```
   Without it, Windows blocks the Pico's posts to port 3000.
2. With `USE_BRIDGE = False` in `main.py`, copy it to the Pico: `mpremote cp main.py :main.py`
3. Power the Pico. Keep magnets and metal away while it boots.
4. Join the hotspot with the server laptop before any other device, so it gets `192.168.4.16` (`SERVER_URL` in `main.py`).
5. Start [parking-server](https://github.com/CS481-Capstone-Team/parking-server) on port 3000.

## What it sends
Passes are stored on the Pico and sent together with the next heartbeat, every 5 s. An example heartbeat with one pass:
```json
{
  "sensorId": "sensor-1",
  "battery": 100,
  "events": [{ "ageMs": 4200, "direction": "AB", "speed": 0.45 }]
}
```
- `ageMs`: how long ago the pass happened; the server turns it into a datetime.
- `direction`: `AB` when sensor #1 (A) triggers first, `BA` when #2 (B) does. Which one counts as in is set per pool on the dashboard.
- `speed`: m/s, from the sensor spacing and the time between triggers.
