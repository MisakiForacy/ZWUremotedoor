"""
Remote Door Opening System - PC Server
FastAPI application with WebSocket support for phone communication,
face recognition, and door control.
"""
import asyncio
import base64
import logging
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from pc_server.config import load_config, AppConfig
from pc_server.storage import Storage
from pc_server.door_client import DoorClient

# Face recognition is optional (requires dlib compilation)
FACE_ENGINE_AVAILABLE = False
try:
    from pc_server.face_engine import (
        encode_face,
        compare_face,
        validate_image,
        NoFaceError,
        MultipleFacesError,
    )
    FACE_ENGINE_AVAILABLE = True
except ImportError:
    pass
from pc_server.door_client import DoorClient

# ============================================================
# Logging setup
# ============================================================
def setup_logging(config: AppConfig):
    """Configure logging based on config."""
    level = getattr(logging, config.logging.level.upper(), logging.INFO)
    handlers: list[logging.Handler] = [logging.StreamHandler()]

    if config.logging.file:
        try:
            from logging.handlers import RotatingFileHandler
            fh = RotatingFileHandler(
                config.logging.file,
                maxBytes=config.logging.max_size_mb * 1024 * 1024,
                backupCount=3,
            )
            handlers.append(fh)
        except Exception:
            pass

    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=handlers,
    )


# ============================================================
# App initialization
# ============================================================
config = load_config()
setup_logging(config)
logger = logging.getLogger(__name__)

storage = Storage(
    filepath=config.storage.faces_file,
    backup=config.storage.backup_enabled,
)

door_client = DoorClient(
    base_url=config.door.base_url,
    jwt_token=config.door.jwt_token,
    timeout=config.door.request_timeout_seconds,
    retry_count=config.door.retry_count,
)

app = FastAPI(
    title="Remote Door System",
    version="1.0.0",
    docs_url=None,  # Hide /docs in production
)

# Track connected phone sessions
phone_connections: dict[str, WebSocket] = {}
last_door_open_time: float = 0

# Registration sessions in progress
pending_registrations: dict[str, dict] = {}


# ============================================================
# Static files
# ============================================================
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


# ============================================================
# HTTP Routes
# ============================================================
@app.get("/", response_class=HTMLResponse)
async def dashboard():
    """Web monitoring dashboard."""
    template_dir = Path(__file__).parent / "templates"
    dashboard_file = template_dir / "dashboard.html"
    if dashboard_file.exists():
        return dashboard_file.read_text(encoding="utf-8")
    return HTMLResponse("<h1>Remote Door System</h1><p>Dashboard not found.</p>")


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    door_status = await door_client.check_status()
    return {
        "status": "running",
        "registered_faces": storage.face_count,
        "connected_phones": len(phone_connections),
        "door_controller": door_status,
        "jwt_expired": _is_token_expired(),
    }


@app.get("/api/faces")
async def list_faces():
    """List all registered faces."""
    return {"faces": storage.list_faces()}


@app.delete("/api/faces/{name}")
async def delete_face(name: str):
    """Delete a registered face."""
    success = storage.delete_face(name)
    if success:
        return {"success": True, "message": f"Deleted face '{name}'"}
    return JSONResponse(
        {"success": False, "message": f"Face '{name}' not found"},
        status_code=404,
    )


@app.post("/api/door/open")
async def http_open_door():
    """Open door via HTTP (alternative to WebSocket)."""
    result = await _do_open_door()
    return result


@app.post("/api/door/discover")
async def discover_endpoint():
    """Trigger door API endpoint discovery."""
    endpoint = await door_client.discover_endpoint()
    if endpoint:
        return {"success": True, "endpoint": endpoint}
    return JSONResponse(
        {"success": False, "message": "Could not discover endpoint"},
        status_code=404,
    )


