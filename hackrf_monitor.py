#!/usr/bin/env python3
"""
HackRF Signal Monitor - Shows real-time power levels
Use this to verify HackRF is actually receiving
"""

import numpy as np
import subprocess
import sys
import time

def main():
    print("="*70)
    print("HackRF Signal Monitor - Real-time Power Display")
    print("="*70)
    print()
    
    # Check HackRF
    try:
        result = subprocess.run(['hackrf_info'], capture_output=True, text=True, timeout=5)
        if result.returncode != 0:
            print("ERROR: HackRF not found!")
            sys.exit(1)
        print("✓ HackRF One detected")
    except Exception as e:
        print(f"ERROR: {e}")
        sys.exit(1)
    
    print()
    print("Starting receiver on 315 MHz...")
    print("This will show the power level in real-time")
    print("Press your remote - you should see the power spike!")
    print("Press Ctrl+C to stop")
    print()
    print("Power threshold: 0.045 (signals above this will be captured)")
    print()
    
    freq = 315e6
    sample_rate = 2e6
    gain = 40
    
    cmd = [
        'hackrf_transfer',
        '-r', '-',
        '-f', str(int(freq)),
        '-s', str(int(sample_rate)),
        '-g', str(gain),
        '-l', '32',
        '-a', '1'
    ]
    
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0
        )
        
        chunk_size = 32768
        update_counter = 0
        max_power = 0.0
        
        print("Monitoring... (updating every 10 chunks)")
        print()
        
        while True:
            data = process.stdout.read(chunk_size)
            
            if not data:
                print("No data received from HackRF!")
                break
            
            # Convert to complex samples
            samples_raw = np.frombuffer(data, dtype=np.int8)
            
            if len(samples_raw) < 2:
                continue
            
            i_samples = samples_raw[0::2].astype(np.float32) / 128.0
            q_samples = samples_raw[1::2].astype(np.float32) / 128.0
            samples = i_samples + 1j * q_samples
            
            # Calculate power
            power = np.mean(np.abs(samples))
            
            # Track max
            if power > max_power:
                max_power = power
            
            # Update display every 10 chunks
            update_counter += 1
            if update_counter >= 10:
                # Create a simple bar graph
                bar_length = int(power * 100)
                bar = "█" * min(bar_length, 50)
                
                status = "📡 SIGNAL!" if power > 0.045 else "🔇 quiet"
                
                print(f"\rPower: {power:.4f} [{bar:<50}] Max: {max_power:.4f} {status}", end='', flush=True)
                update_counter = 0
    
    except KeyboardInterrupt:
        print("\n\nStopped by user")
    except Exception as e:
        print(f"\n\nError: {e}")
    finally:
        if 'process' in locals():
            process.terminate()
            process.wait()
    
    print()
    print(f"\nMax power seen: {max_power:.4f}")
    if max_power < 0.01:
        print("⚠️  WARNING: Very low power! Check:")
        print("   - Is HackRF antenna connected?")
        print("   - Is remote battery good?")
        print("   - Is remote transmitting on 315 MHz?")
        print("   - Try holding remote closer to antenna")
    elif max_power < 0.045:
        print("⚠️  Power below threshold (0.045)")
        print("   Try holding remote closer to antenna")
    else:
        print("✓ Good signal strength!")
    print()

if __name__ == '__main__':
    main()
