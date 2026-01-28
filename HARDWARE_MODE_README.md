# HackRF Garage Door Controller - HARDWARE MODE

## 🎉 Hardware Integration Added!

Your garage door controller now connects to real HackRF One hardware!

═══════════════════════════════════════════════════════════════════════

## 🔌 HARDWARE SETUP

### What You Detected:
```
Found HackRF
Serial number: 0000000000000000c66c63dc314f9183
Board ID Number: 2 (HackRF One)
Firmware Version: custom-tpms-db (API:1.09)
```

✓ Your HackRF One is connected and working!

### Antenna Setup:
1. **RX Port** (Receive): Connect 315 MHz antenna
   - This receives signals from your garage door remotes
   
2. **TX Port** (Transmit): Connect 390 MHz antenna (optional)
   - This sends acknowledgment signals back to remotes

═══════════════════════════════════════════════════════════════════════

## 🚀 QUICK START

### Step 1: Test HackRF Connection
```cmd
python test_hackrf_connection.py
```

This will verify:
- HackRF is detected
- hackrf_transfer works
- Python can control the hardware

### Step 2: Launch the Application
```cmd
python garage_controller.py
```

### Step 3: Connect to HackRF
In the GUI:
1. Make sure "Use Real HackRF Hardware" is checked ✓
2. Click "🔄 Connect HackRF" button
3. Wait for green status: "🟢 HackRF One connected"

### Step 4: Pair Your Remote
1. Click "🔧 LEARN NEW REMOTE" button
2. Press any button on your physical garage door remote
3. Application will detect and pair the remote
4. Remote appears in "Paired Remotes" list

### Step 5: Test It!
- Press buttons on your remote
- Watch the simulated door open/close
- Check activity log for signal details

═══════════════════════════════════════════════════════════════════════

## 🎮 GUI FEATURES

### HackRF Connection Panel
- **Use Real HackRF Hardware** checkbox
  - Checked: Uses actual HackRF hardware
  - Unchecked: Uses simulation mode (for testing without hardware)

- **Connection Status Indicator**
  - 🟢 Green: Connected to HackRF
  - 🔴 Red: Not connected or error
  - ⚪ Gray: Disconnected

- **Connect/Disconnect Buttons**
  - Connect: Start receiving from HackRF
  - Disconnect: Stop HackRF and free resources

### Learning Mode
- Click "🔧 LEARN NEW REMOTE"
- Button turns red when active
- Press any button on remote to pair
- Automatically exits after pairing

### Door Controls
- **OPEN**: Opens the door
- **CLOSE**: Closes the door
- **TOGGLE**: Toggles door state

### Remote Management
- View all paired remotes
- See usage statistics
- Remove unwanted remotes

### Activity Log
- Real-time signal detection
- RSSI (signal strength) display
- Button identification
- Error messages

═══════════════════════════════════════════════════════════════════════

## 🔧 TECHNICAL DETAILS

### Frequencies
- **RX**: 315 MHz (receives remote signals)
- **TX**: 390 MHz (sends acknowledgments)
- **Sample Rate**: 2 MHz
- **Bandwidth**: 1 MHz

### Gains
- **LNA Gain**: 40 dB (adjustable in code)
- **VGA Gain**: 32 dB (adjustable in code)
- **Antenna Power**: Enabled

### Signal Processing
- **Modulation**: OOK (On-Off Keying)
- **Encoding**: PWM (Pulse Width Modulation)
- **Decoding**: Envelope detection + threshold
- **RSSI**: Real-time signal strength measurement

### HackRF Transfer Command
```cmd
hackrf_transfer -r - -f 315000000 -s 2000000 -g 40 -l 32 -a 1
```

Parameters:
- `-r -`: Receive to stdout
- `-f 315000000`: 315 MHz frequency
- `-s 2000000`: 2 MHz sample rate
- `-g 40`: LNA gain 40 dB
- `-l 32`: VGA gain 32 dB
- `-a 1`: Enable antenna power

═══════════════════════════════════════════════════════════════════════

## 🐛 TROUBLESHOOTING

### Problem: "HackRF not found"
**Solutions:**
1. Check USB connection
2. Try different USB port
3. Restart HackRF: Unplug and replug USB
4. Check Device Manager (Windows):
   - Should see "HackRF One" under "libusb-win32 devices"
5. Reinstall drivers if needed

### Problem: "hackrf_info not found"
**Solution:**
- Download HackRF tools from:
  https://github.com/greatscottgadgets/hackrf/releases
- Add to PATH or run from HackRF tools directory

### Problem: No signals detected
**Solutions:**
1. Check antenna is connected to RX port
2. Verify antenna is 315 MHz (or wideband)
3. Move remote closer (< 10 feet for initial test)
4. Check remote battery
5. Increase gains in code if needed
6. Try simulation mode to verify software works

### Problem: "Device or resource busy"
**Solutions:**
1. Close any other programs using HackRF
2. Kill any hackrf_transfer processes:
   ```cmd
   taskkill /F /IM hackrf_transfer.exe
   ```
3. Disconnect and reconnect application

