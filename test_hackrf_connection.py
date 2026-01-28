
"""
HackRF Connection Test Utility
Tests actual HackRF hardware connection and reception
"""

import subprocess
import sys
import time
import numpy as np

print("=" * 70)
print("  HACKRF CONNECTION TEST UTILITY")
print("=" * 70)
print()

# Test 1: Check if hackrf_info is available
print("Test 1: Checking for HackRF tools...")
try:
    result = subprocess.run(['hackrf_info'], capture_output=True, text=True, timeout=5)
    
    if result.returncode == 0:
        print("✓ hackrf_info found")
        print("\nHackRF Info Output:")
        print("-" * 70)
        print(result.stdout)
        print("-" * 70)
        
        if 'Found HackRF' in result.stdout:
            print("\n✓ HackRF One detected!")
            
            # Extract details
            for line in result.stdout.split('\n'):
                if 'Serial number:' in line:
                    print(f"  Serial: {line.split(':')[1].strip()}")
                elif 'Board ID' in line:
                    print(f"  {line.strip()}")
                elif 'Firmware' in line:
                    print(f"  {line.strip()}")
        else:
            print("\n✗ No HackRF found")
            print("  Check USB connection and drivers")
            sys.exit(1)
    else:
        print("✗ hackrf_info failed")
        print(f"  Error: {result.stderr}")
        sys.exit(1)
        
except FileNotFoundError:
    print("✗ hackrf_info not found")
    print("  Install HackRF tools:")
    print("    Windows: Download from https://github.com/greatscottgadgets/hackrf/releases")
    print("    Linux: sudo apt-get install hackrf")
    print("    macOS: brew install hackrf")
    sys.exit(1)
except subprocess.TimeoutExpired:
    print("✗ hackrf_info timeout")
    print("  HackRF may be in use by another program")
    sys.exit(1)

print()

# Test 2: Check if we can start hackrf_transfer
print("Test 2: Testing hackrf_transfer...")
try:
    # Try to start hackrf_transfer in receive mode for 1 second
    cmd = [
        'hackrf_transfer',
        '-r', '-',  # Receive to stdout
        '-f', '315000000',  # 315 MHz
        '-s', '2000000',    # 2 MHz sample rate
        '-g', '40',         # LNA gain
        '-l', '32',         # VGA gain
        '-n', '2000000'     # Receive 2M samples (1 second)
    ]
    
    print(f"  Command: {' '.join(cmd)}")
    print("  Starting HackRF transfer (1 second test)...")
    
    result = subprocess.run(cmd, capture_output=True, timeout=5)
    
    if result.returncode == 0 or 'Exiting' in result.stderr.decode():
        print("✓ hackrf_transfer works!")
        print(f"  Received {len(result.stdout)} bytes")
        
        # Try to decode some samples
        if len(result.stdout) > 100:
            samples_raw = np.frombuffer(result.stdout[:1000], dtype=np.int8)
            i_samples = samples_raw[0::2].astype(np.float32) / 128.0
            q_samples = samples_raw[1::2].astype(np.float32) / 128.0
            samples = i_samples + 1j * q_samples
            
            power = np.mean(np.abs(samples))
            print(f"  Average signal power: {power:.4f}")
            print(f"  Signal looks valid: {'✓' if power > 0.01 else '✗ (very weak)'}")
    else:
        print("✗ hackrf_transfer failed")
        print(f"  Error: {result.stderr.decode()}")
        
except FileNotFoundError:
    print("✗ hackrf_transfer not found")
    print("  Make sure HackRF tools are installed")
except subprocess.TimeoutExpired:
    print("⚠ hackrf_transfer timeout (may be normal)")
except Exception as e:
    print(f"✗ Error: {str(e)}")

print()

# Test 3: Check Python integration
print("Test 3: Checking Python integration...")
print("  Testing if subprocess can control HackRF...")

try:
    # Quick test
    proc = subprocess.Popen(
        ['hackrf_info'],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    
    stdout, stderr = proc.communicate(timeout=3)
    
    if b'Found HackRF' in stdout:
        print("✓ Python can control HackRF")
        print("  subprocess integration working")
    else:
        print("✗ Python integration issue")
        
except Exception as e:
    print(f"✗ Python integration error: {str(e)}")

print()
print("=" * 70)
print("  TEST SUMMARY")
print("=" * 70)
print()
print("If all tests passed, your HackRF is ready!")
print()
print("Next steps:")
print("  1. Connect 315 MHz antenna to RX port")
print("  2. Run: python garage_controller.py")
print("  3. Click 'Connect HackRF' button")
print("  4. Enable 'Use Real HackRF Hardware' checkbox")
print("  5. Click 'LEARN NEW REMOTE' and press remote button")
print()
print("=" * 70)
