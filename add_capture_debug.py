#!/usr/bin/env python3
"""Add debug to show ALL captures, even below threshold"""

with open('/home/montjac/garage_remote/garage_controller.py', 'r') as f:
    content = f.read()

# Find the power calculation and add debug BEFORE any threshold check
old_code = '''                # Only process if there's significant activity
                power = np.mean(np.abs(samples))

                # VERBOSE DEBUG - Print ALL RF activity immediately
                if self.diagnostic_mode:
                    print(f"[RF CAPTURE] Power={power:.3f} Samples={len(samples)}", flush=True)'''

new_code = '''                # Only process if there's significant activity
                power = np.mean(np.abs(samples))

                # VERBOSE DEBUG - Print ALL RF activity immediately (even weak signals)
                if self.diagnostic_mode:
                    print(f"[RF CAPTURE] Power={power:.3f} Samples={len(samples)}", flush=True)
                
                # Skip decoding if power is too low (just noise)
                if power < 0.045:
                    if self.diagnostic_mode:
                        print(f"[SKIP] Power too low ({power:.3f} < 0.045) - skipping decode", flush=True)
                    continue'''

content = content.replace(old_code, new_code)

with open('/home/montjac/garage_remote/garage_controller.py', 'w') as f:
    f.write(content)

print("✅ Added capture debug with skip notification")
