#!/usr/bin/env python3
"""Add exception handling around decoder call"""

with open('/home/montjac/garage_remote/garage_controller.py', 'r') as f:
    content = f.read()

# Wrap the decoder call in try/except
old_code = '''                # Decode signal
                decoded = self.decoder.decode_ook_signal(samples, self.sample_rate, debug=self.diagnostic_mode)
                
                # DEBUG: Show what decoder returned
                if self.diagnostic_mode:
                    print(f"[POST-DECODE] Decoder returned: {decoded}", flush=True)'''

new_code = '''                # Decode signal with exception handling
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
                    decoded = None'''

content = content.replace(old_code, new_code)

with open('/home/montjac/garage_remote/garage_controller.py', 'w') as f:
    f.write(content)

print("Added exception handling around decoder call")
