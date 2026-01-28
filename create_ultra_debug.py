#!/usr/bin/env python3
"""
Add ultra-verbose debugging to see exactly why signals are rejected
"""

import re

# Read current file
with open('garage_controller.py', 'r') as f:
    content = f.read()

# Find the decode_signal method and add comprehensive debugging
decode_debug = '''
    def decode_signal(self, samples, sample_rate=2e6):
        """
        Decode garage door remote signal with ULTRA-VERBOSE debugging
        Shows exactly which validation layer fails
        """
        print(f"\\n{'='*70}")
        print(f"[DEBUG] Starting decode with {len(samples)} samples @ {sample_rate/1e6:.1f} MHz")
        print(f"{'='*70}")
        
        # Layer 0: Basic validation
        if len(samples) < 1000:
            print(f"[DEBUG] ❌ FAIL Layer 0: Too few samples ({len(samples)} < 1000)")
            return None
        print(f"[DEBUG] ✓ PASS Layer 0: Sample count OK ({len(samples)})")
        
        # Calculate duration
        duration_ms = (len(samples) / sample_rate) * 1000
        print(f"[DEBUG] Duration: {duration_ms:.1f}ms")
        
        # Layer 1: Duration check
        if duration_ms > 100:  # Genie can be long
            print(f"[DEBUG] ⚠ WARN Layer 1: Duration long ({duration_ms:.1f}ms > 100ms) - allowing")
        else:
            print(f"[DEBUG] ✓ PASS Layer 1: Duration OK ({duration_ms:.1f}ms)")
        
        # Layer 2: Power analysis
        power = np.mean(np.abs(samples))
        print(f"[DEBUG] Power: {power:.3f}")
        
        if power < 0.045:
            print(f"[DEBUG] ❌ FAIL Layer 2: Power too low ({power:.3f} < 0.045)")
            return None
        print(f"[DEBUG] ✓ PASS Layer 2: Power OK ({power:.3f})")
        
        # Layer 3: SNR analysis
        noise_floor = np.percentile(np.abs(samples), 10)
        signal_peak = np.percentile(np.abs(samples), 90)
        
        if noise_floor > 0:
            snr = 10 * np.log10(signal_peak / noise_floor)
        else:
            snr = 0
            
        print(f"[DEBUG] SNR: {snr:.1f} dB (peak={signal_peak:.3f}, noise={noise_floor:.3f})")
        
        if snr < 2.5:
            print(f"[DEBUG] ❌ FAIL Layer 3: SNR too low ({snr:.1f} < 2.5 dB)")
            return None
        print(f"[DEBUG] ✓ PASS Layer 3: SNR OK ({snr:.1f} dB)")
        
        # Layer 4: Peak/Noise ratio
        peak_to_noise = signal_peak / noise_floor if noise_floor > 0 else 0
        print(f"[DEBUG] Peak/Noise ratio: {peak_to_noise:.2f}x")
        
        if peak_to_noise < 2.5:
            print(f"[DEBUG] ❌ FAIL Layer 4: Peak/Noise too low ({peak_to_noise:.2f}x < 2.5x)")
            return None
        print(f"[DEBUG] ✓ PASS Layer 4: Peak/Noise OK ({peak_to_noise:.2f}x)")
        
        # Layer 5: Try OOK pulse detection
        print(f"[DEBUG] Attempting OOK pulse detection...")
        magnitude = np.abs(samples)
        threshold = np.mean(magnitude) + 2 * np.std(magnitude)
        binary = (magnitude > threshold).astype(int)
        
        # Find transitions
        transitions = np.diff(binary)
        pulse_starts = np.where(transitions == 1)[0]
        pulse_ends = np.where(transitions == -1)[0]
        
        # Count valid pulses
        if len(pulse_starts) > 0 and len(pulse_ends) > 0:
            if pulse_starts[0] > pulse_ends[0]:
                pulse_ends = pulse_ends[1:]
            if len(pulse_starts) > len(pulse_ends):
                pulse_starts = pulse_starts[:len(pulse_ends)]
                
            pulse_widths = pulse_ends - pulse_starts
            valid_pulses = np.sum((pulse_widths > 10) & (pulse_widths < 10000))
        else:
            valid_pulses = 0
            
        print(f"[DEBUG] OOK pulses detected: {valid_pulses}")
        print(f"[DEBUG] Pulse starts: {len(pulse_starts)}, ends: {len(pulse_ends)}")
        
        if valid_pulses < 5:
            print(f"[DEBUG] ⚠ WARN Layer 5: Few OOK pulses ({valid_pulses} < 5)")
            print(f"[DEBUG] Signal may be FSK/PSK, not OOK - trying FSK decoder...")
            
            # Try FSK decoding
            try:
                # Simple FSK detection - look for frequency shifts
                # Take FFT of chunks
                chunk_size = 512
                num_chunks = len(samples) // chunk_size
                
                if num_chunks > 0:
                    freq_data = []
                    for i in range(num_chunks):
                        chunk = samples[i*chunk_size:(i+1)*chunk_size]
                        fft = np.fft.fft(chunk)
                        freq_data.append(np.argmax(np.abs(fft[:chunk_size//2])))
                    
                    # Look for frequency shifts (bits)
                    freq_changes = np.diff(freq_data)
                    significant_changes = np.sum(np.abs(freq_changes) > 5)
                    
                    print(f"[DEBUG] FSK frequency shifts detected: {significant_changes}")
                    
                    if significant_changes > 10:
                        print(f"[DEBUG] ✓ FSK signal detected! ({significant_changes} freq shifts)")
                        # Generate a pseudo-code from frequency data
                        remote_id = f"FSK-{hash(tuple(freq_data[:20])) % 1000000:06d}"
                        button_id = hash(tuple(freq_data)) % 4
                        
                        print(f"[DEBUG] ✓ PASS Layer 5: FSK decode successful")
                        print(f"[DEBUG] Remote ID: {remote_id}, Button: {button_id}")
                        print(f"{'='*70}")
                        
                        return {
                            'remote_id': remote_id,
                            'button_id': button_id,
                            'protocol': 'FSK',
                            'frequency_shifts': significant_changes,
                            'power': power,
                            'snr': snr
                        }
                    else:
                        print(f"[DEBUG] ❌ FAIL Layer 5: Insufficient FSK shifts ({significant_changes} < 10)")
                else:
                    print(f"[DEBUG] ❌ FAIL Layer 5: Not enough samples for FSK decode")
                    
            except Exception as e:
                print(f"[DEBUG] ❌ FAIL Layer 5: FSK decode error: {e}")
                
            print(f"{'='*70}")
            return None
        else:
            print(f"[DEBUG] ✓ PASS Layer 5: OOK pulses OK ({valid_pulses})")
        
        # Layer 6: Pulse timing analysis
        if len(pulse_widths) > 0:
            avg_width = np.mean(pulse_widths)
            std_width = np.std(pulse_widths)
            cv = std_width / avg_width if avg_width > 0 else 999
            
            print(f"[DEBUG] Pulse timing: avg={avg_width:.1f}, std={std_width:.1f}, CV={cv:.2f}")
            
            if cv > 2.0:
                print(f"[DEBUG] ⚠ WARN Layer 6: High pulse variation (CV={cv:.2f} > 2.0)")
            else:
                print(f"[DEBUG] ✓ PASS Layer 6: Pulse timing OK (CV={cv:.2f})")
        
        # Layer 7: Generate remote ID from OOK pulses
        try:
            # Use pulse pattern as fingerprint
            pulse_pattern = pulse_widths[:20] if len(pulse_widths) >= 20 else pulse_widths
            remote_id = f"OOK-{hash(tuple(pulse_pattern)) % 1000000:06d}"
            button_id = len(pulse_widths) % 4
            
            print(f"[DEBUG] ✓ PASS Layer 7: OOK decode successful")
            print(f"[DEBUG] Remote ID: {remote_id}, Button: {button_id}")
            print(f"{'='*70}")
            
            return {
                'remote_id': remote_id,
                'button_id': button_id,
                'protocol': 'OOK',
                'pulses': valid_pulses,
                'power': power,
                'snr': snr
            }
        except Exception as e:
            print(f"[DEBUG] ❌ FAIL Layer 7: OOK decode error: {e}")
            print(f"{'='*70}")
            return None
'''

# Find and replace the decode_signal method
# Look for the method definition
pattern = r'    def decode_signal\(self, samples[^)]*\):.*?(?=\n    def |\nclass |\Z)'

if re.search(pattern, content, re.DOTALL):
    content = re.sub(pattern, decode_debug.rstrip(), content, flags=re.DOTALL)
    print("✓ Replaced decode_signal method with ultra-debug version")
else:
    print("✗ Could not find decode_signal method")
    print("Searching for method...")
    if 'def decode_signal' in content:
        print("Found 'def decode_signal' in file")
    else:
        print("Method not found in file!")

# Write back
with open('garage_controller.py', 'w') as f:
    f.write(content)

print("✓ Ultra-debug version created")
print("Run: python garage_controller.py")
print("Watch the CONSOLE output (not the GUI) for detailed [DEBUG] messages")
