"""
Inspectra HTTP API — stdlib only, so it starts on a bare Python install.

    python api/server.py                 # http://127.0.0.1:8000
    python api/server.py --port 9000 --host 0.0.0.0

Pair it with the Next.js UI in web/ (`npm run dev`, http://localhost:3000).
If a static export exists at web/out/, this server also serves it at /, so
production is a single process with no Node runtime.

Endpoints
    GET    /api/health                        capability tiers, camera state
    GET    /api/products                      product catalogue (config/products/*.json)
    GET    /api/products/<id>                 one product: zones, components, issues
    GET    /api/config[?product=<id>]         same as /api/products/<id>; first product by default
    GET    /api/sources                       captured images available for inspection
    GET    /api/sources/<name>                raw image bytes
    POST   /api/inspect                       inspect a stored image (or simulate) for a product
    POST   /api/inspect/upload?product=<id>   inspect raw image bytes in the request body
    GET    /api/identify/models               trained models the Identify tab can use
    POST   /api/identify                      name what a model sees in a stored photo or camera frame
    POST   /api/identify/upload?model=<file>[&name=<file name>]  the same for uploaded image bytes (not saved)
    GET    /api/identify/log[?limit=N]        the Identify audit log, newest first (every result is logged)
    GET    /api/camera/stream                 MJPEG live view (Tier 1+)
    POST   /api/camera/capture                grab a frame into data/images and inspect it
    GET    /api/history[?product=<id>]        recent inspection records
    GET    /api/history/summary[?product=<id>]  aggregate pass rate / top failing zones
    DELETE /api/history[?product=<id>]        clear history — one product's, or all of it
    GET    /api/marks?product=<id>            photos, and how far each is marked for a product
    GET    /api/marks/<name>?product=<id>     one photo's marks (null until saved)
    POST   /api/marks/<name>?product=<id>     save one photo's marks
    GET    /api/marks/<name>/suggest?product=<id>  boxes the product's own model suggests (not saved)
    POST   /api/products/<id>/zone-map        make one photo's boxes the product's zone map
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import re
import threading
import sys
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

# Make `python api/server.py` work without setting PYTHONPATH.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api import capabilities, identify, identify_log, inspector, marks, store  # noqa: E402
from api.camera import CameraError, manager as camera  # noqa: E402
from config import settings  # noqa: E402
from config.catalog import Product, ProductError, get_product, load_catalog  # noqa: E402

STATIC_ROOT = settings.PROJECT_ROOT / "web" / "out"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]+$")
MAX_UPLOAD_BYTES = 32 * 1024 * 1024


_capture_lock = threading.Lock()


def numbered_photos(folder: Path, label: str) -> list[Path]:
    """Photos named <label>_<digits>.jpg, e.g. p02_0007.jpg."""
    pattern = re.compile(r"^%s_(\d+)\.jpg$" % re.escape(label), re.IGNORECASE)
    return [p for p in folder.glob("*.jpg") if pattern.match(p.name)] if folder.is_dir() else []


def next_numbered(folder: Path, label: str) -> Path:
    """The first unused <label>_NNNN.jpg after the highest number already there."""
    numbers = [int(re.search(r"_(\d+)\.jpg$", p.name, re.IGNORECASE).group(1)) for p in numbered_photos(folder, label)]
    return folder / ("%s_%04d.jpg" % (label, max(numbers, default=0) + 1))


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class Handler(BaseHTTPRequestHandler):
    server_version = "Inspectra/1.0"
    protocol_version = "HTTP/1.1"

    # --- plumbing ---------------------------------------------------------

    def log_message(self, fmt: str, *args) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        sys.stderr.write("  %s  %s\n" % (stamp, fmt % args))

    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send(self, status: int, body: bytes, content_type: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, payload, status: int = 200) -> None:
        body = json.dumps(payload, default=str).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8", {"Cache-Control": "no-store"})

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > MAX_UPLOAD_BYTES:
            raise ApiError(413, "Request body too large.")
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError(400, "Invalid JSON body: %s" % exc) from exc
        if not isinstance(payload, dict):
            raise ApiError(400, "JSON body must be an object.")
        return payload

    @staticmethod
    def _query_value(query: dict, key: str) -> str | None:
        values = query.get(key)
        return values[0] if values else None

    @staticmethod
    def _product(product_id: object) -> Product:
        """The requested product, or the first in the catalogue when none is named."""
        try:
            return get_product(str(product_id) if product_id else None)
        except KeyError as exc:
            raise ApiError(404, exc.args[0] if exc.args else "Unknown product.") from exc

    # --- verbs ------------------------------------------------------------

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def do_DELETE(self) -> None:  # noqa: N802
        self._dispatch("DELETE")

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path).rstrip("/") or "/"
        query = parse_qs(parsed.query)
        try:
            if path.startswith("/api"):
                self._route_api(method, path, query)
            elif method == "GET":
                self._serve_static(path)
            else:
                raise ApiError(405, "%s not allowed on %s" % (method, path))
        except ApiError as exc:
            self._json({"error": exc.message}, status=exc.status)
        except inspector.NotInspected as exc:
            self._json({"error": str(exc), "not_inspected": True}, status=503)
        except (BrokenPipeError, ConnectionResetError):
            pass  # client walked away mid-stream; normal for MJPEG
        except Exception as exc:  # noqa: BLE001 - surface the failure to the UI
            traceback.print_exc()
            self._json({"error": "%s: %s" % (type(exc).__name__, exc)}, status=500)

    # --- routing ----------------------------------------------------------

    def _route_api(self, method: str, path: str, query: dict) -> None:
        if method == "GET" and path == "/api/health":
            return self._json(self._health())
        if method == "GET" and path == "/api/products":
            return self._json(inspector.list_products())
        if method == "GET" and path.startswith("/api/products/"):
            return self._json(inspector.describe_product(self._product(path[len("/api/products/"):])))
        if method == "GET" and path == "/api/config":
            return self._json(inspector.describe_product(self._product(self._query_value(query, "product"))))
        if method == "GET" and path == "/api/sources":
            return self._json({"sources": self._list_sources()})
        if method == "GET" and path.startswith("/api/sources/"):
            return self._serve_source(path[len("/api/sources/"):])
        if method == "POST" and path == "/api/inspect":
            return self._inspect_stored()
        if method == "POST" and path == "/api/inspect/upload":
            return self._inspect_upload(query)
        if method == "GET" and path == "/api/identify/models":
            return self._json({"models": identify.list_models(), "tier": capabilities.detect().tier})
        if method == "POST" and path == "/api/identify":
            return self._identify()
        if method == "POST" and path == "/api/identify/upload":
            return self._identify_upload(query)
        if method == "GET" and path == "/api/identify/log":
            try:
                limit = int(self._query_value(query, "limit") or 100)
            except ValueError as exc:
                raise ApiError(400, "limit must be a whole number.") from exc
            return self._json({"entries": identify_log.recent(limit), "total": identify_log.total()})
        if method == "GET" and path == "/api/cameras":
            return self._list_cameras()
        if method == "GET" and path == "/api/camera/stream":
            return self._stream_camera(query)
        if method == "POST" and path == "/api/camera/capture":
            return self._capture_frame()
        if method == "GET" and path == "/api/history/summary":
            return self._json(store.summary(product_id=self._query_value(query, "product")))
        if method == "GET" and path == "/api/history":
            limit = int((query.get("limit") or ["50"])[0])
            return self._json(
                {"records": store.recent(max(1, min(limit, 500)), product_id=self._query_value(query, "product"))}
            )
        if method == "DELETE" and path == "/api/history":
            return self._json({"cleared": store.clear(product_id=self._query_value(query, "product"))})
        if method == "GET" and path == "/api/marks":
            return self._json(self._list_marks(self._product(self._query_value(query, "product"))))
        if method in {"GET", "POST"} and path.startswith("/api/marks/"):
            return self._mark(method, path[len("/api/marks/"):], query)
        if method == "POST" and path.startswith("/api/products/") and path.endswith("/zone-map"):
            return self._set_zone_map(path[len("/api/products/"):-len("/zone-map")])
        raise ApiError(404, "No route for %s %s" % (method, path))

    # --- handlers ---------------------------------------------------------

    def _health(self) -> dict:
        caps = capabilities.detect()
        return {
            "status": "ok",
            "capabilities": caps.to_dict(),
            "camera": {
                "index": camera.index,
                "open": camera.is_open(),
                "available": caps.can_read_images,
            },
            "images_dir": str(settings.IMAGES_DIR),
            "image_count": len(self._list_sources()),
            "product_count": len(load_catalog().products),
            "static_ui": STATIC_ROOT.exists(),
        }

    def _list_sources(self) -> list[dict]:
        if not settings.IMAGES_DIR.exists():
            return []
        entries = []
        for path in sorted(settings.IMAGES_DIR.iterdir()):
            if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
                stat = path.stat()
                entries.append(
                    {
                        "name": path.name,
                        "size_bytes": stat.st_size,
                        "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
                        "url": "/api/sources/" + path.name,
                    }
                )
        entries.sort(key=lambda e: e["modified"], reverse=True)
        return entries

    def _resolve_source(self, name: str) -> Path:
        if not name or not SAFE_NAME.match(name):
            raise ApiError(400, "Invalid source name: %r" % name)
        images_dir = settings.IMAGES_DIR.resolve()
        path = (images_dir / name).resolve()
        if path.parent != images_dir or not path.is_file():
            raise ApiError(404, "No such image: %s" % name)
        return path

    def _serve_source(self, name: str) -> None:
        path = self._resolve_source(name)
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self._send(200, path.read_bytes(), content_type, {"Cache-Control": "public, max-age=60"})

    def _inspect_stored(self) -> None:
        body = self._read_json()
        product = self._product(body.get("product_id"))
        simulate = bool(body.get("simulate"))
        confidence = body.get("confidence")
        name = body.get("source_name")
        caps = capabilities.detect()

        image = None
        source: dict = {"kind": "simulated", "name": None, "url": None}

        if name and not simulate:
            path = self._resolve_source(str(name))
            source = {"kind": "file", "name": path.name, "url": "/api/sources/" + path.name}
            if caps.can_read_images:
                import cv2  # Tier 1

                image = cv2.imread(str(path))
                if image is None:
                    raise ApiError(422, "Could not decode image: %s" % path.name)

        record = inspector.inspect(
            image,
            product=product,
            source=source,
            confidence=None if confidence is None else float(confidence),
            force_simulate=simulate,
        )
        if body.get("save", True):
            store.append(record)
        self._json(record)

    def _inspect_upload(self, query: dict) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            raise ApiError(400, "Empty upload.")
        if length > MAX_UPLOAD_BYTES:
            raise ApiError(413, "Upload too large (32 MB max).")
        raw = self.rfile.read(length)
        product = self._product(self._query_value(query, "product"))

        caps = capabilities.detect()
        if not caps.can_read_images:
            raise ApiError(503, "Uploads need numpy + opencv-python. Install them, or use simulate mode.")

        import cv2  # Tier 1
        import numpy as np

        image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ApiError(422, "Could not decode the uploaded image.")

        name = (query.get("name") or ["upload.jpg"])[0]
        saved = None
        if (query.get("save") or ["1"])[0] not in {"0", "false"}:
            settings.IMAGES_DIR.mkdir(parents=True, exist_ok=True)
            stem = Path(name).stem[:40] or "upload"
            safe = re.sub(r"[^A-Za-z0-9._-]", "_", stem)
            saved = settings.IMAGES_DIR / ("%s_%s.jpg" % (safe, datetime.now().strftime("%Y%m%d_%H%M%S")))
            cv2.imwrite(str(saved), image)

        source = {
            "kind": "upload",
            "name": saved.name if saved else name,
            "url": ("/api/sources/" + saved.name) if saved else None,
        }
        try:
            record = inspector.inspect(image, product=product, source=source)
        except inspector.NotInspected as exc:
            if saved:
                raise ApiError(503, "%s The photo is still saved in data/images." % exc) from exc
            raise
        store.append(record)
        self._json(record)

    # --- Identify tab ---------------------------------------------------

    def _identify(self) -> None:
        """Identify parts in a stored photo or a fresh camera frame. Only the result is logged."""
        body = self._read_json()
        if not capabilities.detect().can_read_images:
            raise ApiError(503, "Identifying parts needs numpy + opencv-python.")
        import cv2  # Tier 1

        confidence = body.get("confidence")
        with_frame = False
        if body.get("camera_index") is not None:
            try:
                image = camera.grab(int(body["camera_index"]))
            except CameraError as exc:
                raise ApiError(503, str(exc)) from exc
            # The page shows the live feed itself, so the analysed frame is not sent back.
            source = {"kind": "camera", "index": int(body["camera_index"])}
        elif body.get("source_name"):
            path = self._resolve_source(str(body["source_name"]))
            image = cv2.imread(str(path))
            source = {"kind": "stored", "name": path.name}
        else:
            raise ApiError(400, "Send camera_index or source_name.")
        try:
            result = identify.identify(
                image,
                str(body.get("model") or ""),
                None if confidence is None else float(confidence),
                with_frame=with_frame,
            )
        except identify.IdentifyError as exc:
            raise ApiError(503, str(exc)) from exc
        result["log_entry"] = identify_log.record(result, source, auto=bool(body.get("auto")))
        self._json(result)

    def _identify_upload(self, query: dict) -> None:
        """Identify parts in uploaded image bytes. The upload is not saved; the result is logged."""
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            raise ApiError(400, "Empty upload.")
        if length > MAX_UPLOAD_BYTES:
            raise ApiError(413, "Upload too large (32 MB max).")
        raw = self.rfile.read(length)
        if not capabilities.detect().can_read_images:
            raise ApiError(503, "Identifying parts needs numpy + opencv-python.")
        import cv2  # Tier 1
        import numpy as np

        image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
        confidence = self._query_value(query, "confidence")
        try:
            result = identify.identify(
                image,
                self._query_value(query, "model") or "",
                None if confidence is None else float(confidence),
            )
        except identify.IdentifyError as exc:
            raise ApiError(503, str(exc)) from exc
        name = Path(self._query_value(query, "name") or "upload").name[:120]
        result["log_entry"] = identify_log.record(result, {"kind": "upload", "name": name})
        self._json(result)

    def _list_cameras(self) -> None:
        if not capabilities.detect().can_read_images:
            raise ApiError(503, "Listing cameras needs numpy + opencv-python.")
        self._json({"cameras": camera.list_cameras(), "current": camera.index})

    def _stream_camera(self, query: dict) -> None:
        caps = capabilities.detect()
        if not caps.can_read_images:
            raise ApiError(503, "Live view needs numpy + opencv-python.")

        import cv2

        index = int((query.get("index") or [settings.DEFAULT_CAMERA_INDEX])[0])
        quality = int((query.get("quality") or ["70"])[0])
        try:
            cap = camera.acquire(index)
        except CameraError as exc:
            raise ApiError(503, str(exc)) from exc

        boundary = "inspectraframe"
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=" + boundary)
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self._cors()
        self.end_headers()

        try:
            while True:
                ok, frame = camera.read(cap)
                if not ok or frame is None:
                    break
                ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
                if not ok:
                    continue
                chunk = buf.tobytes()
                self.wfile.write(("--%s\r\n" % boundary).encode())
                self.wfile.write(b"Content-Type: image/jpeg\r\n")
                self.wfile.write(("Content-Length: %d\r\n\r\n" % len(chunk)).encode())
                self.wfile.write(chunk)
                self.wfile.write(b"\r\n")
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            camera.release(cap)
        self.close_connection = True

    def _capture_frame(self) -> None:
        body = self._read_json()
        product = self._product(body.get("product_id"))
        caps = capabilities.detect()
        if not caps.can_read_images:
            raise ApiError(503, "Capture needs numpy + opencv-python.")

        import cv2

        index = body.get("index")
        try:
            frame = camera.grab(None if index is None else int(index))
        except CameraError as exc:
            raise ApiError(503, str(exc)) from exc

        label = re.sub(r"[^A-Za-z0-9._-]", "_", str(body.get("label") or "capture"))[:40]
        settings.IMAGES_DIR.mkdir(parents=True, exist_ok=True)
        if body.get("numbered"):
            # Training photos: <label>_0001.jpg, <label>_0002.jpg … the next free number.
            with _capture_lock:
                path = next_numbered(settings.IMAGES_DIR, label)
                cv2.imwrite(str(path), frame)
        else:
            path = settings.IMAGES_DIR / ("%s_%s.jpg" % (label, datetime.now().strftime("%Y%m%d_%H%M%S")))
            cv2.imwrite(str(path), frame)

        payload = {
            "name": path.name,
            "url": "/api/sources/" + path.name,
            "count": len(numbered_photos(settings.IMAGES_DIR, label)),
        }
        if body.get("inspect", True):
            try:
                record = inspector.inspect(
                    frame,
                    product=product,
                    source={"kind": "camera", "name": path.name, "url": payload["url"]},
                )
            except inspector.NotInspected as exc:
                raise ApiError(503, "%s The frame is still saved in data/images." % exc) from exc
            store.append(record)
            payload["record"] = record
        self._json(payload)

    def _list_marks(self, product: Product) -> dict:
        images = []
        for entry in sorted(self._list_sources(), key=lambda e: e["name"]):
            size = marks.image_size(settings.IMAGES_DIR / entry["name"])
            images.append(
                {**entry, "image_size": list(size) if size else None, **marks.summary(product, entry["name"])}
            )
        return {
            "product_id": product.id,
            "mode": product.mode,
            "classes": marks.class_names(product),
            "expected_per_class": marks.expected_per_class(product),
            "images": images,
        }

    def _mark(self, method: str, name: str, query: dict) -> None:
        product = self._product(self._query_value(query, "product"))
        if method == "GET" and name.endswith("/suggest"):
            path = self._resolve_source(name[: -len("/suggest")])
            try:
                return self._json(marks.suggest(product, path))
            except marks.MarkError as exc:
                raise ApiError(422, str(exc)) from exc
        path = self._resolve_source(name)
        size = marks.image_size(path)
        try:
            if method == "GET":
                return self._json(
                    {"record": marks.load(product, path.name), "image_size": list(size) if size else None}
                )
            record = marks.save(product, path.name, self._read_json(), size)
        except marks.MarkError as exc:
            raise ApiError(422, str(exc)) from exc
        self._json(record)

    def _set_zone_map(self, product_id: str) -> None:
        product = self._product(product_id)
        body = self._read_json()
        path = self._resolve_source(str(body.get("image") or ""))
        try:
            updated = marks.set_zone_map(product, path.name, body, marks.image_size(path))
        except (marks.MarkError, ProductError) as exc:
            raise ApiError(422, str(exc)) from exc
        self._json(inspector.describe_product(updated))

    # --- static UI (optional) --------------------------------------------

    def _serve_static(self, path: str) -> None:
        if not STATIC_ROOT.exists():
            raise ApiError(
                404,
                "No static UI built. Run the Next.js dev server in web/, or `npm run build` to emit web/out.",
            )
        root = STATIC_ROOT.resolve()
        relative = path.lstrip("/") or "index.html"
        candidate = (root / relative).resolve()
        if candidate != root and root not in candidate.parents:
            raise ApiError(403, "Forbidden.")
        if candidate.is_dir():
            candidate = candidate / "index.html"
        if not candidate.is_file():
            candidate = (root / (relative + ".html")).resolve()
        if not candidate.is_file():
            candidate = root / "index.html"
        if not candidate.is_file():
            raise ApiError(404, "Not found.")
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        self._send(200, candidate.read_bytes(), content_type)


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspectra API server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    caps = capabilities.detect()
    catalog = load_catalog()
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    httpd.daemon_threads = True

    print("\n  Inspectra API  http://%s:%d" % (args.host, args.port))
    print("  Tier %d  |  numpy=%s  opencv=%s  ultralytics=%s" % (
        caps.tier, caps.numpy, caps.opencv, caps.ultralytics))
    if caps.tier == 0:
        print("  Tier 0: only the Simulate demo runs; real photos are refused as NOT inspected.")
    elif caps.tier == 1:
        print("  Tier 1: camera + capture work; photos are NOT inspected until ultralytics is installed.")
    for product in catalog.products.values():
        if product.is_count:
            what = ", ".join(
                "%d × %s" % (c.expected, product.components[c.component_id].variant) for c in product.counts.values()
            )
            print("  Product %s  %s  (counts %s)" % (product.id, product.name, what))
        else:
            print("  Product %s  %s  (%d zones)" % (product.id, product.name, len(product.zones)))
    if not catalog.products:
        print("  No products defined — add a JSON file to config/products/.")
    for error in catalog.errors:
        print("  ! %s" % error)
    print("  UI: %s" % ("serving web/out at /" if STATIC_ROOT.exists() else "run `npm run dev` in web/"))
    print("  Ctrl+C to stop\n")

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n  Stopped.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
