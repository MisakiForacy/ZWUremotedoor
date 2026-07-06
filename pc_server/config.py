"""
Server configuration loader.
Reads config/server_config.yaml and provides typed access.
Environment variables override config file values.
"""
import os
import yaml
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class ServerConfig:
    host: str = "0.0.0.0"
    port: int = 8765


@dataclass
class AuthConfig:
    secret_key: str = "change-me"


@dataclass
class DoorConfig:
    base_url: str = "http://172.18.1.70:9090"
    api_endpoint: str = ""
    jwt_token: str = ""
    request_timeout_seconds: int = 5
    retry_count: int = 1
    debounce_seconds: int = 3


@dataclass
class FaceRecognitionConfig:
    tolerance: float = 0.5
    model: str = "hog"
    min_face_height_px: int = 80
    image_max_width: int = 800
    registration_photo_count: int = 3


@dataclass
class StorageConfig:
    faces_file: str = "faces.json"
    backup_enabled: bool = True
    max_faces_per_person: int = 10


@dataclass
class LoggingConfig:
    level: str = "INFO"
    file: str = "server.log"
    max_size_mb: int = 10


@dataclass
class AppConfig:
    server: ServerConfig = field(default_factory=ServerConfig)
    auth: AuthConfig = field(default_factory=AuthConfig)
    door: DoorConfig = field(default_factory=DoorConfig)
    face_recognition: FaceRecognitionConfig = field(default_factory=FaceRecognitionConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)


def load_config(config_path: str | None = None) -> AppConfig:
    """Load configuration from YAML file, with env var overrides."""
    if config_path is None:
        # Default: look in config/ directory relative to project root
        project_root = Path(__file__).parent.parent
        config_path = project_root / "config" / "server_config.yaml"
    else:
        config_path = Path(config_path)

    config = AppConfig()

    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f)

        if raw is None:
            return config

        # Parse each section
        if "server" in raw:
            config.server = ServerConfig(**raw["server"])

        if "auth" in raw:
            config.auth = AuthConfig(**raw["auth"])

        if "door" in raw:
            config.door = DoorConfig(**raw["door"])

        if "face_recognition" in raw:
            config.face_recognition = FaceRecognitionConfig(**raw["face_recognition"])

        if "storage" in raw:
            config.storage = StorageConfig(**raw["storage"])

        if "logging" in raw:
            config.logging = LoggingConfig(**raw["logging"])

    # Environment variable overrides
    env_overrides = {
        "DOOR_BASE_URL": ("door", "base_url"),
        "DOOR_API_ENDPOINT": ("door", "api_endpoint"),
        "DOOR_JWT_TOKEN": ("door", "jwt_token"),
        "AUTH_SECRET_KEY": ("auth", "secret_key"),
        "SERVER_PORT": ("server", "port"),
        "FACE_TOLERANCE": ("face_recognition", "tolerance"),
    }

    for env_var, (section, field) in env_overrides.items():
        val = os.environ.get(env_var)
        if val is not None:
            target = getattr(config, section)
            if field == "port":
                val = int(val)
            elif field == "tolerance":
                val = float(val)
            setattr(target, field, val)

    return config
