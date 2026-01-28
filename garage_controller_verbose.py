# This is a patch to add IMMEDIATE console output for ALL RF activity
# Insert this code into the receive_from_hardware function

# BEFORE the decode attempt, add this:
if self.diagnostic_mode:
    print(f"[RF DETECTED] Power={power:.3f} Samples={len(samples)} - Processing...")

# Then do the decode
decoded = self.decoder.decode_ook_signal(samples, self.sample_rate, debug=self.diagnostic_mode)

# AFTER decode, always show result if diagnostic mode
if self.diagnostic_mode:
    if decoded:
        print(f"[DECODE SUCCESS] {decoded}")
    else:
        print(f"[DECODE FAILED] Signal rejected by decoder")
