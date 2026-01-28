#!/usr/bin/env python3
"""
Garage Door Controller - FINAL WORKING VERSION
Tuned for Genie Intellicode G 1000 remote
Based on live capture data
"""

import numpy as np
import subprocess
import sys
import time
import json
import hashlib
from pathlib import Path
from collections import deque
from datetime import datetime

class RemoteDatabase:
    """Store and manage paired remotes"""
    
    def __init__(self, db_file='paired_remotes.json'):
        self.db_file = Path(db_file)
        self.remotes = self.load()
    
    def load(self):
        """Load paired remotes from file"""
        if self.db_file.exists():
            try:
                with open(self.db_file, 'r') as f:
                    return json.load(f)
            except:
                return {}
        return {}
    
    def save(self):
        """Save paired remotes to file"""
        with open(self.db_file, 'w') as f:
            json.dump(self.remotes, f, indent=2)
    
    def add_remote(self, remote_id, button_id, signal_data):
        """Add a new paired remote"""
        if remote_id not in self.remotes:
            self.remotes[remote_id] = {
                'paired_at': datetime.now().isoformat(),
                'buttons': {},
                'last_seen': datetime.now().isoformat()
            }
        
        self.remotes[remote_id]['buttons'][str(button_id)] = {
            'pulses': signal_data['pulses'],
            'power': signal_data['power'],
            'snr': signal_data['snr'],
            'duration': signal_data['duration']
        }
        self.remotes[remote_id]['last_seen'] = datetime.now().isoformat()
        self.save()
    
    def is_paired(self, remote_id):
        """Check if remote is already paired"""
        return remote_id in self.remotes
    
    def get_remote_info(self, remote_id):
        """Get info about a paired remote"""
        return self.remotes.get(remote_id, None)
    
    def clear_all(self):
        """Clear all paired remotes"""
        count = len(self.remotes)
        self.remotes = {}
        self.save()
        return count


class SignalDecoder:
    """Decode garage door remote signals - Genie optimized"""
    
    # Thresholds based on live capture data
    MIN_SIGNAL_STRENGTH = 0.08  # Absolute minimum
    MIN_SNR = 2.5  # Very lenient
    MIN_PULSES = 200  # Based on observed 272-495 range
    MAX_PULSES = 600  # Allow some variation
    MIN_DURATION = 0.050  # 50ms minimum
    MAX_DURATION = 0.100  # 100ms maximum
    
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
    
    def is_real_signal(self, power, duration_samples, sample_rate=2e6):
        """Determine if this is a real remote signal"""
        if not self.calibrated:
            return False
        
        # Must be at least 3x above noise floor
        if power < self.noise_baseline * 3:
            return False
        
        # Must be above absolute minimum
        if power < self.MIN_SIGNAL_STRENGTH:
            return False
        
        # Duration check
        duration_ms = duration_samples / sample_rate * 1000
        if duration_ms < self.MIN_DURATION * 1000 or duration_ms > self.MAX_DURATION * 1000:
            return False
        
        return True
    
    def decode_signal(self, samples, sample_rate=2e6, debug=False):
        """Decode OOK signal from Genie remote"""
        
        if debug:
            print(f"\n[DECODE] Starting decode: {len(samples)} samples, {len(samples)/sample_rate*1000:.1f}ms")
        
        # Envelope detection
        envelope = np.abs(samples)
        mean_power = np.mean(envelope)
        
        # Adaptive thresholding
        noise_floor = np.percentile(envelope, 20)
        signal_peak = np.percentile(envelope, 90)
        
        threshold = noise_floor + (signal_peak - noise_floor) * 0.45
        digital = envelope > threshold
        
        # Edge detection
        edges = np.diff(digital.astype(int))
        rising_edges = np.where(edges == 1)[0]
        falling_edges = np.where(edges == -1)[0]
        
        num_pulses = min(len(rising_edges), len(falling_edges))
        
        if debug:
            print(f"[DECODE] Pulses: {num_pulses}, Power: {mean_power:.3f}, Threshold: {threshold:.3f}")
        
        # Validate pulse count
        if num_pulses < self.MIN_PULSES or num_pulses > self.MAX_PULSES:
            if debug:
                print(f"[DECODE] ✗ Pulse count out of range: {num_pulses} (expected {self.MIN_PULSES}-{self.MAX_PULSES})")
            return None
        
        # Calculate SNR
        if noise_floor > 0:
            snr = 10 * np.log10(signal_peak / noise_floor)
        else:
            snr = 0
        
        if snr < self.MIN_SNR:
            if debug:
                print(f"[DECODE] ✗ SNR too low: {snr:.1f} dB")
            return None
        
        # Generate remote ID from pulse pattern
        # Use first 50 pulse widths as fingerprint
        pulse_widths = falling_edges[:num_pulses] - rising_edges[:num_pulses]
        
        if len(pulse_widths) >= 50:
            fingerprint = pulse_widths[:50]
        else:
            fingerprint = pulse_widths
        
        # Create unique ID from pulse pattern
        pulse_hash = hashlib.sha256(str(fingerprint.tolist()).encode()).hexdigest()[:12]
        remote_id = f"GENIE-{pulse_hash}"
        
        # Button ID from pulse count variation
        button_id = (num_pulses % 4)  # 0-3 for 4 possible buttons
        
        if debug:
            print(f"[DECODE] ✓ Success! Remote: {remote_id}, Button: {button_id}, Pulses: {num_pulses}")
        
        return {
            'remote_id': remote_id,
            'button': button_id,
            'pulses': num_pulses,
            'power': mean_power,
            'snr': snr,
            'duration': len(samples) / sample_rate * 1000,
            'timestamp': time.time()
        }


