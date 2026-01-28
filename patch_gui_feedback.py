#!/usr/bin/env python3
"""Add GUI feedback for diagnostic mode status"""

# Read the file
with open('/home/montjac/garage_remote/garage_controller.py', 'r') as f:
    content = f.read()

# Find the toggle_diagnostic_mode function and add a status check
old_code = '''    def toggle_diagnostic_mode(self, state):
        """Toggle diagnostic mode"""
        enabled = (state == Qt.Checked)
        self.hackrf.diagnostic_mode = enabled
        
        if enabled:
            self.diagnostic_label.setText("⚠️ DIAGNOSTIC MODE - Showing ALL RF activity")
            self.diagnostic_label.setStyleSheet("padding: 5px; background-color: #fff3cd; font-weight: bold;")
            self.log("=" * 50)
            self.log("DIAGNOSTIC MODE ENABLED")'''

new_code = '''    def toggle_diagnostic_mode(self, state):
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
            self.log("Console output will show [RF CAPTURE] for every signal")'''

content = content.replace(old_code, new_code)

# Write back
with open('/home/montjac/garage_remote/garage_controller.py', 'w') as f:
    f.write(content)

print("✅ Added GUI feedback for diagnostic mode toggle")
print("\nNow when you check the Diagnostic Mode checkbox, you'll see:")
print("  - [GUI] messages in console showing the checkbox state")
print("  - Message in GUI log about console output")
