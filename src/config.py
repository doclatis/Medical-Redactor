
import os
import sys
import json
from pathlib import Path

# --- PORTABILITY & PRIVACY CONFIGURATION ---

# 1. Prevent Python from writing __pycache__ (Zero-Trace)
sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

# 2. Define Base Paths relative to the executable/script location
#    This ensures the app finds files whether on C: or a USB drive E:
BASE_DIR = Path(__file__).parent.parent.resolve()
SRC_DIR = BASE_DIR / "src"
MODELS_DIR = BASE_DIR / "models"
OUTPUT_DIR = BASE_DIR / "output_pdf"
MEMORY_FILE = BASE_DIR / "global_memory.json"
IGNORE_FILE = BASE_DIR / "global_ignore.json"
PROVINCE_FILE = BASE_DIR / "sigle_province_italiane.json"
SETTINGS_FILE = BASE_DIR / "settings.json"
REGEX_RULES_FILE = BASE_DIR / "regex_rules.json"

# 3. Default Settings
DEFAULT_SETTINGS = {
    "use_gpu": True,          # Auto-detect if possible
    "manual_mode": False,     # Force manual mode (no AI)
    "ephemeral_session": False, # Incognito mode (don't save memory to disk)
    "custom_staging_path": "", # Optional C:\ path for strict Hospital compliance (One-Way Valve)
    "custom_output_path": "",  # Where redacted files are exported (empty = output_pdf)
    "ai_threshold": 0.45,     # Default GLiNER / AI confidence threshold
    "date_replacement_active": False,
    "baseline_date": None,
    "baseline_day_index": 1,
    "date_format": "%d/%m/%Y",
    "date_max_range_days": 365
}

# Kept in memory only: every start of the app goes back to the default, so files
# are never exported to a folder chosen for an earlier session.
SESSION_ONLY_SETTINGS = {"custom_output_path"}

def load_settings():
    if SETTINGS_FILE.exists():
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                settings = json.load(f)
                settings = {k: v for k, v in settings.items() if k not in SESSION_ONLY_SETTINGS}
                return {**DEFAULT_SETTINGS, **settings} # Merge with defaults
        except Exception as e:
            print(f"Error loading settings: {e}")
            return DEFAULT_SETTINGS
    return DEFAULT_SETTINGS

def save_settings(settings):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in settings.items() if k not in SESSION_ONLY_SETTINGS}, f, indent=4)
    except Exception as e:
        print(f"Error saving settings: {e}")

# Global Config Object (Singleton-ish)
SETTINGS = load_settings()

# STAGING_DIR configuration (Host PC Staging to protect USB from unredacted data)
import tempfile

STAGING_FOLDER_NAME = "MedicalRedactorStaging"

def resolve_staging_dir(settings):
    """Folder for temporary, unredacted copies.

    Everything in this folder is deleted by "Wipe & Exit" and "Delete Session",
    so it is always a dedicated subfolder: the folder the operator picked may
    already contain their own files, which must never be deleted.
    """
    custom = (settings.get("custom_staging_path") or "").strip()
    if not custom:
        return Path(tempfile.gettempdir()) / STAGING_FOLDER_NAME
    base = Path(custom)
    return base if base.name == STAGING_FOLDER_NAME else base / STAGING_FOLDER_NAME

def get_output_dir(settings=None):
    """Folder the redacted files are exported to. Read at export time, so a
    change takes effect without restarting the app."""
    settings = SETTINGS if settings is None else settings
    custom = (settings.get("custom_output_path") or "").strip()
    return Path(custom) if custom else OUTPUT_DIR

def is_inside_staging(path):
    """True if path is the staging folder or inside it, where it would be wiped."""
    path, staging = Path(path).resolve(), STAGING_DIR.resolve()
    return path == staging or staging in path.parents

STAGING_DIR = resolve_staging_dir(SETTINGS)

# Ensure directories exist
OUTPUT_DIR.mkdir(exist_ok=True)
MODELS_DIR.mkdir(exist_ok=True)

try:
    STAGING_DIR.mkdir(parents=True, exist_ok=True)
except PermissionError:
    # Fallback to local USB if custom path or host temp is totally inaccessible
    STAGING_DIR = BASE_DIR / "staging_pazienti"
    STAGING_DIR.mkdir(parents=True, exist_ok=True)

