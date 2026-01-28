# Quick Start Guide

## 5-Minute Setup

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the Application
```bash
python garage_controller.py
```

### 3. Test in Simulation Mode
The app automatically generates simulated remote signals for testing.
Watch the activity log for incoming signals.

### 4. Pair a Simulated Remote
1. Click "🔧 LEARN NEW REMOTE"
2. Wait for a simulated signal (happens automatically)
3. Remote will be paired and appear in the list

### 5. Control the Door
- Use the OPEN/CLOSE/TOGGLE buttons
- Or wait for simulated remote signals
- Watch the door animate

## Using Real Hardware

### Connect HackRF
```bash
# Verify HackRF is detected
hackrf_info

# Should show device information
```

### Configure Antennas
- Connect 315 MHz antenna to RX port
- Connect 390 MHz antenna to TX port

### Pair Real Remote
1. Click "🔧 LEARN NEW REMOTE"
2. Press any button on your physical remote
3. Remote will be paired

### Operate
Press buttons on your remote to control the simulated door!

## Testing

Run automated tests:
```bash
python test_garage_controller.py
```

Should see: "Tests Run: 15, Successes: 14+"

## Next Steps

- Read full README.md for detailed documentation
- Explore the code to understand signal processing
- Customize for your specific remote protocol
- Add additional security features

Happy hacking! 🚀
