
import subprocess
import sys

# Install required packages
packages = [
    'numpy',
    'PyQt5',
    'scipy',
]

for package in packages:
    print(f"Installing {package}...")
    subprocess.check_call([sys.executable, '-m', 'pip', 'install', package])

print("\nAll dependencies installed successfully!")
