CLI DEBUG TOOL - NO GUI REQUIRED
=================================

PROBLEM
-------
The GUI version requires X11 display which is not available on headless servers.

SOLUTION
--------
Use the CLI debug tool instead - runs in terminal only, no GUI needed!

FILE
----
cli_debug_tool.py - Command-line debug tool

USAGE
-----
1. Make sure HackRF is connected:
   hackrf_info

2. Run the CLI debug tool:
   cd ~/garage_remote
   source venv/bin/activate
   python cli_debug_tool.py

3. Press your remote button when prompted

4. Watch the debug output in the terminal

WHAT IT DOES
------------
- Connects to HackRF on 315 MHz
- Receives samples continuously
- Detects RF activity (power > 0.045)
- Decodes with FULL debug output
- Shows exactly which layer fails
- No GUI/Qt required!

EXAMPLE OUTPUT
--------------
======================================================================
HackRF CLI Debug Tool - No GUI Required
======================================================================

✓ HackRF One detected

Starting HackRF receiver on 315 MHz...
Press your remote button now!
Press Ctrl+C to stop

[SIGNAL #1] Detected RF activity, decoding...

======================================================================
[DEBUG] ====== STARTING DECODE ======
[DEBUG] Samples: 131072
[DEBUG] Sample rate: 2.0 MHz
[DEBUG] Expected MIN_PULSES: 10
[DEBUG] Expected MAX_PULSES: 1000
[DEBUG] ================================
[DEBUG] PASS Layer 1: Sample count OK (131072)
[DEBUG] PASS Layer 2: Duration OK (65.5ms)
[DEBUG] PASS Layer 3: Power OK (0.528)
[DEBUG] PASS Layer 4: SNR OK (6.0dB)
[DEBUG] PASS Layer 5: Peak/Noise OK (0.842/0.156)
[DEBUG] ====== PULSE DETECTION DETAILS ======
[DEBUG] Rising edges detected: 3
[DEBUG] Falling edges detected: 3
[DEBUG] Pulses (min of both): 3
[DEBUG] Threshold used: 0.1234
[DEBUG] Signal peak: 0.8420
[DEBUG] Noise floor: 0.1560
[DEBUG] ====================================
[DEBUG] FAIL Layer 6: Pulses 3 (range: 10-1000)
✗ DECODE FAILED - see debug output above

WHAT TO SEND ME
---------------
Copy the entire debug output section and send it to me!
I need to see the pulse counts to determine if we need FSK decoding.

STOP THE TOOL
-------------
Press Ctrl+C to stop

READY TO RUN
------------
python cli_debug_tool.py
