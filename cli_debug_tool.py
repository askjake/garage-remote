#!/usr/bin/env python3
"""
CLI Debug Tool v2 - Buffered signal capture
Captures complete remote transmissions, not fragments
"""

import numpy as np
import subprocess
import time
import sys
import signal

# Import just the decoder class
import hashlib
from typing import Optional, Tuple, List

class SignalDecoder:
    """Decode garage door remote signals"""
    
    # Genie-optimized thresholds
    MIN_SIGNAL_STRENGTH = 0.045  # Lowered for Genie
    MIN_SNR = 2.5  # Lowered for Genie
    MIN_PULSES = 10  # Very low for Genie
    MAX_PULSES = 1000  # Genie remotes have many pulses
    MIN_DURATION = 0.005  # 5ms minimum
    MAX_DURATION = 0.100  # 100ms maximum for Genie
    PULSE_CONSISTENCY_THRESHOLD = 0.50  # Very lenient
    
    PREAMBLE_PATTERN = [1, 0, 1, 0, 1, 0, 1, 0]
    
    @staticmethod
    def calculate_snr(samples: np.ndarray) -> float:
        """Calculate signal-to-noise ratio"""
        envelope = np.abs(samples)
        threshold = np.mean(envelope) + np.std(envelope)
        signal_region = envelope > threshold
        noise_region = envelope <= threshold
        
        if not np.any(signal_region) or not np.any(noise_region):
            return 0.0
        
        signal_power = np.mean(envelope[signal_region])
        noise_power = np.mean(envelope[noise_region])
        
        if noise_power > 0:
            return 10 * np.log10(signal_power / noise_power)
        return 0.0
    
    @staticmethod
    def detect_preamble(bits: List[int]) -> int:
        """Detect preamble pattern"""
        pattern = SignalDecoder.PREAMBLE_PATTERN
        pattern_len = len(pattern)
        
        for i in range(len(bits) - pattern_len):
            if bits[i:i+pattern_len] == pattern:
                return i
        return -1
    
    @staticmethod
    def validate_pulse_timing(pulse_widths: np.ndarray, debug=False) -> bool:
        """Validate pulse timing consistency"""
        if len(pulse_widths) < 5:
            return False
        
        median = np.median(pulse_widths)
        mad = np.median(np.abs(pulse_widths - median))
        
        if mad == 0:
            return True
        
        cv = mad / median
        return cv < SignalDecoder.PULSE_CONSISTENCY_THRESHOLD
    
    def decode_ook_signal(self, samples: np.ndarray, sample_rate: int = 2e6, debug=False) -> Optional[dict]:
        """
        Decode OOK signal with ULTRA-VERBOSE debugging
        """
        
        if debug:
            print(f"\n{'='*70}", flush=True)
            print(f"[DEBUG] ====== STARTING DECODE ======", flush=True)
            print(f"[DEBUG] Samples: {len(samples)}", flush=True)
            print(f"[DEBUG] Sample rate: {sample_rate/1e6:.1f} MHz", flush=True)
            print(f"[DEBUG] Expected MIN_PULSES: {SignalDecoder.MIN_PULSES}", flush=True)
            print(f"[DEBUG] Expected MAX_PULSES: {SignalDecoder.MAX_PULSES}", flush=True)
            print(f"[DEBUG] ================================", flush=True)
        
        # Layer 1: Minimum sample count
        if len(samples) < 200:
            if debug: print(f"[DEBUG] FAIL Layer 1: Too few samples ({len(samples)} < 200)")
            return None
        if debug: print(f"[DEBUG] PASS Layer 1: Sample count OK ({len(samples)})")
        
        # Layer 2: Signal duration check
        duration = len(samples) / sample_rate
        if duration < SignalDecoder.MIN_DURATION or duration > SignalDecoder.MAX_DURATION:
            if debug: print(f"[DEBUG] FAIL Layer 2: Duration {duration*1000:.1f}ms (range: {SignalDecoder.MIN_DURATION*1000}-{SignalDecoder.MAX_DURATION*1000}ms)")
            return None
        if debug: print(f"[DEBUG] PASS Layer 2: Duration OK ({duration*1000:.1f}ms)")
        
        # Envelope detection
        envelope = np.abs(samples)
        mean_power = np.mean(envelope)
        
        # Layer 3: Minimum signal strength
        if mean_power < SignalDecoder.MIN_SIGNAL_STRENGTH:
            if debug: print(f"[DEBUG] FAIL Layer 3: Power {mean_power:.3f} < {SignalDecoder.MIN_SIGNAL_STRENGTH}")
            return None
        if debug: print(f"[DEBUG] PASS Layer 3: Power OK ({mean_power:.3f})")
        
        # Layer 4: Signal-to-noise ratio
        snr = SignalDecoder.calculate_snr(samples)
        if snr < SignalDecoder.MIN_SNR:
            if debug: print(f"[DEBUG] FAIL Layer 4: SNR {snr:.1f}dB < {SignalDecoder.MIN_SNR}dB")
            return None
        if debug: print(f"[DEBUG] PASS Layer 4: SNR OK ({snr:.1f}dB)")
        
        # Adaptive thresholding
        noise_floor = np.percentile(envelope, 20)
        signal_peak = np.percentile(envelope, 90)
        
        # Layer 5: Peak must be above noise
        if signal_peak < noise_floor * 2.5:
            if debug: print(f"[DEBUG] FAIL Layer 5: Peak {signal_peak:.3f} < Noise {noise_floor:.3f} * 2.5")
            return None
        if debug: print(f"[DEBUG] PASS Layer 5: Peak/Noise OK ({signal_peak:.3f}/{noise_floor:.3f})")
        
        threshold = noise_floor + (signal_peak - noise_floor) * 0.45
        digital = envelope > threshold
        
        # Edge detection
        edges = np.diff(digital.astype(int))
        rising_edges = np.where(edges == 1)[0]
        falling_edges = np.where(edges == -1)[0]
        
        num_pulses = min(len(rising_edges), len(falling_edges))
        
        # ULTRA DEBUG: Show pulse detection details
        if debug:
            print(f"[DEBUG] ====== PULSE DETECTION DETAILS ======", flush=True)
            print(f"[DEBUG] Rising edges detected: {len(rising_edges)}", flush=True)
            print(f"[DEBUG] Falling edges detected: {len(falling_edges)}", flush=True)
            print(f"[DEBUG] Pulses (min of both): {num_pulses}", flush=True)
            print(f"[DEBUG] Threshold used: {threshold:.4f}", flush=True)
            print(f"[DEBUG] Signal peak: {signal_peak:.4f}", flush=True)
            print(f"[DEBUG] Noise floor: {noise_floor:.4f}", flush=True)
            print(f"[DEBUG] ====================================", flush=True)
        
        # Layer 6: Pulse count validation
        if num_pulses < SignalDecoder.MIN_PULSES or num_pulses > SignalDecoder.MAX_PULSES:
            if debug: print(f"[DEBUG] FAIL Layer 6: Pulses {num_pulses} (range: {SignalDecoder.MIN_PULSES}-{SignalDecoder.MAX_PULSES})")
            return None
        if debug: print(f"[DEBUG] PASS Layer 6: Pulse count OK ({num_pulses})")
        
        if debug:
            print(f"[DEBUG] SUCCESS! All layers passed")
            print(f"{'='*70}\n", flush=True)
        
        return {
            'remote_id': 'TEST-REMOTE',
            'power': mean_power,
            'snr': snr,
            'pulses': num_pulses
        }


