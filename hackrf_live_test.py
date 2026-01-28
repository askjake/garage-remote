#!/usr/bin/env python3
"""
Robust HackRF Signal Capture and Analysis
Filters out noise and rogue signals, captures only real remote transmissions
"""

import numpy as np
import subprocess
import sys
import time
from collections import deque

class SignalAnalyzer:
    """Analyzes RF signals to distinguish real remotes from noise"""
    
    def __init__(self):
        self.noise_baseline = 0.0
        self.noise_samples = deque(maxlen=100)
        self.calibrated = False
        
    def update_noise_baseline(self, power):
        """Update rolling noise baseline"""
        self.noise_samples.append(power)
        if len(self.noise_samples) >= 50:
            self.noise_baseline = np.median(list(self.noise_samples))
            self.calibrated = True
    
    def is_real_signal(self, power, duration_samples):
        """
        Determine if this is a real remote signal vs noise
        
        Real garage remote characteristics:
        - Power significantly above noise floor
        - Duration: 5-100ms (10,000 to 200,000 samples at 2MHz)
        - Consistent power level
        """
        if not self.calibrated:
            return False
        
        # Must be at least 5x above noise floor
        if power < self.noise_baseline * 5:
            return False
        
        # Must be above absolute minimum
        if power < 0.08:
            return False
        
        # Duration check: 5ms to 100ms
        duration_ms = duration_samples / 2e6 * 1000
        if duration_ms < 5 or duration_ms > 100:
            return False
        
        return True
    
    def analyze_signal_quality(self, samples):
        """Analyze signal quality and characteristics"""
        envelope = np.abs(samples)
        
        # Power
        mean_power = np.mean(envelope)
        peak_power = np.max(envelope)
        
        # SNR
        noise_floor = np.percentile(envelope, 10)
        signal_peak = np.percentile(envelope, 90)
        
        if noise_floor > 0:
            snr = 10 * np.log10(signal_peak / noise_floor)
        else:
            snr = 0
        
        # Stability (coefficient of variation)
        cv = np.std(envelope) / mean_power if mean_power > 0 else 999
        
        return {
            'mean_power': mean_power,
            'peak_power': peak_power,
            'snr': snr,
            'stability': cv,
            'noise_floor': noise_floor,
            'signal_peak': signal_peak
        }


def main():
    print("="*70)
    print("HackRF Robust Signal Capture - Live Test")
    print("="*70)
    print()
    
    # Check HackRF with sudo
    print("[1/4] Checking HackRF access...")
    try:
        result = subprocess.run(['sudo', 'hackrf_info'], 
                              capture_output=True, text=True, timeout=5)
        if 'Found HackRF' not in result.stdout:
            print("ERROR: HackRF not found!")
            print(result.stdout)
            print(result.stderr)
            sys.exit(1)
        print("✓ HackRF One detected and accessible")
    except Exception as e:
        print(f"ERROR: {e}")
        sys.exit(1)
    
    print()
    print("[2/4] Configuring receiver...")
    print("  Frequency: 315 MHz (garage door standard)")
    print("  Sample rate: 2 MHz")
    print("  Gain: 40 dB")
    print("  LNA gain: 32 dB")
    print()
    
    freq = 315e6
    sample_rate = 2e6
    gain = 40
    lna_gain = 32
    
    cmd = [
        'sudo', 'hackrf_transfer',
        '-r', '-',  # Read to stdout
        '-f', str(int(freq)),
        '-s', str(int(sample_rate)),
        '-g', str(gain),
        '-l', str(lna_gain),
        '-a', '1'  # Amp enable
    ]
    
    print("[3/4] Starting receiver and calibrating noise floor...")
    print("  (This takes ~5 seconds)")
    print()
    
    analyzer = SignalAnalyzer()
    
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0
        )
        
        # Buffering parameters
        chunk_size = 16384  # Smaller chunks for faster response
        buffer = []
        signal_active = False
        signal_count = 0
        silence_counter = 0
        SILENCE_THRESHOLD = 8  # Chunks of silence before processing
        
        # Calibration phase
        print("Calibrating noise floor...", flush=True)
        calibration_chunks = 0
        
        while True:
            data = process.stdout.read(chunk_size)
            
            if not data or len(data) < 100:
                time.sleep(0.001)
                continue
            
            # Convert to complex samples
            try:
                samples_raw = np.frombuffer(data, dtype=np.int8)
                if len(samples_raw) < 2:
                    continue
                
                i_samples = samples_raw[0::2].astype(np.float32) / 128.0
                q_samples = samples_raw[1::2].astype(np.float32) / 128.0
                samples = i_samples + 1j * q_samples
            except Exception as e:
                continue
            
            # Calculate power
            power = np.mean(np.abs(samples))
            
            # Calibration phase
            if not analyzer.calibrated:
                analyzer.update_noise_baseline(power)
                calibration_chunks += 1
                
                if calibration_chunks % 20 == 0:
                    print(f"  Noise level: {analyzer.noise_baseline:.4f}", end='\r', flush=True)
                
                if analyzer.calibrated:
                    print()
                    print(f"✓ Calibration complete!")
                    print(f"  Noise baseline: {analyzer.noise_baseline:.4f}")
                    print(f"  Detection threshold: {analyzer.noise_baseline * 5:.4f}")
                    print()
                    print("[4/4] Monitoring for remote signals...")
                    print("="*70)
                    print()
                    print("🎮 READY! Press your remote button now!")
                    print()
                    print("Filtering rules:")
                    print("  ✓ Power > {:.4f} (5x noise floor)".format(analyzer.noise_baseline * 5))
                    print("  ✓ Power > 0.08 (absolute minimum)")
                    print("  ✓ Duration: 5-100ms")
                    print()
                    print("Monitoring...")
                    print()
                continue
            
            # Detection phase
            detection_threshold = max(analyzer.noise_baseline * 5, 0.08)
            
            if power > detection_threshold:
                # Potential signal detected
                if not signal_active:
                    signal_active = True
                    signal_count += 1
                    print(f"\n[SIGNAL #{signal_count}] Activity detected (power={power:.4f}), buffering...", flush=True)
                
                buffer.append(samples)
                silence_counter = 0
            else:
                # Low power
                if signal_active:
                    silence_counter += 1
                    
                    # Continue buffering during short gaps
                    if silence_counter < SILENCE_THRESHOLD:
                        buffer.append(samples)
                    else:
                        # Signal ended - analyze it
                        all_samples = np.concatenate(buffer)
                        duration_ms = len(all_samples) / sample_rate * 1000
                        
                        print(f"[INFO] Signal ended: {len(all_samples)} samples ({duration_ms:.1f}ms)")
                        
                        # Check if this is a real remote signal
                        mean_power = np.mean(np.abs(all_samples))
                        
                        if analyzer.is_real_signal(mean_power, len(all_samples)):
                            print(f"✓ REAL REMOTE SIGNAL DETECTED!")
                            print()
                            
                            # Detailed analysis
                            quality = analyzer.analyze_signal_quality(all_samples)
                            
                            print("Signal Analysis:")
                            print(f"  Mean Power:   {quality['mean_power']:.4f}")
                            print(f"  Peak Power:   {quality['peak_power']:.4f}")
                            print(f"  SNR:          {quality['snr']:.1f} dB")
                            print(f"  Noise Floor:  {quality['noise_floor']:.4f}")
                            print(f"  Signal Peak:  {quality['signal_peak']:.4f}")
                            print(f"  Stability:    {quality['stability']:.2f}")
                            print(f"  Duration:     {duration_ms:.1f} ms")
                            print(f"  Samples:      {len(all_samples)}")
                            print()
                            
                            # Now decode it
                            print("Decoding signal...")
                            decoded = decode_signal(all_samples, sample_rate)
                            
                            if decoded:
                                print("✓ DECODE SUCCESS!")
                                print(f"  Pulses detected: {decoded['pulses']}")
                                print(f"  Protocol: {decoded.get('protocol', 'Unknown')}")
                            else:
                                print("✗ Decode failed (see details above)")
                            
                            print()
                            print("="*70)
                            print("Ready for next signal...")
                            print()
                        else:
                            print(f"✗ Filtered out (noise/interference)")
                            print(f"  Power: {mean_power:.4f} (threshold: {detection_threshold:.4f})")
                            print(f"  Duration: {duration_ms:.1f}ms")
                            print()
                        
                        # Reset
                        buffer = []
                        signal_active = False
                        silence_counter = 0
    
    except KeyboardInterrupt:
        print("\n\nStopped by user")
    except Exception as e:
        print(f"\n\nError: {e}")
        import traceback
        traceback.print_exc()
    finally:
        if 'process' in locals():
            process.terminate()
            process.wait()
    
    print()


