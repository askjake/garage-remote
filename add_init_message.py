#!/usr/bin/env python3
"""Add [INIT] diagnostic message to receive_from_hardware"""

with open('/home/montjac/garage_remote/garage_controller.py', 'r') as f:
    lines = f.readlines()

# Find the receive_from_hardware function
new_lines = []
for i, line in enumerate(lines):
    new_lines.append(line)
    
    # Add [INIT] check right after the function definition
    if 'def receive_from_hardware(self, samples):' in line:
        # Add the debug check
        new_lines.append('        # DEBUG: Print diagnostic mode status on first call\n')
        new_lines.append('        if not hasattr(self, "_debug_printed"):\n')
        new_lines.append('            print(f"[INIT] Diagnostic mode: {self.diagnostic_mode}", flush=True)\n')
        new_lines.append('            self._debug_printed = True\n')
        new_lines.append('\n')

with open('/home/montjac/garage_remote/garage_controller.py', 'w') as f:
    f.writelines(new_lines)

print("✅ Added [INIT] diagnostic message")