def main():
    """Main CLI debug tool with buffering"""
    print("="*70)
    print("HackRF CLI Debug Tool v2 - Buffered Capture")
    print("="*70)
    print()
    
    # Check if HackRF is connected
    try:
        result = subprocess.run(['hackrf_info'], capture_output=True, text=True, timeout=5)
        if result.returncode != 0:
            print("ERROR: HackRF not found!")
            print("Make sure HackRF One is connected via USB")
            sys.exit(1)
        print("✓ HackRF One detected")
        print()
    except FileNotFoundError:
        print("ERROR: hackrf_info not found!")
        print("Install HackRF tools: sudo apt-get install hackrf")
        sys.exit(1)
    except subprocess.TimeoutExpired:
        print("ERROR: hackrf_info timed out")
        sys.exit(1)
    
    # Start HackRF transfer
    print("Starting HackRF receiver on 315 MHz...")
    print("Buffering mode: Will capture complete transmissions")
    print()
    print("Press your remote button now!")
    print("Press Ctrl+C to stop")
    print()
    
    freq = 315e6
    sample_rate = 2e6
    gain = 40
    
    cmd = [
        'hackrf_transfer',
        '-r', '-',  # Read to stdout
        '-f', str(int(freq)),
        '-s', str(int(sample_rate)),
        '-g', str(gain),
        '-l', '32',
        '-a', '1'
    ]
    
    decoder = SignalDecoder()
    
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        
        # Buffering parameters
        chunk_size = 32768  # Smaller chunks for faster response
        buffer = np.array([], dtype=np.complex64)
        signal_active = False
        signal_count = 0
        silence_counter = 0
        SILENCE_THRESHOLD = 5  # Number of low-power chunks before processing
        POWER_THRESHOLD = 0.045
        
        print("[INFO] Monitoring for RF activity...")
        print()
        
        while True:
            data = process.stdout.read(chunk_size)
            
            if not data:
                break
            
            # Convert bytes to complex samples
            samples_raw = np.frombuffer(data, dtype=np.int8)
            
            if len(samples_raw) < 2:
                continue
            
            i_samples = samples_raw[0::2].astype(np.float32) / 128.0
            q_samples = samples_raw[1::2].astype(np.float32) / 128.0
            samples = i_samples + 1j * q_samples
            
            # Check power
            power = np.mean(np.abs(samples))
            
            if power > POWER_THRESHOLD:
                # Signal detected - add to buffer
                if not signal_active:
                    signal_active = True
                    signal_count += 1
                    print(f"[SIGNAL #{signal_count}] RF activity detected, buffering...", flush=True)
                
                buffer = np.concatenate([buffer, samples])
                silence_counter = 0
            else:
                # Low power - might be end of signal
                if signal_active:
                    silence_counter += 1
                    
                    # Still add to buffer in case it's a gap in the signal
                    if silence_counter < SILENCE_THRESHOLD:
                        buffer = np.concatenate([buffer, samples])
                    else:
                        # Signal ended - process the buffer
                        print(f"[INFO] Signal ended, captured {len(buffer)} samples ({len(buffer)/sample_rate*1000:.1f}ms)")
                        print(f"[INFO] Decoding...")
                        
                        # Decode with debug output
                        result = decoder.decode_ook_signal(buffer, sample_rate, debug=True)
                        
                        if result:
                            print(f"✓ DECODE SUCCESS!")
                            print(f"  Remote ID: {result['remote_id']}")
                            print(f"  Power: {result['power']:.3f}")
                            print(f"  SNR: {result['snr']:.1f} dB")
                            print(f"  Pulses: {result['pulses']}")
                        else:
                            print(f"✗ DECODE FAILED - see debug output above")
                        
                        print()
                        print("[INFO] Ready for next signal...")
                        print()
                        
                        # Reset for next signal
                        buffer = np.array([], dtype=np.complex64)
                        signal_active = False
                        silence_counter = 0
    
    except KeyboardInterrupt:
        print("\n\nStopped by user")
    finally:
        if process:
            process.terminate()
            process.wait()
    
    print("\nDone!")


if __name__ == '__main__':
    main()