### Problem: Weak signals (low RSSI)
**Solutions:**
1. Move remote closer
2. Increase LNA gain (edit code, line with `-g 40`)
3. Increase VGA gain (edit code, line with `-l 32`)
4. Check antenna connection
5. Try different antenna

### Problem: Too many false signals
**Solutions:**
1. Decrease gains
2. Adjust threshold in SignalDecoder
3. Move away from RF noise sources
4. Use shielded USB cable

═══════════════════════════════════════════════════════════════════════

## ⚙️ ADVANCED CONFIGURATION

### Adjusting Frequency
Edit `garage_controller.py`, find:
```python
self.hackrf = HackRFReceiver(receive_freq=315e6, transmit_freq=390e6)
```

Change to your remote's frequency:
```python
self.hackrf = HackRFReceiver(receive_freq=315.5e6, transmit_freq=390e6)
```

### Adjusting Gains
In the `start_hackrf_transfer` method, modify:
```python
'-g', '40',  # LNA gain (0-40 dB)
'-l', '32',  # VGA gain (0-62 dB)
```

Start with lower gains and increase if signals are weak.

### Adjusting Sample Rate
```python
self.sample_rate = 2e6  # Change to 1e6 for slower CPU
```

Lower sample rate = less CPU usage but less bandwidth

### Adjusting Decoder Threshold
In `SignalDecoder.decode_ook_signal`, modify:
```python
threshold = mean_power + 2 * np.std(envelope)  # Adjust multiplier
```

Higher multiplier = fewer false positives but may miss weak signals

═══════════════════════════════════════════════════════════════════════

## 📊 SIGNAL QUALITY

### RSSI Values (Received Signal Strength Indicator)
- **> -40 dBm**: Excellent (very close)
- **-40 to -60 dBm**: Good (normal range)
- **-60 to -80 dBm**: Fair (far or weak)
- **< -80 dBm**: Poor (may not decode reliably)

### What to Expect
- **Close range (< 5 feet)**: -30 to -50 dBm
- **Normal range (5-20 feet)**: -50 to -70 dBm
- **Maximum range (20-50 feet)**: -70 to -90 dBm

═══════════════════════════════════════════════════════════════════════

## 🔒 SECURITY NOTES

### Rolling Code Security
- Each button press increments the code
- Old codes are rejected (replay attack prevention)
- 256-code window allows for missed transmissions
- Automatic resynchronization

### Best Practices
1. Only enable learning mode when pairing
2. Remove unused remotes from paired list
3. Monitor activity log for suspicious activity
4. Keep HackRF physically secure
5. Don't share paired_remotes.json file

═══════════════════════════════════════════════════════════════════════

## 📁 FILES

- **garage_controller.py** - Main application (hardware mode)
- **test_hackrf_connection.py** - HackRF connection test
- **paired_remotes.json** - Saved remote pairings (auto-generated)
- **requirements.txt** - Python dependencies

═══════════════════════════════════════════════════════════════════════

## 💡 TIPS

1. **Start with simulation mode** to learn the interface
   - Uncheck "Use Real HackRF Hardware"
   - Click Connect
   - See simulated signals

2. **Test with close range first**
   - Hold remote within 5 feet
   - Verify signal detection
   - Then try normal range

3. **Monitor the activity log**
   - Shows all signal detections
   - Displays RSSI values
   - Indicates errors

4. **Check signal strength**
   - Good signals: RSSI > -60 dBm
   - Adjust gains if needed
   - Move closer if weak

5. **Use learning mode sparingly**
   - Only when adding new remotes
   - Disable after pairing
   - Prevents accidental pairings

═══════════════════════════════════════════════════════════════════════

## 🎯 TESTING CHECKLIST

Before using with real remotes:

[ ] HackRF detected: `hackrf_info` shows device
[ ] Test utility passes: `python test_hackrf_connection.py`
[ ] 315 MHz antenna connected to RX port
[ ] Application launches: `python garage_controller.py`
[ ] HackRF connects: Green status indicator
[ ] Simulation mode works: Test without hardware checkbox
[ ] Hardware mode works: Test with hardware checkbox
[ ] Learning mode activates: Button turns red
[ ] Remote pairs successfully: Appears in list
[ ] Door responds to remote: Opens/closes as expected
[ ] Activity log shows signals: Check RSSI values
[ ] Multiple remotes work: Pair and test 2-3 remotes

═══════════════════════════════════════════════════════════════════════

## 📞 SUPPORT

### Common Issues
1. Check README.md for full documentation
2. Run test_hackrf_connection.py for diagnostics
3. Check activity log for error messages
4. Verify HackRF with hackrf_info command

### Debug Mode
Enable verbose logging by editing garage_controller.py:
```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

### Getting Help
Include this information:
- hackrf_info output
- test_hackrf_connection.py results
- Activity log from application
- Remote model/frequency
- Antenna type

═══════════════════════════════════════════════════════════════════════

## 🎉 YOU'RE READY!

Your HackRF Garage Door Controller is configured for hardware mode!

**Quick Start:**
1. `python garage_controller.py`
2. Click "Connect HackRF"
3. Click "Learn New Remote"
4. Press remote button
5. Done!

Happy hacking! 🚀

═══════════════════════════════════════════════════════════════════════
