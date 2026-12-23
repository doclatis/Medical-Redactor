import os
import re
from pathlib import Path
from config import MODELS_DIR, SETTINGS
from utils import logger

# Configure HuggingFace cache to be in the portable folder
hf_cache_dir = MODELS_DIR / "hf_cache"
hf_cache_dir.mkdir(parents=True, exist_ok=True)
os.environ["HF_HOME"] = str(hf_cache_dir)

_GLINER_IMPORT_ERROR = None

# GLiNER silently ignores everything after 384 words of its input, and counts
# each punctuation mark as a word. Longer pages are read in overlapping windows.
WINDOW_WORDS = 300
OVERLAP_WORDS = 50
_WORD_PATTERN = re.compile(r"\w+(?:[-_]\w+)*|\S")  # same splitting as GLiNER


def split_into_windows(text):
    """Split text into overlapping windows that GLiNER can read in full."""
    words = list(_WORD_PATTERN.finditer(text))
    if len(words) <= WINDOW_WORDS:
        return [text]
    windows = []
    for start in range(0, len(words), WINDOW_WORDS - OVERLAP_WORDS):
        chunk = words[start:start + WINDOW_WORDS]
        windows.append(text[chunk[0].start():chunk[-1].end()])
        if start + WINDOW_WORDS >= len(words):
            break
    return windows


def split_entity_lines(entity_text):
    """Return an entity's text as one term per line.

    Redaction matches terms within a single line, so a name that wraps
    ("Mario\\nRossi") must become separate terms or it would not be redacted.
    Short lowercase leftovers such as "di" are dropped: as terms of their own
    they would be redacted everywhere in the document.
    """
    lines = [line.strip() for line in entity_text.splitlines() if line.strip()]
    if len(lines) <= 1:
        return lines
    return [line for line in lines if not (len(line) <= 3 and line.islower())]


def check_gliner_available():
    """Return True only if GLiNER can actually be imported.

    A presence check (importlib.util.find_spec) is not sufficient: the packages
    can be installed and still fail to import. For example torch 2.16 removed
    torch.jit.script, which transformers' deberta_v2 module still calls, so
    `from gliner import GLiNER` raises AttributeError. find_spec reports the
    package as available, the engine is then expected to work, and detection
    silently falls back to regex only - which does not catch patient names.

    The import failure, if any, is kept in _GLINER_IMPORT_ERROR so callers can
    report it instead of degrading without telling the operator.
    """
    global _GLINER_IMPORT_ERROR
    try:
        import torch  # noqa: F401
        from gliner import GLiNER  # noqa: F401
        _GLINER_IMPORT_ERROR = None
        return True
    except Exception as e:
        _GLINER_IMPORT_ERROR = f"{type(e).__name__}: {e}"
        logger.error(
            "GLiNER is installed but cannot be imported, so AI detection is "
            f"unavailable: {_GLINER_IMPORT_ERROR}"
        )
        return False


def get_gliner_import_error():
    """Last GLiNER import failure, or None if the import succeeded."""
    return _GLINER_IMPORT_ERROR

class AIUnavailableError(RuntimeError):
    """The AI layer cannot run, so names would go undetected."""


