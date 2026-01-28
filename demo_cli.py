
"""
Command-line demo mode for testing without GUI
"""

import sys
import time
import json
import random
import hashlib
from pathlib import Path

# Import core components
sys.path.insert(0, str(Path(__file__).parent))
from garage_controller import RollingCodeManager, SignalDecoder
import numpy as np

class DemoMode:
    """Command-line demonstration of garage door controller"""
    
    def __init__(self):
        self.rcm = RollingCodeManager()
        self.decoder = SignalDecoder()
        self.door_position = 0.0  # 0.0 = closed, 1.0 = open
        self.running = True
        
    def print_banner(self):
        """Print welcome banner"""
        print("\n" + "=" * 70)
        print("  HACKRF GARAGE DOOR CONTROLLER - COMMAND LINE DEMO")
        print("=" * 70)
        print("\n  Simulating garage door opener with rolling code security")
        print("  Receiving on 315 MHz | Transmitting on 390 MHz")
        print("\n" + "=" * 70 + "\n")
    
    def print_door_state(self):
        """Print visual representation of door"""
        if self.door_position < 0.1:
            state = "CLOSED"
            symbol = "▓▓▓▓▓▓▓▓▓▓"
            color = "🔴"
        elif self.door_position > 0.9:
            state = "OPEN"
            symbol = "          "
            color = "🟢"
        else:
            state = "MOVING"
            symbol = "▓▓▓       "
            color = "🟡"
        
        print(f"\n  {color} Door Status: {state} [{int(self.door_position * 100)}%]")
        print(f"  ┌──────────┐")
        print(f"  │{symbol}│")
        print(f"  └──────────┘\n")
    
    def simulate_remote_signal(self):
        """Simulate receiving a signal from a remote"""
        # Generate random remote
        remote_num = random.choice([1, 1, 1, 2, 3])  # Bias toward remote 1
        remote_id = f"RMT-{remote_num:05X}"
        serial = f"{remote_num:05X}"
        button = random.randint(0, 2)
        
        # Generate rolling code
        if remote_id in self.rcm.remotes:
            code = self.rcm.get_next_code(remote_id)
        else:
            code = random.randint(1000, 9999)
        
        # Simulate RSSI
        rssi = random.uniform(-70, -40)
        
        return {
            'remote_id': remote_id,
            'serial': serial,
            'code': code,
            'button': button,
            'rssi': rssi,
            'timestamp': time.time()
        }
    
    def handle_signal(self, signal_data):
        """Process received signal"""
        remote_id = signal_data['remote_id']
        code = signal_data['code']
        button = signal_data['button']
        rssi = signal_data['rssi']
        
        print(f"📡 Signal detected:")
        print(f"   Remote: {remote_id}")
        print(f"   Button: {button + 1}")
        print(f"   Code: {code}")
        print(f"   RSSI: {rssi:.1f} dBm")
        
        # Check if remote is paired
        if remote_id not in self.rcm.remotes:
            print(f"   ❌ Unknown remote - not paired")
            return
        
        # Verify rolling code
        is_valid, verified_button = self.rcm.verify_code(remote_id, code)
        
        if is_valid:
            remote_info = self.rcm.remotes[remote_id]
            print(f"   ✅ Valid code from {remote_info['name']}")
            print(f"   📤 Sending ACK on 390 MHz")
            
            # Control door
            if verified_button == 0:  # Toggle
                if self.door_position < 0.5:
                    self.door_position = 1.0
                    print(f"   🚪 Opening door...")
                else:
                    self.door_position = 0.0
                    print(f"   🚪 Closing door...")
            elif verified_button == 1:  # Open
                self.door_position = 1.0
                print(f"   🚪 Opening door...")
            elif verified_button == 2:  # Close
                self.door_position = 0.0
                print(f"   🚪 Closing door...")
        else:
            print(f"   ❌ Invalid rolling code (replay attack?)")
    
    def pair_remote(self, signal_data):
        """Pair a new remote"""
        remote_id = signal_data['remote_id']
        
        if remote_id in self.rcm.remotes:
            print(f"   ⚠️  Remote {remote_id} already paired")
            return
        
        self.rcm.add_remote(
            remote_id,
            signal_data['serial'],
            signal_data['code']
        )
        
        print(f"   ✅ Successfully paired {remote_id}")
        print(f"   📤 Sending pairing ACK on 390 MHz")
    
    def list_remotes(self):
        """List all paired remotes"""
        if not self.rcm.remotes:
            print("  No remotes paired")
            return
        
        print("\n  📋 Paired Remotes:")
        print("  " + "-" * 66)
        
        for remote_id, info in self.rcm.remotes.items():
            print(f"  {info['name']:15} | {remote_id:12} | "
                  f"Activations: {info['button_count']:3} | "
                  f"Paired: {info['paired_time'][:10]}")
        
        print("  " + "-" * 66)
    
    def run_demo(self):
        """Run interactive demo"""
        self.print_banner()
        
        print("  Starting demo mode...")
        print("  Simulating remote signals every 3 seconds")
        print("  Press Ctrl+C to exit\n")
        
        # Initial state
        self.print_door_state()
        
        # Pair some initial remotes
        print("  🔧 LEARNING MODE: Pairing initial remotes...\n")
        
        for i in range(3):
            signal = self.simulate_remote_signal()
            print(f"📡 Signal detected during learning:")
            print(f"   Remote: {signal['remote_id']}")
            self.pair_remote(signal)
            time.sleep(0.5)
        
        print("\n  ✅ Learning mode complete")
        self.list_remotes()
        
        # Main loop
        print("\n  🎮 Entering normal operation mode...\n")
        
        cycle = 0
        try:
            while self.running:
                time.sleep(3)
                
                cycle += 1
                print(f"\n{'=' * 70}")
                print(f"  Cycle #{cycle}")
                print('=' * 70)
                
                # Simulate remote button press
                signal = self.simulate_remote_signal()
                self.handle_signal(signal)
                
                # Show door state
                time.sleep(0.5)
                self.print_door_state()
                
                # Periodically show paired remotes
                if cycle % 5 == 0:
                    self.list_remotes()
        
        except KeyboardInterrupt:
            print("\n\n  🛑 Demo stopped by user")
            print("\n  Final Statistics:")
            self.list_remotes()
            self.print_door_state()
            print("  " + "=" * 70 + "\n")


def main():
    """Main entry point for demo"""
    demo = DemoMode()
    demo.run_demo()


if __name__ == '__main__':
    main()