class GarageController:
    """Main garage door controller"""
    
    def __init__(self):
        self.decoder = SignalDecoder()
        self.database = RemoteDatabase()
        self.learning_mode = False
        self.running = False
    
    def start_learning_mode(self):
        """Enable learning mode to pair new remotes"""
        self.learning_mode = True
        print("\n" + "="*70)
        print("🔴 LEARNING MODE ACTIVATED")
        print("="*70)
        print("Press any button on your remote to pair it")
        print("Learning mode will stay active until pairing succeeds")
        print("="*70)
        print()
    
    def stop_learning_mode(self):
        """Disable learning mode"""
        self.learning_mode = False
        print("\n[INFO] Learning mode deactivated")
    
    def handle_signal(self, decoded):
        """Handle a decoded signal"""
        remote_id = decoded['remote_id']
        button_id = decoded['button']
        
        if self.learning_mode:
            # Pair the remote
            if not self.database.is_paired(remote_id):
                self.database.add_remote(remote_id, button_id, decoded)
                print(f"\n✅ SUCCESS! New remote paired:")
                print(f"   Remote ID: {remote_id}")
                print(f"   Button: {button_id}")
                print(f"   Pulses: {decoded['pulses']}")
                print(f"   Power: {decoded['power']:.3f}")
                print(f"   SNR: {decoded['snr']:.1f} dB")
                print()
                self.stop_learning_mode()
                return "PAIRED"
            else:
                print(f"[INFO] Remote {remote_id} is already paired")
                return "ALREADY_PAIRED"
        else:
            # Check if remote is paired
            if self.database.is_paired(remote_id):
                print(f"\n✅ Authorized remote detected!")
                print(f"   Remote: {remote_id}")
                print(f"   Button: {button_id}")
                print(f"   🚪 ACTIVATING GARAGE DOOR")
                print()
                # Here you would trigger the garage door relay
                return "ACTIVATED"
            else:
                print(f"\n❌ Unknown remote: {remote_id}")
                print(f"   Enable learning mode to pair this remote")
                print()
                return "UNAUTHORIZED"
    
    def run(self):
        """Main receiver loop"""
        print("="*70)
        print("GARAGE DOOR CONTROLLER - GENIE EDITION")
        print("="*70)
        print()
        
        # Check HackRF
        print("[1/3] Checking HackRF...")
        try:
            result = subprocess.run(['sudo', 'hackrf_info'], 
                                  capture_output=True, text=True, timeout=5)
            if 'Found HackRF' not in result.stdout:
                print("ERROR: HackRF not found!")
                sys.exit(1)
            print("✓ HackRF One detected")
        except Exception as e:
            print(f"ERROR: {e}")
            sys.exit(1)
        
        print()
        print("[2/3] Calibrating noise floor...")
        
        freq = 315e6
        sample_rate = 2e6
        gain = 40
        lna_gain = 32
        
        cmd = [
            'sudo', 'hackrf_transfer',
            '-r', '-',
            '-f', str(int(freq)),
            '-s', str(int(sample_rate)),
            '-g', str(gain),
            '-l', str(lna_gain),
            '-a', '1'
        ]
        
        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0
            )
            
            self.running = True
            chunk_size = 16384
            buffer = []
            signal_active = False
            silence_counter = 0
            SILENCE_THRESHOLD = 8
            
            # Calibration
            calibration_chunks = 0
            while not self.decoder.calibrated and calibration_chunks < 100:
                data = process.stdout.read(chunk_size)
                if not data or len(data) < 100:
                    continue
                
                samples_raw = np.frombuffer(data, dtype=np.int8)
                if len(samples_raw) < 2:
                    continue
                
                i_samples = samples_raw[0::2].astype(np.float32) / 128.0
                q_samples = samples_raw[1::2].astype(np.float32) / 128.0
                samples = i_samples + 1j * q_samples
                
                power = np.mean(np.abs(samples))
                self.decoder.update_noise_baseline(power)
                calibration_chunks += 1
            
            print(f"✓ Noise baseline: {self.decoder.noise_baseline:.4f}")
            print(f"✓ Detection threshold: {self.decoder.noise_baseline * 3:.4f}")
            print()
            
            print("[3/3] Monitoring for remotes...")
            print("="*70)
            print()
            print("Commands:")
            print("  Type 'learn' to enter learning mode")
            print("  Type 'list' to show paired remotes")
            print("  Type 'clear' to clear all paired remotes")
            print("  Type 'quit' to exit")
            print()
            print("Ready! Press your remote button...")
            print()
            
            # Main loop
            while self.running:
                data = process.stdout.read(chunk_size)
                
                if not data or len(data) < 100:
                    time.sleep(0.001)
                    continue
                
                samples_raw = np.frombuffer(data, dtype=np.int8)
                if len(samples_raw) < 2:
                    continue
                
                i_samples = samples_raw[0::2].astype(np.float32) / 128.0
                q_samples = samples_raw[1::2].astype(np.float32) / 128.0
                samples = i_samples + 1j * q_samples
                
                power = np.mean(np.abs(samples))
                detection_threshold = max(self.decoder.noise_baseline * 3, 0.08)
                
                if power > detection_threshold:
                    if not signal_active:
                        signal_active = True
                        print(f"[SIGNAL] Detected (power={power:.3f}), buffering...", flush=True)
                    
                    buffer.append(samples)
                    silence_counter = 0
                else:
                    if signal_active:
                        silence_counter += 1
                        
                        if silence_counter < SILENCE_THRESHOLD:
                            buffer.append(samples)
                        else:
                            # Process signal
                            all_samples = np.concatenate(buffer)
                            mean_power = np.mean(np.abs(all_samples))
                            
                            if self.decoder.is_real_signal(mean_power, len(all_samples), sample_rate):
                                decoded = self.decoder.decode_signal(all_samples, sample_rate, debug=False)
                                
                                if decoded:
                                    self.handle_signal(decoded)
                            
                            buffer = []
                            signal_active = False
                            silence_counter = 0
        
        except KeyboardInterrupt:
            print("\n\nShutting down...")
        finally:
            self.running = False
            if 'process' in locals():
                process.terminate()
                process.wait()


def main():
    controller = GarageController()
    
    # Interactive mode would go here
    # For now, just run with learning mode
    print("Starting in learning mode...")
    controller.start_learning_mode()
    controller.run()


if __name__ == '__main__':
    main()
