#!/data/data/com.termux/files/usr/bin/bash
# ============================================================
# Remote Door System - Termux Setup Script
# Run this on your Android phone inside Termux to set up
# the phone client.
#
# Usage:
#   chmod +x setup_termux.sh
#   ./setup_termux.sh
# ============================================================

set -e

echo "============================================"
echo " Remote Door System - Termux Setup"
echo "============================================"
echo ""

# ---- Step 1: Update packages ----
echo "[1/6] Updating package lists..."
pkg update -y && pkg upgrade -y
echo "  Done."
echo ""

# ---- Step 2: Install Python ----
echo "[2/6] Installing Python..."
pkg install python -y
echo "  Done."
echo ""

# ---- Step 3: Install Termux:API ----
echo "[3/6] Installing Termux:API..."
echo ""
echo "  NOTE: You need the Termux:API app installed FIRST."
echo "  Download from F-Droid (NOT Google Play):"
echo "  https://f-droid.org/packages/com.termux.api/"
echo ""
echo "  Have you installed Termux:API app? (y/n)"
read -r answer
if [ "$answer" != "y" ] && [ "$answer" != "Y" ]; then
    echo "  Please install Termux:API app and run this script again."
    exit 1
fi

pkg install termux-api -y
echo "  Done."
echo ""

# ---- Step 4: Test camera ----
echo "[4/6] Testing camera..."
if termux-camera-photo -c 0 /tmp/test_camera.jpg 2>/dev/null; then
    if [ -f /tmp/test_camera.jpg ] && [ -s /tmp/test_camera.jpg ]; then
        echo "  Camera works! Test photo saved to /tmp/test_camera.jpg"
        rm -f /tmp/test_camera.jpg
    else
        echo "  Camera produced empty file. Check permissions."
    fi
else
    echo "  Camera test failed. Make sure:"
    echo "    - Termux:API app is installed"
    echo "    - Camera permission granted to Termux:API"
    echo "    - You ran 'termux-setup-storage'"
fi
echo ""

# ---- Step 5: Install Python dependencies ----
echo "[5/6] Installing Python dependencies..."
pip install -r requirements_phone.txt
echo "  Done."
echo ""

# ---- Step 6: Create config ----
echo "[6/6] Setting up configuration..."

CONFIG_DIR="$HOME/.config/remotedoor"
mkdir -p "$CONFIG_DIR"

if [ ! -f "$CONFIG_DIR/config.json" ]; then
    echo ""
    echo "  Enter your PC server's IP address (e.g., 172.18.1.100):"
    read -r server_ip
    echo ""
    echo "  Enter the auth key (must match server config):"
    read -r auth_key
    echo ""
    echo "  Camera: 0 = back camera, 1 = front/selfie camera"
    echo "  Which camera to use? [0/1]:"
    read -r camera_id

    cat > "$CONFIG_DIR/config.json" << EOFCFG
{
    "server_host": "${server_ip}",
    "server_port": 8765,
    "auth_key": "${auth_key}",
    "camera_id": ${camera_id:-0},
    "capture_timeout_seconds": 10,
    "reconnect_max_retries": 5,
    "reconnect_base_delay": 1.0
}
EOFCFG
    echo "  Config saved to $CONFIG_DIR/config.json"
else
    echo "  Config file already exists at $CONFIG_DIR/config.json"
    echo "  To reconfigure, delete it and run this script again."
fi
echo ""

echo "============================================"
echo " Setup Complete!"
echo ""
echo " To run the phone client:"
echo "   cd ~/remoteDoor/phone_client"
echo "   python main.py"
echo ""
echo " Make sure the PC server is running first:"
echo "   cd remoteDoor"
echo "   python -m pc_server.main"
echo "============================================"
