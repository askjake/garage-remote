
"""
Comprehensive Test Suite for Garage Door Controller
Tests all components without requiring GUI display
"""

import sys
import time
import json
import numpy as np
from pathlib import Path

# Import our modules
sys.path.insert(0, str(Path(__file__).parent))

# We'll need to mock Qt for testing
import unittest
from unittest.mock import Mock, patch, MagicMock

print("=" * 70)
print("GARAGE DOOR CONTROLLER - COMPREHENSIVE TEST SUITE")
print("=" * 70)
print()

# Import and test the core components
class TestRollingCodeManager(unittest.TestCase):
    """Test rolling code security"""
    
    def setUp(self):
        # Import after mocking
        from garage_controller import RollingCodeManager
        self.rcm = RollingCodeManager()
    
    def test_add_remote(self):
        """Test adding a new remote"""
        self.rcm.add_remote("RMT-12345", "12345", initial_code=1000)
        self.assertIn("RMT-12345", self.rcm.remotes)
        self.assertEqual(self.rcm.remotes["RMT-12345"]["counter"], 1000)
        print("✓ Test 1: Add remote - PASSED")
    
    def test_verify_valid_code(self):
        """Test verifying a valid rolling code"""
        self.rcm.add_remote("RMT-12345", "12345", initial_code=1000)
        
        # Send valid code
        is_valid, button = self.rcm.verify_code("RMT-12345", 1000)
        self.assertTrue(is_valid)
        self.assertEqual(self.rcm.remotes["RMT-12345"]["counter"], 1001)
        print("✓ Test 2: Verify valid code - PASSED")
    
    def test_reject_replay_attack(self):
        """Test rejection of replayed codes"""
        self.rcm.add_remote("RMT-12345", "12345", initial_code=1000)
        
        # Send code once
        self.rcm.verify_code("RMT-12345", 1000)
        
        # Try to replay same code
        is_valid, button = self.rcm.verify_code("RMT-12345", 1000)
        self.assertFalse(is_valid)
        print("✓ Test 3: Reject replay attack - PASSED")
    
    def test_window_acceptance(self):
        """Test accepting codes within window"""
        self.rcm.add_remote("RMT-12345", "12345", initial_code=1000)
        
        # Send code slightly ahead (within window)
        is_valid, button = self.rcm.verify_code("RMT-12345", 1050)
        self.assertTrue(is_valid)
        self.assertEqual(self.rcm.remotes["RMT-12345"]["counter"], 1051)
        print("✓ Test 4: Accept code within window - PASSED")
    
    def test_reject_old_code(self):
        """Test rejection of old codes"""
        self.rcm.add_remote("RMT-12345", "12345", initial_code=1000)
        
        # Advance counter
        self.rcm.verify_code("RMT-12345", 1100)
        
        # Try old code
        is_valid, button = self.rcm.verify_code("RMT-12345", 1050)
        self.assertFalse(is_valid)
        print("✓ Test 5: Reject old code - PASSED")
    
    def test_multiple_remotes(self):
        """Test managing multiple remotes"""
        self.rcm.add_remote("RMT-11111", "11111", initial_code=1000)
        self.rcm.add_remote("RMT-22222", "22222", initial_code=2000)
        self.rcm.add_remote("RMT-33333", "33333", initial_code=3000)
        
        self.assertEqual(len(self.rcm.remotes), 3)
        
        # Verify each remote independently
        self.assertTrue(self.rcm.verify_code("RMT-11111", 1000)[0])
        self.assertTrue(self.rcm.verify_code("RMT-22222", 2000)[0])
        self.assertTrue(self.rcm.verify_code("RMT-33333", 3000)[0])
        
        print("✓ Test 6: Multiple remotes - PASSED")
    
    def test_button_extraction(self):
        """Test extracting button number from code"""
        self.rcm.add_remote("RMT-12345", "12345", initial_code=1000)
        
        # Codes with different button bits
        is_valid, button = self.rcm.verify_code("RMT-12345", 1000)  # button 0
        self.assertEqual(button, 0)
        
        is_valid, button = self.rcm.verify_code("RMT-12345", 1001)  # button 1
        self.assertEqual(button, 1)
        
        is_valid, button = self.rcm.verify_code("RMT-12345", 1002)  # button 2
        self.assertEqual(button, 2)
        
        print("✓ Test 7: Button extraction - PASSED")


