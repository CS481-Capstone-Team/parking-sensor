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
