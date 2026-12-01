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

## Running over USB (default)
The Pico prints its posts over USB and `tools/bridge.py` forwards them to the server on the same laptop.

1. Install mpremote once: `pip install mpremote`
2. Start [parking-server](https://github.com/CS481-Capstone-Team/parking-server) on port 3000.
3. Close MicroPico's terminal (only one program can use the Pico's COM port).
4. Keep magnets and metal away from the sensors, then from this folder run:
   ```
   mpremote run main.py | python tools/bridge.py
   ```
   Use Git Bash or cmd if the output lags in PowerShell.
5. `Ctrl+C` stops both.

The sensors calibrate at boot, so anything magnetic nearby during startup throws off detection.

## Running over Wi-Fi
Deferred.

## What it sends
Passes are stored on the Pico and sent together with the next heartbeat, every 5 s. An example heartbeat with one pass:
```json
{
  "sensorId": "sensor-1",
  "battery": 100,
  "events": [{ "ageMs": 4200, "direction": "in", "speed": 0.45 }]
}
```
- `ageMs`: how long ago the pass happened; the server turns it into a datetime.
- `direction`: `in` when sensor #1 triggers first; flip `IN_STARTS_AT_1` if mounted the other way.
- `speed`: m/s, from the sensor spacing and the time between triggers.