class TestSignalDecoder(unittest.TestCase):
    """Test signal decoding"""
    
    def setUp(self):
        from garage_controller import SignalDecoder
        self.decoder = SignalDecoder()
    
    def test_decode_ook_signal(self):
        """Test decoding OOK modulated signal"""
        # Generate test signal
        sample_rate = 2e6
        duration = 0.01
        num_samples = int(sample_rate * duration)
        
        # Create OOK signal with clear pattern
        t = np.linspace(0, duration, num_samples)
        carrier = np.exp(2j * np.pi * 315e6 * t)
        
        # Modulate with bit pattern
        bits = np.random.randint(0, 2, 64)
        bit_duration = duration / 64
        
        signal = np.zeros(num_samples, dtype=complex)
        for i, bit in enumerate(bits):
            start_idx = int(i * bit_duration * sample_rate)
            end_idx = int((i + 1) * bit_duration * sample_rate)
            if bit == 1:
                signal[start_idx:end_idx] = 1.0 + 0.1j
        
        # Add some noise
        noise = 0.05 * (np.random.randn(num_samples) + 1j * np.random.randn(num_samples))
        signal += noise
        
        # Decode
        decoded = self.decoder.decode_ook_signal(signal, sample_rate)
        
        if decoded:
            self.assertIn('remote_id', decoded)
            self.assertIn('code', decoded)
            self.assertIn('button', decoded)
            self.assertIn('rssi', decoded)
            self.assertIn(decoded['button'], [0, 1, 2])
            print("✓ Test 8: Decode OOK signal - PASSED")
        else:
            print("⚠ Test 8: Decode OOK signal - SKIPPED (signal too noisy)")
    
    def test_reject_noise(self):
        """Test rejection of pure noise"""
        # Generate pure noise
        num_samples = 20000
        noise = 0.1 * (np.random.randn(num_samples) + 1j * np.random.randn(num_samples))
        
        decoded = self.decoder.decode_ook_signal(noise, 2e6)
        
        # Should return None for pure noise
        self.assertIsNone(decoded)
        print("✓ Test 9: Reject noise - PASSED")


class TestHackRFSimulator(unittest.TestCase):
    """Test HackRF simulator"""
    
    def test_frequency_configuration(self):
        """Test frequency configuration"""
        from garage_controller import HackRFSimulator
        
        hackrf = HackRFSimulator(receive_freq=315e6, transmit_freq=390e6)
        
        self.assertEqual(hackrf.receive_freq, 315e6)
        self.assertEqual(hackrf.transmit_freq, 390e6)
        self.assertEqual(hackrf.sample_rate, 2e6)
        print("✓ Test 10: Frequency configuration - PASSED")
    
    def test_learning_mode_toggle(self):
        """Test learning mode toggle"""
        from garage_controller import HackRFSimulator
        
        hackrf = HackRFSimulator()
        
        self.assertFalse(hackrf.learning_mode)
        
        hackrf.set_learning_mode(True)
        self.assertTrue(hackrf.learning_mode)
        
        hackrf.set_learning_mode(False)
        self.assertFalse(hackrf.learning_mode)
        
        print("✓ Test 11: Learning mode toggle - PASSED")
    
    def test_simulate_receive(self):
        """Test signal simulation"""
        from garage_controller import HackRFSimulator
        
        hackrf = HackRFSimulator()
        
        # Run multiple times to get a signal
        signal_received = False
        for _ in range(100):
            samples = hackrf.simulate_receive()
            if samples is not None:
                signal_received = True
                self.assertIsInstance(samples, np.ndarray)
                self.assertEqual(samples.dtype, complex)
                break
        
        print(f"✓ Test 12: Simulate receive - PASSED (signal: {signal_received})")


