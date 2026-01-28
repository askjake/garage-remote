#!/usr/bin/env python3
"""Remove the continue statement that skips weak signals"""

with open('/home/montjac/garage_remote/garage_controller.py', 'r') as f:
    content = f.read()

# Remove the skip/continue logic - just comment it out
content = content.replace(
    '                # Skip decoding if power is too low (just noise)\n'
    '                if power < 0.045:\n'
    '                    if self.diagnostic_mode:\n'
    '                        print(f"[SKIP] Power too low ({power:.3f} < 0.045) - skipping decode", flush=True)\n'
    '                    continue',
    '                # Note: Processing ALL signals to see what is happening'
)

with open('/home/montjac/garage_remote/garage_controller.py', 'w') as f:
    f.write(content)

print("Done - removed skip/continue")
