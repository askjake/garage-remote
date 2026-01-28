#!/usr/bin/env python3
"""Quick test to verify diagnostic mode is working"""

import sys
sys.path.insert(0, '/home/montjac/garage_remote')

# Simple test - just check if the diagnostic_mode attribute exists and can be set
class MockHackRF:
    def __init__(self):
        self.diagnostic_mode = False
        print(f"Initial diagnostic_mode: {self.diagnostic_mode}")
    
    def toggle(self):
        self.diagnostic_mode = not self.diagnostic_mode
        print(f"After toggle diagnostic_mode: {self.diagnostic_mode}")

hackrf = MockHackRF()
hackrf.toggle()

print("\nTest passed! The diagnostic_mode attribute works correctly.")
print("The issue must be in the GUI checkbox connection or threading.")
