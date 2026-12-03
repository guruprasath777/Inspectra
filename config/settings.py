"""Global settings — camera, paths, thresholds. Adjust as your setup solidifies."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# --- Camera ---------------------------------------------------------------
DEFAULT_CAMERA_INDEX = 0        # run capture/list_cameras.py to find yours
CAPTURE_RESOLUTION = (1920, 1080)  # (width, height); lower if your webcam can't do this

# --- Paths ------------------------------------------------------------------
DATA_DIR = PROJECT_ROOT / "data"
IMAGES_DIR = DATA_DIR / "images"
ANNOTATIONS_DIR = DATA_DIR / "annotations"
MODELS_DIR = PROJECT_ROOT / "models"

# --- Detection ----------------------------------------------------------
# Pretrained COCO model to start with (Step 3 of the plan: test existing models
# before collecting/annotating your own data). Swap PRETRAINED_MODEL_PATH for
# your fine-tuned weights (e.g. models/inspectra_yolo.pt) once Step 8 is done.
PRETRAINED_MODEL_PATH = "yolov8n.pt"   # auto-downloaded by ultralytics on first use
FINE_TUNED_MODEL_PATH = MODELS_DIR / "inspectra_yolo.pt"  # doesn't exist yet
CONFIDENCE_THRESHOLD = 0.4


def product_model_path(product_id: str) -> Path:
    """Where training/train.py puts a product's own model, e.g. models/p02.pt."""
    return MODELS_DIR / f"{product_id.lower()}.pt"


def trained_model_for(product_id: str | None) -> Path | None:
    """The product's own model if it has one, else the shared fine-tuned model, else None."""
    if product_id and product_model_path(product_id).is_file():
        return product_model_path(product_id)
    if Path(FINE_TUNED_MODEL_PATH).is_file():
        return Path(FINE_TUNED_MODEL_PATH)
    return None

# --- Inspection -----------------------------------------------------------
# Confidence below which a "detected" component is treated as not-confident-
# enough and reported as missing rather than a low-confidence pass.
MIN_ACCEPT_CONFIDENCE = 0.5
