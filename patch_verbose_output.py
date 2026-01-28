#!/usr/bin/env python3
"""Patch to add forced stdout flushing for immediate console output"""

import sys

# Read the file
with open('/home/montjac/garage_remote/garage_controller.py', 'r') as f:
    content = f.read()

# Replace print statements with print + flush
replacements = [
    ('print(f"[RF CAPTURE] Power={power:.3f} Samples={len(samples)}")',
     'print(f"[RF CAPTURE] Power={power:.3f} Samples={len(samples)}", flush=True)'),
    
    ('print(f"[DECODE ✓] Success")',
     'print(f"[DECODE ✓] Success", flush=True)'),
    
    ('print(f"[DECODE ✗] Rejected")',
     'print(f"[DECODE ✗] Rejected", flush=True)'),
    
    ('print(f"[DEBUG] Starting decode with {len(samples)} samples")',
     'print(f"[DEBUG] Starting decode with {len(samples)} samples", flush=True)'),
]

for old, new in replacements:
    content = content.replace(old, new)

# Also add a test print at the start of receive_from_hardware
content = content.replace(
    'def receive_from_hardware(self, samples):',
    '''def receive_from_hardware(self, samples):
        # DEBUG: Print diagnostic mode status on first call
        if not hasattr(self, '_debug_printed'):
            print(f"[INIT] Diagnostic mode: {self.diagnostic_mode}", flush=True)
            self._debug_printed = True
        '''
)

# Write back
with open('/home/montjac/garage_remote/garage_controller.py', 'w') as f:
    f.write(content)

print("✅ Patched garage_controller.py with forced stdout flushing")
print("✅ Added diagnostic mode status check")
print("\nNow run: python garage_controller.py")
print("You should see [INIT] message showing diagnostic mode status")
