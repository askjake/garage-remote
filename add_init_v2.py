#!/usr/bin/env python3
"""Add [INIT] message at start of receive loop"""

with open('/home/montjac/garage_remote/garage_controller.py', 'r') as f:
    content = f.read()

# Add [INIT] message right after "while self.running and self.hackrf_process:"
old_code = '''        while self.running and self.hackrf_process:
            try:'''

new_code = '''        while self.running and self.hackrf_process:
            # DEBUG: Print diagnostic mode status on first iteration
            if not hasattr(self, '_debug_printed'):
                print(f"[INIT] Diagnostic mode: {self.diagnostic_mode}", flush=True)
                print(f"[INIT] Sample rate: {self.sample_rate}", flush=True)
                self._debug_printed = True
            
            try:'''

content = content.replace(old_code, new_code)

with open('/home/montjac/garage_remote/garage_controller.py', 'w') as f:
    f.write(content)

print("✅ Added [INIT] message at start of receive loop")
