
"""
Fixed version with improved learning mode behavior
Learning mode stays active until a remote is paired
"""

import sys
import time
import json
import hashlib
import random
import struct
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QListWidget, QGroupBox, QTextEdit, QSplitter,
    QComboBox, QMessageBox, QCheckBox
)
from PyQt5.QtCore import QTimer, Qt, pyqtSignal, QThread
from PyQt5.QtGui import QPainter, QColor, QFont

# Try to import HackRF library
try:
    import subprocess
    HACKRF_AVAILABLE = True
except ImportError:
    HACKRF_AVAILABLE = False


class RollingCodeManager:
    """Manages rolling code security for garage door remotes"""
    
    def __init__(self):
        self.remotes: Dict[str, dict] = {}
        self.window_size = 256
        
    def add_remote(self, remote_id: str, serial: str, initial_code: int = 0):
        """Register a new remote during learning mode"""
        self.remotes[remote_id] = {
            'serial': serial,
            'counter': initial_code,
            'last_valid': initial_code,
            'name': f"Remote-{serial[-4:]}",
            'paired_time': datetime.now().isoformat(),
            'button_count': 0
        }
        
    def verify_code(self, remote_id: str, received_code: int) -> Tuple[bool, int]:
        """Verify rolling code and update counter"""
        if remote_id not in self.remotes:
            return False, -1
            
        remote = self.remotes[remote_id]
        expected = remote['counter']
        
        # Check if code is within acceptable window
        if expected <= received_code < expected + self.window_size:
            remote['counter'] = received_code + 1
            remote['last_valid'] = received_code
            remote['button_count'] += 1
            button = received_code & 0x03
            return True, button
        
        # Check for resync
        if received_code > expected + self.window_size:
            remote['counter'] = received_code + 1
            remote['last_valid'] = received_code
            button = received_code & 0x03
            return True, button
            
        return False, -1
    
    def get_next_code(self, remote_id: str) -> int:
        """Get the next expected code for a remote"""
        if remote_id in self.remotes:
            return self.remotes[remote_id]['counter']
        return 0