class LLMEngine:
    def __init__(self):
        self.model = None
        self.manual_mode = SETTINGS.get("manual_mode", False)
        # degraded is True only when manual mode was FORCED by a broken install,
        # never when the operator chose it. load_error carries the reason.
        self.degraded = False
        self.load_error = None

        self.gliner_available = check_gliner_available()
        if not self.gliner_available:
            self.manual_mode = True
            self.degraded = True
            self.load_error = get_gliner_import_error()

        self.labels = [
            "Nome e Cognome", "Ospedale", "Città", "Provincia", "Regione",
            "Indirizzo", "CAP", "Codice Fiscale", "Telefono", "Email", "Fax",
            "Medico", "Paziente", "Data di nascita", "Luogo di nascita", "Data di ricovero", "Data di dimissione",
            "Tessera Sanitaria", "Cartella Clinica", "Codice Paziente",
            "Codice Esenzione", "Polizza Assicurativa", "Dispositivo Medico", 
            "Targa Veicolo", "Numero di Conto", "URL", "Indirizzo IP", "Numero Patente"
        ]

    def initialize_engine(self):
        self.manual_mode = SETTINGS.get("manual_mode", False)
        self.degraded = False
        self.load_error = None
        if not check_gliner_available():
            self.manual_mode = True
            self.degraded = True
            self.load_error = get_gliner_import_error()

        if self.manual_mode:
            logger.info("Manual Mode enabled. LLM Engine disabled.")
            return

        self.initialize_gliner_engine()

    def initialize_gliner_engine(self):
        try:
            logger.info("Loading GLiNER ONNX model (onnx-community/gliner_multi_pii-v1)...")
            import torch
            from gliner import GLiNER
            
            # Apply PyTorch classes path hotfix locally
            try:
                torch.classes.__path__ = []
            except:
                pass
                
            device = "cuda" if SETTINGS.get("use_gpu", True) and torch.cuda.is_available() else "cpu"
            logger.info(f"Using GLiNER device: {device} (with ONNX Runtime)")
            
            self.model = GLiNER.from_pretrained(
                "onnx-community/gliner_multi_pii-v1", 
                local_files_only=False,
                load_onnx_model=True,
                onnx_model_file="onnx/model.onnx"
            )
            self.model.to(device)
            logger.info("GLiNER ONNX model loaded successfully.")
        except Exception as e:
            logger.error(f"Failed to load GLiNER model: {e}")
            self.model = None
            self.degraded = True
            self.load_error = f"{type(e).__name__}: {e}"

    def reset_engine(self):
        self.model = None
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except:
            pass
        logger.info("LLM Engine reset. Models unloaded from memory.")

    def is_ready(self):
        return self.model is not None

    def disabled_by_operator(self):
        """True only when the operator chose Manual Mode, never after a failure."""
        return bool(SETTINGS.get("manual_mode", False)) and not self.is_ready()

    def ensure_ready(self, attempts=2):
        """Load the model if needed, retrying once. Raise if it still fails."""
        for attempt in range(attempts):
            if self.is_ready():
                return
            if attempt:
                logger.warning("AI model failed to load. Trying again...")
            self.initialize_engine()
        if not self.is_ready():
            raise AIUnavailableError(self.load_error or "The AI model could not be loaded.")

    def extract_pii(self, text, category="GENERIC", custom_threshold=None):
        if not text.strip():
            return []
            
        if self.disabled_by_operator():
            return []

        self.ensure_ready()
        try:
            return self._detect(text, category, custom_threshold)
        except Exception as e:
            logger.error(f"Inference error with GLiNER, reloading the model: {e}")

        # Never return "nothing found" after a failure: the page would look clean.
        self.reset_engine()
        self.ensure_ready()
        try:
            return self._detect(text, category, custom_threshold)
        except Exception as e:
            self.reset_engine()
            self.degraded = True
            self.load_error = f"{type(e).__name__}: {e}"
            raise AIUnavailableError(self.load_error) from e

    def _detect(self, text, category, custom_threshold):
        # Labels for GLiNER
        active_labels = self.labels.copy()
        if category == "DATI_STRUTTURATI":
            labels_to_remove = ["Data"]
            active_labels = [l for l in active_labels if l not in labels_to_remove]

        threshold = custom_threshold if custom_threshold is not None else SETTINGS.get("ai_threshold", 0.45)
        entities = []
        for window in split_into_windows(text):
            entities.extend(self.model.predict_entities(window, active_labels, threshold=threshold))
        
        sensitive_terms = set()
        # UI labels to strip from result if AI includes them
        label_prefixes = [
            "Paziente:", "Sig.", "Dott.", "Dr.", "Dr.ssa", "Prof.", "Medico:", 
            "Nome:", "Cognome:", "Medico curante:", "Curante:", "Reparto:", 
            "Hospital:", "Ospedale:", "Osp:", "Ref:"
        ]
        
        for entity in entities:
            raw_text = entity["text"].strip()
            # Clean up if AI captured the label with the name
            for prefix in label_prefixes:
                if raw_text.lower().startswith(prefix.lower()):
                    raw_text = raw_text[len(prefix):].strip()
            
            for term in split_entity_lines(raw_text):
                if len(term) > 1:
                    sensitive_terms.add(term)
        
        return list(sensitive_terms)