# ============================================================
# WebSocket Handler
# ============================================================
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for phone communication."""
    await websocket.accept()
    client_id = f"phone_{id(websocket)}"
    logger.info("WebSocket connected: %s", client_id)

    # Authenticate
    try:
        data = await asyncio.wait_for(websocket.receive_json(), timeout=10)
        auth_key = data.get("auth_key", "")
        if auth_key != config.auth.secret_key:
            await websocket.send_json({
                "type": "error",
                "success": False,
                "message": "Authentication failed. Check your auth_key.",
            })
            await websocket.close(code=4001)
            logger.warning("WebSocket auth failed: %s", client_id)
            return
    except asyncio.TimeoutError:
        await websocket.close(code=4002)
        logger.warning("WebSocket auth timeout: %s", client_id)
        return

    phone_connections[client_id] = websocket
    logger.info("WebSocket authenticated: %s", client_id)

    # Send welcome
    await websocket.send_json({
        "type": "connected",
        "success": True,
        "message": "Connected to door system",
        "data": {
            "client_id": client_id,
            "registered_faces": storage.face_count,
            "server_version": "1.0.0",
        },
    })

    try:
        while True:
            msg = await websocket.receive_json()
            await _handle_message(client_id, msg)

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected: %s", client_id)
    except Exception as e:
        logger.error("WebSocket error for %s: %s", client_id, e)
    finally:
        phone_connections.pop(client_id, None)
        pending_registrations.pop(client_id, None)


# ============================================================
# Message Handlers
# ============================================================
async def _handle_message(client_id: str, msg: dict):
    """Dispatch incoming WebSocket message by type."""
    websocket = phone_connections.get(client_id)
    if not websocket:
        return

    msg_type = msg.get("type", "")
    payload = msg.get("payload", {})

    logger.debug("Message from %s: type=%s", client_id, msg_type)

    if msg_type == "ping":
        await websocket.send_json({"type": "pong", "success": True})

    elif msg_type == "register_face":
        await _handle_register_face(client_id, payload)

    elif msg_type == "face_data":
        await _handle_face_data(client_id, payload)

    elif msg_type == "open_door":
        await _handle_open_door_request(client_id)

    elif msg_type == "cancel":
        pending_registrations.pop(client_id, None)
        await websocket.send_json({
            "type": "info",
            "success": True,
            "message": "Operation cancelled",
        })

    else:
        await websocket.send_json({
            "type": "error",
            "success": False,
            "message": f"Unknown message type: {msg_type}",
        })


async def _handle_register_face(client_id: str, payload: dict):
    """Start face registration flow."""
    websocket = phone_connections.get(client_id)
    if not websocket:
        return

    name = payload.get("name", "").strip()
    if not name:
        await websocket.send_json({
            "type": "error",
            "success": False,
            "message": "Name is required for face registration",
        })
        return

    if storage.has_face(name):
        await websocket.send_json({
            "type": "error",
            "success": False,
            "message": f"'{name}' is already registered. Delete first to re-register.",
        })
        return

    photo_count = config.face_recognition.registration_photo_count

    pending_registrations[client_id] = {
        "name": name,
        "encodings": [],
        "photos_needed": photo_count,
        "photos_taken": 0,
    }

    logger.info(
        "Starting face registration for '%s' (%d photos)", name, photo_count
    )

    # Request first photo
    await websocket.send_json({
        "type": "capture_request",
        "success": True,
        "message": f"Please take photo 1 of {photo_count}",
        "data": {"photo_index": 1, "total_photos": photo_count},
    })


async def _handle_face_data(client_id: str, payload: dict):
    """Process received face image data."""
    if not FACE_ENGINE_AVAILABLE:
        websocket = phone_connections.get(client_id)
        if websocket:
            await websocket.send_json({
                "type": "error",
                "success": False,
                "message": "Face recognition not installed. Install face-recognition package.",
            })
        return

    websocket = phone_connections.get(client_id)
    if not websocket:
        return

    image_b64 = payload.get("image", "")
    photo_index = payload.get("photo_index", 0)

    if not image_b64:
        await websocket.send_json({
            "type": "error",
            "success": False,
            "message": "No image data received",
        })
        return

    # Decode base64 image
    try:
        # Strip data:image/jpeg;base64, prefix if present
        if "," in image_b64:
            image_b64 = image_b64.split(",", 1)[1]
        image_bytes = base64.b64decode(image_b64)
    except Exception as e:
        logger.error("Failed to decode image: %s", e)
        await websocket.send_json({
            "type": "error",
            "success": False,
            "message": "Invalid image data. Could not decode.",
        })
        return

    # Check if this is for registration or door opening
    reg = pending_registrations.get(client_id)

    if reg:
        # Registration flow
        try:
            encoding = encode_face(
                image_bytes,
                max_width=config.face_recognition.image_max_width,
                model=config.face_recognition.model,
            )
        except NoFaceError:
            await websocket.send_json({
                "type": "error",
                "success": False,
                "message": "No face detected. Please look directly at the camera.",
                "data": {"photo_index": photo_index},
            })
            return
        except MultipleFacesError as e:
            await websocket.send_json({
                "type": "error",
                "success": False,
                "message": str(e),
                "data": {"photo_index": photo_index},
            })
            return

        reg["encodings"].append(encoding)
        reg["photos_taken"] += 1

        logger.info(
            "Registration for '%s': %d/%d photos captured",
            reg["name"],
            reg["photos_taken"],
            reg["photos_needed"],
        )

        if reg["photos_taken"] >= reg["photos_needed"]:
            # Registration complete
            for enc in reg["encodings"]:
                storage.add_face(
                    reg["name"],
                    enc,
                    max_per_person=config.storage.max_faces_per_person,
                )

            pending_registrations.pop(client_id, None)

            await websocket.send_json({
                "type": "register_result",
                "success": True,
                "message": f"Face registered for '{reg['name']}' ({reg['photos_needed']} photos)",
                "data": {
                    "name": reg["name"],
                    "photos_saved": reg["photos_needed"],
                },
            })
            logger.info("Face registration complete for '%s'", reg["name"])
        else:
            # Request next photo
            next_idx = reg["photos_taken"] + 1
            await websocket.send_json({
                "type": "capture_request",
                "success": True,
                "message": f"Photo {reg['photos_taken']}/{reg['photos_needed']} accepted. "
                           f"Please take photo {next_idx} of {reg['photos_needed']}",
                "data": {
                    "photo_index": next_idx,
                    "total_photos": reg["photos_needed"],
                },
            })

    else:
        # Door open flow (single photo)
        await _process_door_open(client_id, image_bytes)


async def _handle_open_door_request(client_id: str):
    """Phone requested to open door. Ask for face photo."""
    websocket = phone_connections.get(client_id)
    if not websocket:
        return

    await websocket.send_json({
        "type": "capture_request",
        "success": True,
        "message": "Please take a photo to verify your identity",
        "data": {"photo_index": 1, "total_photos": 1},
    })


async def _process_door_open(client_id: str, image_bytes: bytes):
    """Process face verification and open door."""
    websocket = phone_connections.get(client_id)
    if not websocket:
        return

    # Debounce: prevent rapid repeated door opens
    global last_door_open_time
    now = time.time()
    if now - last_door_open_time < config.door.debounce_seconds:
        remaining = config.door.debounce_seconds - (now - last_door_open_time)
        await websocket.send_json({
            "type": "error",
            "success": False,
            "message": f"Please wait {remaining:.0f}s before trying again",
        })
        return

    # Step 1: Encode face
    try:
        encoding = encode_face(
            image_bytes,
            max_width=config.face_recognition.image_max_width,
            model=config.face_recognition.model,
        )
    except NoFaceError:
        await websocket.send_json({
            "type": "door_result",
            "success": False,
            "message": "No face detected. Please look directly at the camera.",
            "data": {"matched_name": None, "door_opened": False},
        })
        return
    except MultipleFacesError as e:
        await websocket.send_json({
            "type": "door_result",
            "success": False,
            "message": str(e),
            "data": {"matched_name": None, "door_opened": False},
        })
        return

    # Step 2: Compare against known faces
    known_faces = storage.get_all_faces()
    match = compare_face(
        encoding,
        known_faces,
        tolerance=config.face_recognition.tolerance,
    )

    if match is None:
        logger.warning("Door open denied: face not recognized")
        await websocket.send_json({
            "type": "door_result",
            "success": False,
            "message": "Face not recognized. Access denied.",
            "data": {"matched_name": None, "door_opened": False},
        })
        return

    # Step 3: Open door
    logger.info("Face matched '%s', opening door...", match["name"])
    last_door_open_time = now

    door_result = await door_client.open_door()

    await websocket.send_json({
        "type": "door_result",
        "success": door_result["success"],
        "message": f"Welcome, {match['name']}! " + door_result["message"],
        "data": {
            "matched_name": match["name"],
            "confidence": match["confidence"],
            "door_opened": door_result["success"],
            "door_message": door_result["message"],
        },
    })


async def _do_open_door() -> dict:
    """Open door without face verification (HTTP endpoint)."""
    global last_door_open_time
    now = time.time()
    if now - last_door_open_time < config.door.debounce_seconds:
        return {
            "success": False,
            "message": "Too many requests. Please wait.",
        }
    last_door_open_time = now
    return await door_client.open_door()


def _is_token_expired() -> bool:
    """Check if JWT token has expired."""
    try:
        import json as _json
        parts = config.door.jwt_token.split(".")
        if len(parts) != 3:
            return True
        payload = parts[1]
        padding = 4 - len(payload) % 4
        if padding != 4:
            payload += "=" * padding
        decoded = base64.urlsafe_b64decode(payload)
        claims = _json.loads(decoded)
        return time.time() > claims.get("exp", 0)
    except Exception:
        return True


# ============================================================
# Startup
# ============================================================
@app.on_event("startup")
async def startup_event():
    """Called when the server starts."""
    logger.info("=" * 60)
    logger.info("Remote Door System Server starting...")
    logger.info("Server: %s:%d", config.server.host, config.server.port)
    logger.info("Door controller: %s", config.door.base_url)
    logger.info("Registered faces: %d", storage.face_count)
    logger.info("Face recognition: %s", "enabled" if FACE_ENGINE_AVAILABLE else "disabled (install face-recognition)")
    logger.info("WebSocket auth: %s", "enabled" if config.auth.secret_key != "change-me" else "WARNING: USING DEFAULT KEY")

    # Show registered users
    for face in storage.list_faces():
        logger.info("  - %s (%d photos)", face["name"], face["photo_count"])

    # Try to discover door API endpoint if not configured
    if not config.door.api_endpoint:
        logger.info("Auto-discovering door API endpoint...")
        await door_client.discover_endpoint()

    logger.info("=" * 60)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "pc_server.main:app",
        host=config.server.host,
        port=config.server.port,
        log_level=config.logging.level.lower(),
        reload=False,
    )
