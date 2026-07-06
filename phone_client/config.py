"""
Phone client configuration.
Loads from ~/.config/remotedoor/config.json with sensible defaults.
"""
import json
import os
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class PhoneConfig:
    server_host: str = "172.18.1.100"
    server_port: int = 8765
    auth_key: str = "change-this-to-a-random-string-2024"
    camera_id: int = 0
    capture_timeout_seconds: int = 10
    reconnect_max_retries: int = 5
    reconnect_base_delay: float = 1.0


def load_config(config_path: str | None = None) -> PhoneConfig:
    """Load phone client config from JSON file."""
    if config_path is None:
        config_path = os.path.expanduser("~/.config/remotedoor/config.json")

    config = PhoneConfig()

    try:
        path = Path(config_path)
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)

            # Map JSON keys (snake_case) to dataclass fields
            field_map = {
                "server_host": "server_host",
                "server_port": "server_port",
                "auth_key": "auth_key",
                "camera_id": "camera_id",
                "capture_timeout_seconds": "capture_timeout_seconds",
                "reconnect_max_retries": "reconnect_max_retries",
                "reconnect_base_delay": "reconnect_base_delay",
            }

            for json_key, field_name in field_map.items():
                if json_key in data:
                    setattr(config, field_name, data[json_key])
    except (json.JSONDecodeError, IOError) as e:
        print(f"Warning: Could not load config: {e}. Using defaults.")

    # Environment variable overrides
    env_map = {
        "DOOR_SERVER_HOST": "server_host",
        "DOOR_SERVER_PORT": "server_port",
        "DOOR_AUTH_KEY": "auth_key",
        "CAMERA_ID": "camera_id",
    }
    for env_var, field_name in env_map.items():
        val = os.environ.get(env_var)
        if val is not None:
            if field_name in ("server_port", "camera_id"):
                val = int(val)
            setattr(config, field_name, val)

    return config


def save_default_config():
    """Create a default config file if none exists."""
    config_dir = os.path.expanduser("~/.config/remotedoor")
    config_file = os.path.join(config_dir, "config.json")

    if os.path.exists(config_file):
        return

    os.makedirs(config_dir, exist_ok=True)

    default = {
        "server_host": "172.18.1.100",
        "server_port": 8765,
        "auth_key": "change-this-to-a-random-string-2024",
        "camera_id": 0,
        "capture_timeout_seconds": 10,
        "reconnect_max_retries": 5,
        "reconnect_base_delay": 1.0,
    }

    with open(config_file, "w", encoding="utf-8") as f:
        json.dump(default, f, indent=2)
    print(f"Default config created at {config_file}")
    print("Please edit this file with your server's IP and auth key.")
