# Virtual Traction Controller Prototype

A Python + PySide6 desktop prototype of a single-axis, continuously variable,
spring-return joystick. It is an interaction prototype,
not a certified or electrically exact replica of any particular variant.

## Features

- Continuous lever position from `-1.0` (full reverse) through `0.0` (neutral)
  to `+1.0` (full forward).
- Mouse dragging with no predefined steps or detents.
- Animated return to neutral after releasing the mouse.
- Live normalized position, direction and illustrative sensor voltage.
- JSON command messages printed to stdout for future integration.
- Standalone neutral button for testing.

## Run on Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

On some Linux installations, Qt may need its platform dependencies installed by
your distribution. PySide6 wheels normally include the Qt libraries.

## Controls

1. Click and drag the lever handle up for forward or down for reverse.
2. Hold at any point for a continuous value.
3. Release the left mouse button: the lever animates back to neutral.
4. Use **Set neutral immediately** only as a testing shortcut.

## Output

Each command is published as a JSON message over a ZeroMQ PUB socket
([command_publisher.py](command_publisher.py)) and also printed to the terminal.
This app binds `tcp://*:5555`; override it with the `TRACTION_ZMQ_ENDPOINT`
environment variable. The manual-control process should connect with a SUB socket
subscribed to everything, for example:

```python
import zmq
sock = zmq.Context.instance().socket(zmq.SUB)
sock.connect("tcp://localhost:5555")
sock.setsockopt_string(zmq.SUBSCRIBE, "")
print(sock.recv_json())
```

Example message:

```json
{"controller":"virtual_controller","position":0.35,"direction":"forward","sensor_voltage_v":3.2,"released":false}
```

The voltage mapping is an illustrative 0.5 V / 2.5 V / 4.5 V mapping for
reverse / neutral / forward. Confirm the exact output type, supply voltage,
neutral voltage, signal limits, pinout and fault behavior for a sample variant.

## Spring-return timing

The initial animation duration is 650 ms and is configurable in
`ControllerConfig.return_duration_ms`. This is a visual simulation setting,
not a manufacturer-specified  return time. Measure the purchased unit if
you want the virtual return profile to match it closely.

## Safety

This prototype does not command a vehicle. Do not connect its output directly
to traction hardware. A real vehicle integration needs independent safety
supervision, watchdogs, emergency braking, direction interlocks, input
validation and hardware-specific electrical isolation.