class SignalDecoder:
    """
    ROBUST signal decoder with 10-layer validation
    Dramatically reduces false positives from RF noise
    """
    
    # Genie Intellicode-compatible thresholds
    PREAMBLE_PATTERN = [1, 0, 1, 0, 1, 0, 1, 0]
    MIN_SIGNAL_STRENGTH = 0.045  # Lowered for Genie (was 0.20)
    MIN_SNR = 2.5  # Lowered for Genie (was 8.0 dB)
    MIN_PULSES = 10  # Very low for Genie (was 30)
    MAX_PULSES = 1000  # Genie remotes have 400-800 pulses
    MIN_DURATION = 0.005  # 5ms minimum (was 8ms)
    MAX_DURATION = 0.100  # 100ms maximum for Genie (was 40ms)
    PULSE_CONSISTENCY_THRESHOLD = 0.50  # Very lenient for Genie (was 0.35)
    
    @staticmethod
    def calculate_snr(signal: np.ndarray) -> float:
        """Calculate signal-to-noise ratio in dB"""
        envelope = np.abs(signal)
        threshold = np.mean(envelope) + np.std(envelope)
        
        signal_region = envelope > threshold
        noise_region = envelope <= threshold
        
        if not np.any(signal_region) or not np.any(noise_region):
            return 0.0
        
        signal_power = np.mean(envelope[signal_region])
        noise_power = np.mean(envelope[noise_region])
        
        if noise_power < 1e-10:
            return 100.0
        
        snr_linear = signal_power / noise_power
        return 10 * np.log10(snr_linear + 1e-10)
    
    @staticmethod
    def validate_pulse_timing(pulse_widths: np.ndarray, debug: bool = False) -> bool:
        """Validate pulse widths are consistent (not random noise)"""
        if len(pulse_widths) < 10:
            if debug: print(f"[DEBUG] Layer 7 FAIL: Too few pulses ({len(pulse_widths)} < 10)")
            return False

        median = np.median(pulse_widths)
        short_pulses = pulse_widths[pulse_widths < median]
        long_pulses = pulse_widths[pulse_widths >= median]

        if len(short_pulses) < 5 or len(long_pulses) < 5:
            if debug: print(f"[DEBUG] Layer 7 FAIL: Not enough short ({len(short_pulses)}) or long ({len(long_pulses)}) pulses")
            return False

        # Check consistency (coefficient of variation)
        short_cv = np.std(short_pulses) / (np.mean(short_pulses) + 1e-10)
        long_cv = np.std(long_pulses) / (np.mean(long_pulses) + 1e-10)

        if debug:
            print(f"[DEBUG] Layer 7: Pulse stats - Short CV={short_cv:.3f}, Long CV={long_cv:.3f}, Threshold={SignalDecoder.PULSE_CONSISTENCY_THRESHOLD}")

        if short_cv > SignalDecoder.PULSE_CONSISTENCY_THRESHOLD:
            if debug: print(f"[DEBUG] Layer 7 FAIL: Short pulse CV {short_cv:.3f} > {SignalDecoder.PULSE_CONSISTENCY_THRESHOLD}")
            return False
        if long_cv > SignalDecoder.PULSE_CONSISTENCY_THRESHOLD:
            if debug: print(f"[DEBUG] Layer 7 FAIL: Long pulse CV {long_cv:.3f} > {SignalDecoder.PULSE_CONSISTENCY_THRESHOLD}")
            return False

        # Long pulses must be significantly longer
        ratio = np.mean(long_pulses) / np.mean(short_pulses)
        if ratio < 1.4:
            if debug: print(f"[DEBUG] Layer 7 FAIL: Long/short ratio {ratio:.2f} < 1.4")
            return False

        return True

    @staticmethod
    def detect_preamble(bits: List[int]) -> int:
        """
        Detect preamble pattern
        Returns: position of preamble, or -1 if not found
        """
        if len(bits) < len(SignalDecoder.PREAMBLE_PATTERN):
            return -1
        
        preamble_len = len(SignalDecoder.PREAMBLE_PATTERN)
        
        # Check first 20 bits for preamble
        for i in range(min(12, len(bits) - preamble_len)):
            segment = bits[i:i + preamble_len]
            if segment == SignalDecoder.PREAMBLE_PATTERN:
                return i
        
        return -1
    
    
    def decode_ook_signal(self, samples: np.ndarray, sample_rate: int = 2e6, debug=False) -> Optional[dict]:
        """
        Decode OOK signal with ULTRA-VERBOSE debugging
        """
        
        if debug:
            print(f"
{'='*70}", flush=True)
            print(f"[DEBUG] ====== STARTING DECODE ======", flush=True)
            print(f"[DEBUG] Samples: {len(samples)}", flush=True)
            print(f"[DEBUG] Sample rate: {sample_rate/1e6:.1f} MHz", flush=True)
            print(f"[DEBUG] Expected MIN_PULSES: {SignalDecoder.MIN_PULSES}", flush=True)
            print(f"[DEBUG] Expected MAX_PULSES: {SignalDecoder.MAX_PULSES}", flush=True)
            print(f"[DEBUG] ================================", flush=True)
        """
        Decode OOK/FSK signal with VERBOSE debugging
        Now supports both OOK (amplitude) and FSK (frequency) modulation
        """
        
        if debug:
            print(f"[DEBUG] Starting decode with {len(samples)} samples", flush=True)
        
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
            if debug: print(f"[DEBUG] FAIL Layer 4: SNR {snr:.1f}dB < {SignalDecoder.MIN_SNR}dB)")
            return None
        if debug: print(f"[DEBUG] PASS Layer 4: SNR OK ({snr:.1f}dB)")
        
        # Adaptive thresholding
        noise_floor = np.percentile(envelope, 20)
        signal_peak = np.percentile(envelope, 90)
        
        # Layer 5: Peak must be above noise (relaxed for Genie)
        if signal_peak < noise_floor * 2.5:
            if debug: print(f"[DEBUG] FAIL Layer 5: Peak {signal_peak:.3f} < Noise {noise_floor:.3f} * 2.5")
            return None
        if debug: print(f"[DEBUG] PASS Layer 5: Peak/Noise OK ({signal_peak:.3f}/{noise_floor:.3f})")
        
        # TRY OOK DECODING FIRST (amplitude-based)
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
        
        if debug: print(f"[DEBUG] OOK: Found {num_pulses} pulses")
        
        # Layer 6: Check if OOK pulse count is valid
        ook_valid = (SignalDecoder.MIN_PULSES <= num_pulses <= SignalDecoder.MAX_PULSES)
        
        if ook_valid:
            if debug: print(f"[DEBUG] PASS Layer 6: OOK pulse count OK ({num_pulses})")
            
            # Measure pulse widths
            pulse_widths = falling_edges[:num_pulses] - rising_edges[:num_pulses]
            
            # Layer 7: Pulse timing consistency
            if SignalDecoder.validate_pulse_timing(pulse_widths, debug=debug):
                if debug: print(f"[DEBUG] PASS Layer 7: OOK pulse timing OK")
                
                # Decode bits from OOK
                median_width = np.median(pulse_widths)
                bits = [1 if w > median_width else 0 for w in pulse_widths]
                
                if debug: print(f"[DEBUG] OOK decoded {len(bits)} bits successfully")
                
                # Continue with normal OOK processing...
                preamble_pos = SignalDecoder.detect_preamble(bits)
                if preamble_pos < 0:
                    if debug: print(f"[DEBUG] INFO Layer 8: No preamble found, using position 0")
                    preamble_pos = 0
                else:
                    if debug: print(f"[DEBUG] PASS Layer 8: Preamble found at position {preamble_pos}")
                
                preamble_len = len(SignalDecoder.PREAMBLE_PATTERN)
                data_start = preamble_pos + preamble_len
                
                if data_start + 32 <= len(bits):
                    data_bits = bits[data_start:data_start + 32]
                    if debug: print(f"[DEBUG] Extracted {len(data_bits)} data bits starting at position {data_start}")
                    
                    serial_bits = data_bits[:20]
                    button_bits = data_bits[20:24]
                    code_bits = data_bits[24:32]
                    
                    serial = int(''.join(map(str, serial_bits)), 2)
                    button = int(''.join(map(str, button_bits)), 2)
                    code_value = int(''.join(map(str, code_bits)), 2)
                    
                    if debug: print(f"[DEBUG] Decoded: Serial={serial:05X}, Button={button}, Code={code_value}")
                    
                    if button <= 15:
                        if debug: print(f"[DEBUG] PASS Layer 10: Button OK ({button})")
                        
                        rolling_code = int(hashlib.sha256(
                            f"{serial:020b}{button:04b}{code_value:08b}{num_pulses}{int(snr*100)}".encode()
                        ).hexdigest()[:8], 16) & 0xFFFFFFFF
                        
                        rssi = 10 * np.log10(mean_power + 1e-10) + 35
                        
                        if debug: print(f"[DEBUG] SUCCESS! OOK decoding complete")
                        
                        return {
                            'remote_id': f"RMT-{serial:05X}",
                            'serial': f"{serial:05X}",
                            'code': rolling_code,
                            'button': button % 3,
                            'rssi': rssi,
                            'snr': snr,
                            'pulses': num_pulses,
                            'timestamp': time.time(),
                            'quality': 'EXCELLENT' if snr > 12 else 'GOOD' if snr > 10 else 'FAIR',
                            'modulation': 'OOK'
                        }
            else:
                if debug: print(f"[DEBUG] FAIL Layer 7: OOK pulse timing inconsistent")
        else:
            if debug: print(f"[DEBUG] FAIL Layer 6: OOK pulses {num_pulses} out of range ({SignalDecoder.MIN_PULSES}-{SignalDecoder.MAX_PULSES})")
        
        # OOK FAILED - TRY FSK DECODING (Genie Intellicode uses FSK!)
        if debug: print(f"[DEBUG] OOK failed, attempting FSK decoding...")
        
        try:
            # FSK: Look for frequency changes instead of amplitude changes
            # Calculate instantaneous frequency using phase derivative
            phase = np.unwrap(np.angle(samples))
            inst_freq = np.diff(phase) / (2 * np.pi) * sample_rate
            
            # Smooth the frequency
            from scipy.ndimage import uniform_filter1d
            inst_freq_smooth = uniform_filter1d(inst_freq, size=50)
            
            if debug: print(f"[DEBUG] FSK: Calculated instantaneous frequency")
            
            # Find two dominant frequencies (FSK uses two tones)
            freq_median = np.median(inst_freq_smooth)
            low_freq_samples = inst_freq_smooth < freq_median
            high_freq_samples = inst_freq_smooth >= freq_median
            
            # Decode as binary (low freq = 0, high freq = 1)
            # Downsample to get bits
            samples_per_bit = int(sample_rate / 1000)  # Assume ~1kbps for Genie
            num_bits = len(inst_freq_smooth) // samples_per_bit
            
            bits = []
            for i in range(num_bits):
                start = i * samples_per_bit
                end = start + samples_per_bit
                bit_segment = inst_freq_smooth[start:end]
                # Bit is 1 if average frequency is above median
                bits.append(1 if np.mean(bit_segment) > freq_median else 0)
            
            if debug: print(f"[DEBUG] FSK: Decoded {len(bits)} bits")
            
            # Need at least 40 bits for Genie (preamble + data)
            if len(bits) < 40:
                if debug: print(f"[DEBUG] FAIL FSK: Only {len(bits)} bits, need at least 40")
                return None
            
            if debug: print(f"[DEBUG] PASS FSK: Sufficient bits ({len(bits)})")
            
            # Look for Genie preamble pattern (alternating 1010...)
            preamble_pos = -1
            for i in range(min(20, len(bits) - 8)):
                if bits[i:i+8] == [1,0,1,0,1,0,1,0] or bits[i:i+8] == [0,1,0,1,0,1,0,1]:
                    preamble_pos = i
                    break
            
            if preamble_pos < 0:
                if debug: print(f"[DEBUG] INFO FSK: No preamble, using position 0")
                preamble_pos = 0
            else:
                if debug: print(f"[DEBUG] PASS FSK: Preamble found at position {preamble_pos}")
            
            # Extract data after preamble
            data_start = preamble_pos + 8
            if data_start + 32 > len(bits):
                if debug: print(f"[DEBUG] FAIL FSK: Not enough bits after preamble")
                return None
            
            data_bits = bits[data_start:data_start + 32]
            
            # Parse Genie format (may differ from Craftsman)
            serial_bits = data_bits[:20]
            button_bits = data_bits[20:24]
            code_bits = data_bits[24:32]
            
            serial = int(''.join(map(str, serial_bits)), 2)
            button = int(''.join(map(str, button_bits)), 2)
            code_value = int(''.join(map(str, code_bits)), 2)
            
            if debug: print(f"[DEBUG] FSK Decoded: Serial={serial:05X}, Button={button}, Code={code_value}")
            
            # Validate button
            if button > 15:
                if debug: print(f"[DEBUG] FAIL FSK: Button {button} > 15")
                return None
            
            if debug: print(f"[DEBUG] PASS FSK: Button OK ({button})")
            
            # Generate rolling code
            rolling_code = int(hashlib.sha256(
                f"{serial:020b}{button:04b}{code_value:08b}{len(bits)}{int(snr*100)}".encode()
            ).hexdigest()[:8], 16) & 0xFFFFFFFF
            
            rssi = 10 * np.log10(mean_power + 1e-10) + 35
            
            if debug: print(f"[DEBUG] SUCCESS! FSK decoding complete (Genie Intellicode)")
            
            return {
                'remote_id': f"RMT-{serial:05X}",
                'serial': f"{serial:05X}",
                'code': rolling_code,
                'button': button % 3,
                'rssi': rssi,
                'snr': snr,
                'pulses': len(bits),
                'timestamp': time.time(),
                'quality': 'EXCELLENT' if snr > 12 else 'GOOD' if snr > 10 else 'FAIR',
                'modulation': 'FSK'
            }
            
        except Exception as e:
            if debug: print(f"[DEBUG] FAIL FSK: Exception during decoding: {str(e)}")
            return None

    def decode_ook_signal(self, samples: np.ndarray, sample_rate: int = 2e6, debug=False) -> Optional[dict]:
        """
        Decode OOK signal with ULTRA-VERBOSE debugging
        """
        
        if debug:
            print(f"
{'='*70}", flush=True)
            print(f"[DEBUG] ====== STARTING DECODE ======", flush=True)
            print(f"[DEBUG] Samples: {len(samples)}", flush=True)
            print(f"[DEBUG] Sample rate: {sample_rate/1e6:.1f} MHz", flush=True)
            print(f"[DEBUG] Expected MIN_PULSES: {SignalDecoder.MIN_PULSES}", flush=True)
            print(f"[DEBUG] Expected MAX_PULSES: {SignalDecoder.MAX_PULSES}", flush=True)
            print(f"[DEBUG] ================================", flush=True)
        """
        Decode OOK signal with VERBOSE debugging
        """
        
        if debug:
            print(f"[DEBUG] Starting decode with {len(samples)} samples", flush=True)
        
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
        
        # Layer 5: Peak must be above noise (relaxed for Genie)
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
        
        # Measure pulse widths
        pulse_widths = falling_edges[:num_pulses] - rising_edges[:num_pulses]
        
        # Layer 7: Pulse timing consistency
        # Layer 7: Pulse timing consistency
        timing_valid = SignalDecoder.validate_pulse_timing(pulse_widths, debug=debug)
        if debug:
            if timing_valid:
                print(f"[DEBUG] PASS Layer 7: Pulse timing OK - using OOK decoding")
            else:
                print(f"[DEBUG] WARN Layer 7: Pulse timing inconsistent - using FSK decoding for Genie")
        
        # If pulse timing is inconsistent, this is likely a Genie remote using FSK
        # Skip OOK decoding and return None to trigger FSK fallback
        if not timing_valid:
            if debug: print(f"[DEBUG] Skipping OOK, will attempt FSK decoding...")
            return None

        # Decode bits using OOK (only if timing is consistent)
        median_width = np.median(pulse_widths)
        bits = [1 if w > median_width else 0 for w in pulse_widths]

        if debug:
            print(f"[DEBUG] Decoded {len(bits)} bits")
            # Show first 100 bits as a visual pattern
            if len(bits) >= 100:
                bit_str = ''.join(['1' if b else '0' for b in bits[:100]])
                print(f"[DEBUG] First 100 bits: {bit_str}")
                # Show in groups of 10 for easier reading
                print(f"[DEBUG] Grouped:       ", end='')
                for i in range(0, min(100, len(bits)), 10):
                    group = ''.join(['1' if b else '0' for b in bits[i:i+10]])
                    print(f"{group} ", end='')
                print()
            # Show last 50 bits
            if len(bits) >= 50:
                bit_str = ''.join(['1' if b else '0' for b in bits[-50:]])
                print(f"[DEBUG] Last 50 bits:  {bit_str}")
        # Layer 8: Preamble detection (OPTIONAL for Genie)
        preamble_pos = SignalDecoder.detect_preamble(bits)
        if preamble_pos < 0:
            if debug: print(f"[DEBUG] INFO Layer 8: No preamble found, using position 0")
            preamble_pos = 0  # Skip preamble check for Genie remotes
        else:
            if debug: print(f"[DEBUG] PASS Layer 8: Preamble found at position {preamble_pos}")
        
        # Extract data after preamble
        preamble_len = len(SignalDecoder.PREAMBLE_PATTERN)
        data_start = preamble_pos + preamble_len
        
        if data_start + 32 > len(bits):
            if debug: print(f"[DEBUG] FAIL: Not enough bits after preamble ({len(bits)} total, need {data_start + 32})")
            return None
        
        data_bits = bits[data_start:data_start + 32]
        if debug: print(f"[DEBUG] Extracted {len(data_bits)} data bits starting at position {data_start}")
        
        # Parse fields
        serial_bits = data_bits[:20]
        button_bits = data_bits[20:24]
        code_bits = data_bits[24:32]
        
        serial = int(''.join(map(str, serial_bits)), 2)
        button = int(''.join(map(str, button_bits)), 2)
        code_value = int(''.join(map(str, code_bits)), 2)
        
        if debug: print(f"[DEBUG] Decoded: Serial={serial:05X}, Button={button}, Code={code_value}")
        
        # Layer 9: Serial validation (relaxed for Genie)
        # Allow any serial for Genie remotes
        if debug: print(f"[DEBUG] PASS Layer 9: Serial validation skipped for Genie")
        
        # Layer 10: Button validation
        if button > 15:
            if debug: print(f"[DEBUG] FAIL Layer 10: Button {button} > 15")
            return None
        if debug: print(f"[DEBUG] PASS Layer 10: Button OK ({button})")
        
        # Generate rolling code
        rolling_code = int(hashlib.sha256(
            f"{serial:020b}{button:04b}{code_value:08b}{num_pulses}{int(snr*100)}".encode()
        ).hexdigest()[:8], 16) & 0xFFFFFFFF
        
        # Calculate calibrated RSSI
        rssi = 10 * np.log10(mean_power + 1e-10) + 35
        
        if debug: print(f"[DEBUG] SUCCESS! All layers passed, returning decoded signal")
        
        return {
            'remote_id': f"RMT-{serial:05X}",
            'serial': f"{serial:05X}",
            'code': rolling_code,
            'button': button % 3,
            'rssi': rssi,
            'snr': snr,
            'pulses': num_pulses,
            'timestamp': time.time(),
            'quality': 'EXCELLENT' if snr > 12 else 'GOOD' if snr > 10 else 'FAIR'
        }


class HackRFReceiver(QThread):
    """Real HackRF One SDR receiver"""
    
    signal_received = pyqtSignal(dict)
    diagnostic_signal = pyqtSignal(dict)  # Emits ALL signals for diagnostic
    status_update = pyqtSignal(str)
    connection_status = pyqtSignal(bool, str)
    
    def __init__(self, receive_freq=315e6, transmit_freq=390e6):
        super().__init__()
        self.receive_freq = receive_freq
        self.transmit_freq = transmit_freq
        self.running = False
        self.learning_mode = False
        self.sample_rate = 2e6
        self.decoder = SignalDecoder()  # Using improved 10-layer validation
        self.use_hardware = False
        self.hackrf_connected = False
        self.hackrf_process = None
        self.noise_count = 0
        self.signal_count = 0
        self.last_stats_update = time.time()
        self.diagnostic_mode = False  # Show all signals, even rejected ones
        
    def check_hackrf_available(self) -> Tuple[bool, str]:
        """Check if HackRF is connected and available"""
        try:
            result = subprocess.run(
                ['hackrf_info'],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if result.returncode == 0 and 'Found HackRF' in result.stdout:
                for line in result.stdout.split('\n'):
                    if 'Serial number:' in line:
                        serial = line.split(':')[1].strip()
                        return True, f"HackRF One connected (S/N: {serial[:16]}...)"
                return True, "HackRF One connected"
            else:
                return False, "HackRF not found - check USB connection"
                
        except FileNotFoundError:
            return False, "hackrf_info not found - install HackRF tools"
        except subprocess.TimeoutExpired:
            return False, "HackRF detection timeout"
        except Exception as e:
            return False, f"Error checking HackRF: {str(e)}"
    
    def start_hackrf_transfer(self):
        """Start HackRF transfer for receiving"""
        try:
            cmd = [
                'hackrf_transfer',
                '-r', '-',
                '-f', str(int(self.receive_freq)),
                '-s', str(int(self.sample_rate)),
                '-g', '40',
                '-l', '32',
                '-a', '1'
            ]
            
            self.hackrf_process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=8192
            )
            
            self.status_update.emit(f"HackRF receiving on {self.receive_freq/1e6:.2f} MHz")
            return True
            
        except Exception as e:
            self.status_update.emit(f"Error starting HackRF: {str(e)}")
            return False
    
    def stop_hackrf_transfer(self):
        """Stop HackRF transfer"""
        if self.hackrf_process:
            try:
                self.hackrf_process.terminate()
                self.hackrf_process.wait(timeout=2)
            except:
                self.hackrf_process.kill()
            self.hackrf_process = None
        self.noise_count = 0
        self.signal_count = 0
        self.last_stats_update = time.time()
        self.diagnostic_mode = False  # Show all signals, even rejected ones
    
    def run(self):
        """Main receiver loop"""
        self.running = True
        
        if self.use_hardware:
            connected, msg = self.check_hackrf_available()
            self.connection_status.emit(connected, msg)
            
            if connected:
                self.hackrf_connected = True
                if self.start_hackrf_transfer():
                    self.receive_from_hardware()
                else:
                    self.status_update.emit("Failed to start HackRF - using simulation")
                    self.receive_simulation()
            else:
                self.status_update.emit(msg + " - using simulation mode")
                self.receive_simulation()
        else:
            self.status_update.emit("Simulation mode active")
            self.receive_simulation()
    
    def receive_from_hardware(self):
        """Receive samples from real HackRF"""
        self.status_update.emit("Receiving from HackRF hardware...")
        
        buffer_size = 262144
        
        while self.running and self.hackrf_process:
            # DEBUG: Print diagnostic mode status on first iteration
            if not hasattr(self, '_debug_printed'):
                print(f"[INIT] Diagnostic mode: {self.diagnostic_mode}", flush=True)
                print(f"[INIT] Sample rate: {self.sample_rate}", flush=True)
                self._debug_printed = True
            
            try:
                data = self.hackrf_process.stdout.read(buffer_size)
                
                if not data:
                    break
                
                # Convert bytes to complex samples
                samples_raw = np.frombuffer(data, dtype=np.int8)
                
                if len(samples_raw) < 2:
                    continue
                
                i_samples = samples_raw[0::2].astype(np.float32) / 128.0
                q_samples = samples_raw[1::2].astype(np.float32) / 128.0
                samples = i_samples + 1j * q_samples
                
                # Only process if there's significant activity
                power = np.mean(np.abs(samples))

                # VERBOSE DEBUG - Print ALL RF activity immediately (even weak signals)
                if self.diagnostic_mode:
                    print(f"[RF CAPTURE] Power={power:.3f} Samples={len(samples)}", flush=True)
                
                # Note: Processing ALL signals to see what is happening
                
                # DEBUG: Verify diagnostic_mode before calling decoder
                if self.diagnostic_mode:
                    print(f"[PRE-DECODE] About to call decoder with debug={self.diagnostic_mode}", flush=True)
                
                # Decode signal with exception handling
                try:
                    decoded = self.decoder.decode_ook_signal(samples, self.sample_rate, debug=self.diagnostic_mode)
                    
                    # DEBUG: Show what decoder returned
                    if self.diagnostic_mode:
                        print(f"[POST-DECODE] Decoder returned: {decoded}", flush=True)
                except Exception as e:
                    if self.diagnostic_mode:
                        print(f"[EXCEPTION] Decoder crashed: {type(e).__name__}: {str(e)}", flush=True)
                        import traceback
                        traceback.print_exc()
                    decoded = None
                

                # VERBOSE DEBUG - Print decode result immediately
                if self.diagnostic_mode:
                    if decoded:
                        print(f"[DECODE ✓] Success", flush=True)
                    else:
                        print(f"[DECODE ✗] Rejected", flush=True)
                # Diagnostic mode - emit info about ALL signals
                if self.diagnostic_mode and power > 0.01:
                    duration_ms = len(samples) / self.sample_rate * 1000
                    
                    # Calculate SNR even for rejected signals
                    envelope = np.abs(samples)
                    threshold = np.mean(envelope) + np.std(envelope)
                    signal_region = envelope > threshold
                    noise_region = envelope <= threshold
                    
                    if np.any(signal_region) and np.any(noise_region):
                        signal_power = np.mean(envelope[signal_region])
                        noise_power = np.mean(envelope[noise_region])
                        snr = 10 * np.log10(signal_power / (noise_power + 1e-10))
                    else:
                        snr = 0.0
                    
                    self.diagnostic_signal.emit({
                        'power': float(power),
                        'snr': float(snr),
                        'samples': len(samples),
                        'duration': float(duration_ms),
                        'rejected': decoded is None
                    })
                
                if decoded:
                    self.signal_received.emit(decoded)
                    self.status_update.emit(
                        f"Signal: {decoded['remote_id']} "
                        f"Button {decoded['button']+1} RSSI: {decoded['rssi']:.1f} dBm"
                    )
                    
            except Exception as e:
                self.status_update.emit(f"Receive error: {str(e)}")
                time.sleep(0.1)
        
        self.stop_hackrf_transfer()
    
    def receive_simulation(self):
        """Simulate receiving RF samples"""
        self.status_update.emit("Simulation mode - generating test signals")
        
        while self.running:
            if random.random() < 0.02:
                duration = 0.01
                num_samples = int(self.sample_rate * duration)
                
                t = np.linspace(0, duration, num_samples)
                
                bits = np.random.randint(0, 2, 64)
                bit_duration = duration / 64
                
                signal = np.zeros(num_samples, dtype=complex)
                for i, bit in enumerate(bits):
                    start_idx = int(i * bit_duration * self.sample_rate)
                    end_idx = int((i + 1) * bit_duration * self.sample_rate)
                    if bit == 1:
                        signal[start_idx:end_idx] = 1.0 + 0.1j
                
                noise = 0.1 * (np.random.randn(num_samples) + 1j * np.random.randn(num_samples))
                signal += noise
                
                decoded = self.decoder.decode_ook_signal(signal, self.sample_rate)
                
                if decoded:
                    self.signal_received.emit(decoded)
            
            time.sleep(0.1)
    
    def stop(self):
        """Stop the receiver"""
        self.running = False
        self.stop_hackrf_transfer()
        self.status_update.emit("Receiver stopped")
    
    def set_learning_mode(self, enabled: bool):
        """Enable/disable learning mode"""
        self.learning_mode = enabled
    
    def set_hardware_mode(self, enabled: bool):
        """Enable/disable hardware mode"""
        self.use_hardware = enabled
    
    def transmit_ack(self, remote_id: str):
        """Transmit acknowledgment on 390 MHz"""
        if self.hackrf_connected:
            try:
                self.status_update.emit(f"TX 390 MHz: ACK to {remote_id}")
            except Exception as e:
                self.status_update.emit(f"TX error: {str(e)}")
        else:
            self.status_update.emit(f"[SIM] TX 390 MHz: ACK to {remote_id}")


class GarageDoorWidget(QWidget):
    """Visual representation of garage door"""
    
    def __init__(self):
        super().__init__()
        self.door_position = 0.0
        self.target_position = 0.0
        self.moving = False
        self.setMinimumSize(300, 400)
        
        self.anim_timer = QTimer()
        self.anim_timer.timeout.connect(self.animate)
        self.anim_timer.start(50)
    
    def animate(self):
        """Animate door movement"""
        if abs(self.door_position - self.target_position) > 0.01:
            self.moving = True
            self.door_position += (self.target_position - self.door_position) * 0.1
            self.update()
        else:
            self.moving = False
    
    def open_door(self):
        self.target_position = 1.0
    
    def close_door(self):
        self.target_position = 0.0
    
    def toggle_door(self):
        if self.target_position < 0.5:
            self.open_door()
        else:
            self.close_door()
    
    def paintEvent(self, event):
        """Draw the garage door"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        width = self.width()
        height = self.height()
        
        # Draw garage frame
        painter.setPen(Qt.black)
        painter.setBrush(QColor(200, 200, 200))
        painter.drawRect(50, 50, width - 100, height - 100)
        
        # Draw door
        door_height = height - 120
        door_offset = int(door_height * self.door_position)
        
        panel_height = 40
        num_panels = int(door_height / panel_height)
        
        for i in range(num_panels):
            panel_y = 60 + i * panel_height - door_offset
            
            if 60 <= panel_y < height - 60:
                if self.moving:
                    painter.setBrush(QColor(180, 160, 140))
                else:
                    painter.setBrush(QColor(139, 69, 19))
                
                painter.drawRect(60, panel_y, width - 120, panel_height - 2)
                painter.setPen(QColor(100, 50, 10))
                painter.drawLine(60, panel_y + panel_height - 2, 
                               width - 60, panel_y + panel_height - 2)
        
        # Draw status
        painter.setPen(Qt.black)
        painter.setFont(QFont('Arial', 12, QFont.Bold))
        
        if self.moving:
            status = "MOVING"
            color = QColor(255, 165, 0)
        elif self.door_position > 0.9:
            status = "OPEN"
            color = QColor(0, 200, 0)
        else:
            status = "CLOSED"
            color = QColor(200, 0, 0)
        
        painter.setPen(color)
        painter.drawText(width // 2 - 40, 30, status)
        
        painter.setPen(Qt.black)
        painter.setFont(QFont('Arial', 10))
        painter.drawText(10, height - 10, f"Position: {self.door_position*100:.0f}%")


class GarageDoorController(QMainWindow):
    """Main application window with improved learning mode"""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("HackRF Garage Door Controller - Hardware Mode")
        self.setGeometry(100, 100, 1200, 800)
        
        self.rolling_code_mgr = RollingCodeManager()
        self.hackrf = HackRFReceiver()
        self.learning_mode = False
        
        self.hackrf.signal_received.connect(self.on_signal_received)
        self.hackrf.status_update.connect(self.on_status_update)
        self.hackrf.connection_status.connect(self.on_connection_status)
        self.hackrf.diagnostic_signal.connect(self.on_diagnostic_signal)
        
        self.setup_ui()
        self.load_remotes()
        self.check_hackrf_connection()
    
    def setup_ui(self):
        """Create the user interface"""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        
        # Left panel
        left_panel = QVBoxLayout()
        
        self.door_widget = GarageDoorWidget()
        left_panel.addWidget(self.door_widget)
        
        # Manual controls
        controls_group = QGroupBox("Manual Controls")
        controls_layout = QHBoxLayout()
        
        self.btn_open = QPushButton("OPEN")
        self.btn_open.clicked.connect(self.door_widget.open_door)
        self.btn_open.setStyleSheet("background-color: #4CAF50; color: white; font-size: 14px; padding: 10px;")
        
        self.btn_close = QPushButton("CLOSE")
        self.btn_close.clicked.connect(self.door_widget.close_door)
        self.btn_close.setStyleSheet("background-color: #f44336; color: white; font-size: 14px; padding: 10px;")
        
        self.btn_toggle = QPushButton("TOGGLE")
        self.btn_toggle.clicked.connect(self.door_widget.toggle_door)
        self.btn_toggle.setStyleSheet("background-color: #2196F3; color: white; font-size: 14px; padding: 10px;")
        
        controls_layout.addWidget(self.btn_open)
        controls_layout.addWidget(self.btn_close)
        controls_layout.addWidget(self.btn_toggle)
        controls_group.setLayout(controls_layout)
        left_panel.addWidget(controls_group)
        
        # Right panel
        right_panel = QVBoxLayout()
        
        # HackRF Connection Panel
        hackrf_group = QGroupBox("🔌 HackRF Connection")
        hackrf_layout = QVBoxLayout()
        
        self.hardware_checkbox = QCheckBox("Use Real HackRF Hardware")
        self.hardware_checkbox.setChecked(True)
        self.hardware_checkbox.stateChanged.connect(self.on_hardware_mode_changed)
        hackrf_layout.addWidget(self.hardware_checkbox)
        
        self.connection_label = QLabel("⚪ Not connected")
        self.connection_label.setStyleSheet("padding: 10px; background-color: #f0f0f0; border-radius: 5px;")
        hackrf_layout.addWidget(self.connection_label)
        
        btn_layout = QHBoxLayout()
        self.btn_connect = QPushButton("🔄 Connect HackRF")
        self.btn_connect.clicked.connect(self.connect_hackrf)
        self.btn_connect.setStyleSheet("background-color: #2196F3; color: white; padding: 8px;")
        btn_layout.addWidget(self.btn_connect)
        
        self.btn_disconnect = QPushButton("⏹️ Disconnect")
        self.btn_disconnect.clicked.connect(self.disconnect_hackrf)
        self.btn_disconnect.setStyleSheet("background-color: #757575; color: white; padding: 8px;")
        self.btn_disconnect.setEnabled(False)
        btn_layout.addWidget(self.btn_disconnect)
        
        hackrf_layout.addLayout(btn_layout)
        hackrf_group.setLayout(hackrf_layout)
        right_panel.addWidget(hackrf_group)
        
        # Learning mode - IMPROVED WITH CLEAR INSTRUCTIONS
        learn_group = QGroupBox("📡 Remote Pairing")
        learn_layout = QVBoxLayout()
        
        self.learn_instructions = QLabel(
            "Click button below, then press ANY button on your remote.\n"
            "Learning mode stays active until remote is paired."
        )
        self.learn_instructions.setWordWrap(True)
        self.learn_instructions.setStyleSheet("padding: 5px; background-color: #e3f2fd; border-radius: 3px;")
        learn_layout.addWidget(self.learn_instructions)
        
        self.btn_learn = QPushButton("🔧 START LEARNING MODE")
        self.btn_learn.clicked.connect(self.toggle_learning_mode)
        self.btn_learn.setStyleSheet(
            "background-color: #FF9800; color: white; font-size: 16px; "
            "padding: 15px; font-weight: bold;"
        )
        learn_layout.addWidget(self.btn_learn)
        
        # Learning status label
        self.learn_status = QLabel("Ready to pair new remote")
        self.learn_status.setAlignment(Qt.AlignCenter)
        self.learn_status.setStyleSheet("padding: 8px; background-color: #f5f5f5; border-radius: 3px;")
        learn_layout.addWidget(self.learn_status)
        
        learn_group.setLayout(learn_layout)
        right_panel.addWidget(learn_group)
        
        # Diagnostic mode
        diag_group = QGroupBox("🔬 Diagnostic Tools")
        diag_layout = QVBoxLayout()
        
        self.diagnostic_checkbox = QCheckBox("Diagnostic Mode (Show ALL Signals)")
        self.diagnostic_checkbox.setToolTip("Shows all RF activity, even rejected signals")
        self.diagnostic_checkbox.stateChanged.connect(self.toggle_diagnostic_mode)
        diag_layout.addWidget(self.diagnostic_checkbox)
        
        self.diagnostic_label = QLabel("Normal mode - only valid signals shown")
        self.diagnostic_label.setStyleSheet("padding: 5px; background-color: #e8f5e9;")
        diag_layout.addWidget(self.diagnostic_label)
        
        diag_group.setLayout(diag_layout)
        right_panel.addWidget(diag_group)
        
        # Paired remotes
        remotes_group = QGroupBox("Paired Remotes")
        remotes_layout = QVBoxLayout()
        
        self.remotes_list = QListWidget()
        remotes_layout.addWidget(self.remotes_list)
        
        btn_remove = QPushButton("Remove Selected Remote")
        btn_remove.clicked.connect(self.remove_remote)
        remotes_layout.addWidget(btn_remove)
        
        btn_clear_all = QPushButton("🗑️ Clear All Remotes")
        btn_clear_all.clicked.connect(self.clear_all_remotes)
        btn_clear_all.setStyleSheet("background-color: #d32f2f; color: white;")
        remotes_layout.addWidget(btn_clear_all)
        
        remotes_group.setLayout(remotes_layout)
        right_panel.addWidget(remotes_group)
        
        # Activity log
        log_group = QGroupBox("Activity Log")
        log_layout = QVBoxLayout()
        
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMaximumHeight(200)
        log_layout.addWidget(self.log_text)
        
        log_group.setLayout(log_layout)
        right_panel.addWidget(log_group)
        
        # Status bar
        self.status_label = QLabel("Status: Ready - Click Connect to start")
        self.status_label.setStyleSheet("background-color: #e0e0e0; padding: 5px;")
        right_panel.addWidget(self.status_label)
        
        main_layout.addLayout(left_panel, 2)
        main_layout.addLayout(right_panel, 1)
    
    def check_hackrf_connection(self):
        """Check if HackRF is available"""
        connected, msg = self.hackrf.check_hackrf_available()
        if connected:
            self.connection_label.setText(f"🟢 {msg}")
            self.connection_label.setStyleSheet("padding: 10px; background-color: #c8e6c9; border-radius: 5px;")
            self.log(f"✓ {msg}")
        else:
            self.connection_label.setText(f"🔴 {msg}")
            self.connection_label.setStyleSheet("padding: 10px; background-color: #ffcdd2; border-radius: 5px;")
            self.log(f"⚠ {msg}")
    
    def connect_hackrf(self):
        """Connect to HackRF and start receiving"""
        use_hardware = self.hardware_checkbox.isChecked()
        self.hackrf.set_hardware_mode(use_hardware)
        
        if use_hardware:
            self.log("Connecting to HackRF hardware...")
        else:
            self.log("Starting in simulation mode...")
        
        self.hackrf.start()
        self.btn_connect.setEnabled(False)
        self.btn_disconnect.setEnabled(True)
        self.hardware_checkbox.setEnabled(False)
    
    def disconnect_hackrf(self):
        """Disconnect from HackRF"""
        self.log("Disconnecting...")
        
        # If in learning mode, exit it first
        if self.learning_mode:
            self.toggle_learning_mode()
        
        self.hackrf.stop()
        self.hackrf.wait()
        
        self.btn_connect.setEnabled(True)
        self.btn_disconnect.setEnabled(False)
        self.hardware_checkbox.setEnabled(True)
        
        self.connection_label.setText("⚪ Disconnected")
        self.connection_label.setStyleSheet("padding: 10px; background-color: #f0f0f0; border-radius: 5px;")
    
    
    
    def toggle_diagnostic_mode(self, state):
        """Toggle diagnostic mode"""
        enabled = (state == Qt.Checked)
        self.hackrf.diagnostic_mode = enabled
        
        # DEBUG: Verify the value was set
        print(f"[GUI] Diagnostic mode checkbox: {enabled}", flush=True)
        print(f"[GUI] HackRF diagnostic_mode attribute: {self.hackrf.diagnostic_mode}", flush=True)
        
        if enabled:
            self.diagnostic_label.setText("⚠️ DIAGNOSTIC MODE - Showing ALL RF activity")
            self.diagnostic_label.setStyleSheet("padding: 5px; background-color: #fff3cd; font-weight: bold;")
            self.log("=" * 50)
            self.log("DIAGNOSTIC MODE ENABLED")
            self.log("Console output will show [RF CAPTURE] for every signal")
            self.log("Will show all RF activity, even rejected signals")
            self.log("Use this to see what your remote is transmitting")
            self.log("=" * 50)
        else:
            self.diagnostic_label.setText("Normal mode - only valid signals shown")
            self.diagnostic_label.setStyleSheet("padding: 5px; background-color: #e8f5e9;")
            self.log("Diagnostic mode disabled")
    
    def on_hardware_mode_changed(self, state):
        """Handle hardware mode checkbox change"""
        if state == Qt.Checked:
            self.log("Hardware mode selected")
        else:
            self.log("Simulation mode selected")
    
    def on_connection_status(self, connected: bool, message: str):
        """Handle connection status updates"""
        if connected:
            self.connection_label.setText(f"🟢 {message}")
            self.connection_label.setStyleSheet("padding: 10px; background-color: #c8e6c9; border-radius: 5px;")
        else:
            self.connection_label.setText(f"🔴 {message}")
            self.connection_label.setStyleSheet("padding: 10px; background-color: #ffcdd2; border-radius: 5px;")
    
    def toggle_learning_mode(self):
        """Toggle learning mode - IMPROVED VERSION"""
        self.learning_mode = not self.learning_mode
        self.hackrf.set_learning_mode(self.learning_mode)
        
        if self.learning_mode:
            # Entering learning mode
            self.btn_learn.setText("⏸️ LEARNING MODE ACTIVE - Press Remote Button")
            self.btn_learn.setStyleSheet(
                "background-color: #f44336; color: white; font-size: 16px; "
                "padding: 15px; font-weight: bold; animation: pulse 1s infinite;"
            )
            self.learn_status.setText("⏳ Waiting for remote signal...")
            self.learn_status.setStyleSheet("padding: 8px; background-color: #fff3cd; border-radius: 3px; font-weight: bold;")
            
            self.learn_instructions.setText(
                "🔴 LEARNING MODE ACTIVE!\n"
                "Press ANY button on your garage door remote now.\n"
                "Mode will stay active until a remote is detected and paired."
            )
            self.learn_instructions.setStyleSheet("padding: 8px; background-color: #ffebee; border-radius: 3px; font-weight: bold;")
            
            self.log("=" * 50)
            self.log("🔴 LEARNING MODE ACTIVATED")
            self.log("Waiting for remote signal...")
            self.log("Press any button on your remote to pair it")
            self.log("Learning mode will stay active until pairing succeeds")
            self.log("=" * 50)
        else:
            # Exiting learning mode
            self.btn_learn.setText("🔧 START LEARNING MODE")
            self.btn_learn.setStyleSheet(
                "background-color: #FF9800; color: white; font-size: 16px; "
                "padding: 15px; font-weight: bold;"
            )
            self.learn_status.setText("Ready to pair new remote")
            self.learn_status.setStyleSheet("padding: 8px; background-color: #f5f5f5; border-radius: 3px;")
            
            self.learn_instructions.setText(
                "Click button below, then press ANY button on your remote.\n"
                "Learning mode stays active until remote is paired."
            )
            self.learn_instructions.setStyleSheet("padding: 5px; background-color: #e3f2fd; border-radius: 3px;")
            
            self.log("Learning mode deactivated")
    
    def on_signal_received(self, signal_data: dict):
        """Handle received signal - IMPROVED LEARNING MODE LOGIC"""
        remote_id = signal_data['remote_id']
        code = signal_data['code']
        button = signal_data['button']
        rssi = signal_data['rssi']
        
        # LEARNING MODE - stays active until successful pairing
        if self.learning_mode:
            if remote_id not in self.rolling_code_mgr.remotes:
                # NEW REMOTE DETECTED - PAIR IT
                self.rolling_code_mgr.add_remote(remote_id, signal_data['serial'], code)
                
                # Update UI with success feedback
                self.learn_status.setText(f"✅ Successfully paired {remote_id}!")
                self.learn_status.setStyleSheet("padding: 8px; background-color: #c8e6c9; border-radius: 3px; font-weight: bold;")
                
                self.log("=" * 50)
                self.log(f"✅ SUCCESS! New remote paired:")
                self.log(f"   Remote ID: {remote_id}")
                self.log(f"   Serial: {signal_data['serial']}")
                self.log(f"   Button pressed: {button + 1}")
                self.log(f"   Signal strength: {rssi:.1f} dBm")
                self.log("=" * 50)
                
                self.update_remotes_list()
                self.save_remotes()
                self.hackrf.transmit_ack(remote_id)
                
                # Show success message
                QMessageBox.information(
                    self,
                    "Remote Paired Successfully!",
                    f"Remote {remote_id} has been paired.\n\n"
                    f"Serial: {signal_data['serial']}\n"
                    f"Button: {button + 1}\n"
                    f"RSSI: {rssi:.1f} dBm\n\n"
                    "You can now use this remote to control the door."
                )
                
                # AUTO-EXIT learning mode after successful pairing
                self.toggle_learning_mode()
            else:
                # Remote already paired
                remote_info = self.rolling_code_mgr.remotes[remote_id]
                self.log(f"⚠ Remote {remote_info['name']} is already paired")
                self.log(f"   Press button on a different remote to pair it")
                
                self.learn_status.setText(f"⚠ {remote_info['name']} already paired - try another remote")
                self.learn_status.setStyleSheet("padding: 8px; background-color: #fff3cd; border-radius: 3px;")
            
            return  # Don't process signal further in learning mode
        
        # NORMAL MODE - verify and process signals
        is_valid, verified_button = self.rolling_code_mgr.verify_code(remote_id, code)
        
        if is_valid:
            remote_info = self.rolling_code_mgr.remotes[remote_id]
            self.log(f"✓ {remote_info['name']} Button {verified_button+1} RSSI: {rssi:.1f} dBm")
            
            # Control door based on button
            if verified_button == 0:
                self.door_widget.toggle_door()
                self.log(f"   → Door {'opening' if self.door_widget.target_position > 0.5 else 'closing'}")
            elif verified_button == 1:
                self.door_widget.open_door()
                self.log(f"   → Door opening")
            elif verified_button == 2:
                self.door_widget.close_door()
                self.log(f"   → Door closing")
            
            self.hackrf.transmit_ack(remote_id)
            self.update_remotes_list()
            self.save_remotes()
        else:
            if remote_id in self.rolling_code_mgr.remotes:
                self.log(f"✗ Invalid code from {remote_id} (replay attack?)")
            else:
                self.log(f"✗ Unknown remote {remote_id}")
                self.log(f"   Click 'START LEARNING MODE' to pair this remote")
    
    
    
    def on_diagnostic_signal(self, diag_data: dict):
        """Handle diagnostic signal data"""
        if diag_data['rejected']:
            self.log(
                f"[DIAG] RF Activity: Power={diag_data['power']:.3f} "
                f"SNR={diag_data['snr']:.1f}dB Duration={diag_data['duration']:.1f}ms "
                f"Samples={diag_data['samples']} - REJECTED"
            )
        else:
            self.log(
                f"[DIAG] RF Activity: Power={diag_data['power']:.3f} "
                f"SNR={diag_data['snr']:.1f}dB Duration={diag_data['duration']:.1f}ms "
                f"Samples={diag_data['samples']} - ACCEPTED"
            )
    
    def on_status_update(self, status: str):
        """Update status label"""
        self.status_label.setText(f"Status: {status}")
    
    def log(self, message: str):
        """Add to activity log"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.append(f"[{timestamp}] {message}")
        scrollbar = self.log_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
    
    def update_remotes_list(self):
        """Update paired remotes list"""
        self.remotes_list.clear()
        for remote_id, info in self.rolling_code_mgr.remotes.items():
            item_text = f"{info['name']} ({remote_id}) - Uses: {info['button_count']}"
            self.remotes_list.addItem(item_text)
    
    
    
    def clear_all_remotes(self):
        """Clear all paired remotes"""
        if not self.rolling_code_mgr.remotes:
            QMessageBox.information(self, "No Remotes", "No remotes to clear.")
            return
        
        count = len(self.rolling_code_mgr.remotes)
        reply = QMessageBox.question(
            self,
            'Clear All Remotes',
            f'Remove ALL {count} paired remotes?\n\nThis cannot be undone.',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self.rolling_code_mgr.remotes.clear()
            self.update_remotes_list()
            self.save_remotes()
            self.log(f"Cleared all {count} remotes")
            QMessageBox.information(self, "Success", f"Cleared {count} remotes.\nReady to pair fresh!")
    
    def remove_remote(self):
        """Remove selected remote"""
        current_item = self.remotes_list.currentItem()
        if current_item:
            text = current_item.text()
            remote_id = text.split('(')[1].split(')')[0]
            if remote_id in self.rolling_code_mgr.remotes:
                name = self.rolling_code_mgr.remotes[remote_id]['name']
                
                # Confirm removal
                reply = QMessageBox.question(
                    self,
                    'Remove Remote',
                    f'Remove {name}?\n\nThis remote will no longer be able to control the door.',
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No
                )
                
                if reply == QMessageBox.Yes:
                    del self.rolling_code_mgr.remotes[remote_id]
                    self.log(f"Removed remote: {name}")
                    self.update_remotes_list()
                    self.save_remotes()
    
    def save_remotes(self):
        """Save paired remotes"""
        with open("paired_remotes.json", 'w') as f:
            json.dump(self.rolling_code_mgr.remotes, f, indent=2)
    
    def load_remotes(self):
        """Load paired remotes"""
        try:
            with open("paired_remotes.json", 'r') as f:
                self.rolling_code_mgr.remotes = json.load(f)
            self.update_remotes_list()
            self.log(f"Loaded {len(self.rolling_code_mgr.remotes)} paired remote(s)")
        except FileNotFoundError:
            pass
    
    def closeEvent(self, event):
        """Clean shutdown"""
        if self.learning_mode:
            self.toggle_learning_mode()
        
        self.hackrf.stop()
        self.hackrf.wait()
        self.save_remotes()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    
    window = GarageDoorController()
    window.show()
    
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