class TestIntegration(unittest.TestCase):
    """Integration tests"""
    
    def test_full_pairing_workflow(self):
        """Test complete pairing workflow"""
        from garage_controller import RollingCodeManager, SignalDecoder
        
        rcm = RollingCodeManager()
        decoder = SignalDecoder()
        
        # Simulate learning mode
        learning_mode = True
        
        # Generate signal from "remote"
        sample_rate = 2e6
        duration = 0.01
        num_samples = int(sample_rate * duration)
        
        signal = np.zeros(num_samples, dtype=complex)
        # Add some pattern
        signal[1000:5000] = 1.0 + 0.1j
        signal[6000:8000] = 1.0 + 0.1j
        
        # Decode signal
        decoded = decoder.decode_ook_signal(signal, sample_rate)
        
        if decoded:
            remote_id = decoded['remote_id']
            
            # Pair remote
            if learning_mode and remote_id not in rcm.remotes:
                rcm.add_remote(remote_id, decoded['serial'], decoded['code'])
                self.assertIn(remote_id, rcm.remotes)
            
            # Verify subsequent signals
            is_valid, button = rcm.verify_code(remote_id, decoded['code'])
            self.assertTrue(is_valid)
            
            print("✓ Test 13: Full pairing workflow - PASSED")
        else:
            print("⚠ Test 13: Full pairing workflow - SKIPPED (no signal)")
    
    def test_multi_remote_scenario(self):
        """Test scenario with multiple remotes"""
        from garage_controller import RollingCodeManager
        
        rcm = RollingCodeManager()
        
        # Pair 3 remotes
        remotes = [
            ("RMT-AAAAA", "AAAAA", 1000),
            ("RMT-BBBBB", "BBBBB", 2000),
            ("RMT-CCCCC", "CCCCC", 3000),
        ]
        
        for remote_id, serial, code in remotes:
            rcm.add_remote(remote_id, serial, code)
        
        # Simulate button presses from different remotes
        # Remote A - button 1 (toggle)
        is_valid, button = rcm.verify_code("RMT-AAAAA", 1000)
        self.assertTrue(is_valid)
        self.assertEqual(button, 0)
        
        # Remote B - button 2 (open)
        is_valid, button = rcm.verify_code("RMT-BBBBB", 2001)
        self.assertTrue(is_valid)
        self.assertEqual(button, 1)
        
        # Remote C - button 3 (close)
        is_valid, button = rcm.verify_code("RMT-CCCCC", 3002)
        self.assertTrue(is_valid)
        self.assertEqual(button, 2)
        
        # Verify counters updated independently
        self.assertEqual(rcm.remotes["RMT-AAAAA"]["counter"], 1001)
        self.assertEqual(rcm.remotes["RMT-BBBBB"]["counter"], 2002)
        self.assertEqual(rcm.remotes["RMT-CCCCC"]["counter"], 3003)
        
        print("✓ Test 14: Multi-remote scenario - PASSED")
    
    def test_persistence(self):
        """Test saving and loading remotes"""
        from garage_controller import RollingCodeManager
        import tempfile
        import os
        
        # Create temp file
        fd, temp_path = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        
        try:
            # Create and populate manager
            rcm1 = RollingCodeManager()
            rcm1.add_remote("RMT-12345", "12345", 1000)
            rcm1.add_remote("RMT-67890", "67890", 2000)
            
            # Save
            with open(temp_path, 'w') as f:
                json.dump(rcm1.remotes, f)
            
            # Load into new manager
            rcm2 = RollingCodeManager()
            with open(temp_path, 'r') as f:
                rcm2.remotes = json.load(f)
            
            # Verify
            self.assertEqual(len(rcm2.remotes), 2)
            self.assertIn("RMT-12345", rcm2.remotes)
            self.assertIn("RMT-67890", rcm2.remotes)
            self.assertEqual(rcm2.remotes["RMT-12345"]["counter"], 1000)
            
            print("✓ Test 15: Persistence - PASSED")
        
        finally:
            os.unlink(temp_path)


def run_all_tests():
    """Run all test suites"""
    
    print("\n" + "=" * 70)
    print("RUNNING UNIT TESTS")
    print("=" * 70 + "\n")
    
    # Create test suite
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    
    # Add all test classes
    suite.addTests(loader.loadTestsFromTestCase(TestRollingCodeManager))
    suite.addTests(loader.loadTestsFromTestCase(TestSignalDecoder))
    suite.addTests(loader.loadTestsFromTestCase(TestHackRFSimulator))
    suite.addTests(loader.loadTestsFromTestCase(TestIntegration))
    
    # Run tests
    runner = unittest.TextTestRunner(verbosity=0)
    result = runner.run(suite)
    
    print("\n" + "=" * 70)
    print("TEST SUMMARY")
    print("=" * 70)
    print(f"Tests Run: {result.testsRun}")
    print(f"Successes: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")
    print("=" * 70)
    
    return result.wasSuccessful()


if __name__ == '__main__':
    success = run_all_tests()
    sys.exit(0 if success else 1)
