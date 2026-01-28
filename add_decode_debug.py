#!/usr/bin/env python3
"""Add debug output BEFORE calling decode_ook_signal"""

with open('/home/montjac/garage_remote/garage_controller.py', 'r') as f:
    content = f.read()

# Add debug output before the decode call
old_code = '''                # VERBOSE DEBUG - Print ALL RF activity immediately
                if self.diagnostic_mode:
                    print(f"[RF CAPTURE] Power={power:.3f} Samples={len(samples)}", flush=True)
                
                # Decode signal
                decoded = self.decoder.decode_ook_signal(samples, self.sample_rate, debug=self.diagnostic_mode)'''

new_code = '''                # VERBOSE DEBUG - Print ALL RF activity immediately
                if self.diagnostic_mode:
                    print(f"[RF CAPTURE] Power={power:.3f} Samples={len(samples)}", flush=True)
                
                # DEBUG: Verify diagnostic_mode before calling decoder
                if self.diagnostic_mode:
                    print(f"[PRE-DECODE] About to call decoder with debug={self.diagnostic_mode}", flush=True)
                
                # Decode signal
                decoded = self.decoder.decode_ook_signal(samples, self.sample_rate, debug=self.diagnostic_mode)
                
                # DEBUG: Show what decoder returned
                if self.diagnostic_mode:
                    print(f"[POST-DECODE] Decoder returned: {decoded}", flush=True)'''

content = content.replace(old_code, new_code)

with open('/home/montjac/garage_remote/garage_controller.py', 'w') as f:
    f.write(content)

print("✅ Added pre/post decode debug output")