def decode_signal(samples, sample_rate):
    """Decode the captured signal"""
    print()
    print("="*70)
    print("[DEBUG] STARTING DECODE")
    print("="*70)
    print(f"[DEBUG] Samples: {len(samples)}")
    print(f"[DEBUG] Sample rate: {sample_rate/1e6:.1f} MHz")
    print(f"[DEBUG] Duration: {len(samples)/sample_rate*1000:.1f} ms")
    print()
    
    # Envelope detection
    envelope = np.abs(samples)
    mean_power = np.mean(envelope)
    
    print(f"[DEBUG] Mean power: {mean_power:.4f}")
    
    # Adaptive thresholding
    noise_floor = np.percentile(envelope, 20)
    signal_peak = np.percentile(envelope, 90)
    
    print(f"[DEBUG] Noise floor (20th percentile): {noise_floor:.4f}")
    print(f"[DEBUG] Signal peak (90th percentile): {signal_peak:.4f}")
    
    threshold = noise_floor + (signal_peak - noise_floor) * 0.45
    print(f"[DEBUG] Threshold for pulse detection: {threshold:.4f}")
    
    digital = envelope > threshold
    
    # Edge detection
    edges = np.diff(digital.astype(int))
    rising_edges = np.where(edges == 1)[0]
    falling_edges = np.where(edges == -1)[0]
    
    num_pulses = min(len(rising_edges), len(falling_edges))
    
    print()
    print("[DEBUG] ====== PULSE DETECTION ======")
    print(f"[DEBUG] Rising edges:  {len(rising_edges)}")
    print(f"[DEBUG] Falling edges: {len(falling_edges)}")
    print(f"[DEBUG] Valid pulses:  {num_pulses}")
    print("="*70)
    print()
    
    if num_pulses < 5:
        print("[DEBUG] ✗ Too few pulses - likely FSK/PSK modulation, not OOK")
        print("[DEBUG]   Genie remotes often use FSK (frequency shift keying)")
        return None
    
    if num_pulses >= 10:
        print("[DEBUG] ✓ Good pulse count for OOK decoding")
        return {
            'pulses': num_pulses,
            'protocol': 'OOK',
            'power': mean_power
        }
    else:
        print("[DEBUG] ⚠ Marginal pulse count")
        return {
            'pulses': num_pulses,
            'protocol': 'Unknown',
            'power': mean_power
        }


if __name__ == '__main__':
    main()
