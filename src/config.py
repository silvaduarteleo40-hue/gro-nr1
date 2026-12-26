import os
import sys

APP_NAME = "GRO NR-1"
APP_TITLE = "GRO NR-1 — Gerenciamento de Riscos Ocupacionais"
APP_VERSION = "1.3"
LGPD_TERMS_VERSION = "2.0 (18/12/2026)"
GITHUB_REPO = "silvaduarteleo40-hue/gro-nr1"

# Configuracao padrao Nuvem / PWA (Modelo B SaaS Multi-Tenant)
DEFAULT_PWA_URL = "https://silvaduarteleo40-hue.github.io/gro-nr1/"
DEFAULT_SUPABASE_URL = "https://thgbxyrpkajtcmrabluc.supabase.co"
DEFAULT_SUPABASE_ANON_KEY = "sb_publishable_C4X5g-iUrKsBUPdsDkZt0g_V-0EzUlh"

# Paleta 60% / 30% / 10%
COLOR_BG_MAIN = "#F4F6F9"       # 60% - Fundo principal claro (leitura em campo/tablet)
COLOR_BG_CARD = "#FFFFFF"       # 60% - Cartões e painéis
COLOR_PRIMARY = "#1B365D"       # 30% - Azul Engenharia (menu, cabeçalhos, PDF)
COLOR_PRIMARY_HOVER = "#142947"
COLOR_ACCENT = "#1E8E5A"        # 10% - Verde Segurança (ações principais)
COLOR_ACCENT_HOVER = "#166E45"

# Cores semânticas e neutras
COLOR_TEXT = "#1A202C"
COLOR_TEXT_MUTED = "#4A5568"
COLOR_BORDER = "#CBD5E0"
COLOR_DANGER = "#C53030"
COLOR_DANGER_HOVER = "#9B2C2C"
COLOR_WARNING = "#D97706"
COLOR_INFO = "#2B6CB0"


def get_base_dir() -> str:
    """Retorna a pasta base do executável (PyInstaller) ou do projeto em desenvolvimento."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_resource_dir() -> str:
    """Retorna a pasta de recursos empacotados (_MEIPASS) ou do projeto."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return get_base_dir()


BASE_DIR = get_base_dir()
RESOURCE_DIR = get_resource_dir()
DATA_DIR = os.path.join(BASE_DIR, "dados_locais")
PHOTOS_DIR = os.path.join(DATA_DIR, "fotos")
SIGNATURES_DIR = os.path.join(DATA_DIR, "assinaturas")
REPORTS_DIR = os.path.join(BASE_DIR, "relatorios_pdf")
ASSETS_DIR = os.path.join(RESOURCE_DIR, "assets")
_BUNDLED_MOBILE_WEB = os.path.join(RESOURCE_DIR, "mobile_web")
_DEV_MOBILE_WEB = os.path.join(BASE_DIR, "mobile_apk", "dist")
MOBILE_WEB_DIR = _BUNDLED_MOBILE_WEB if os.path.isdir(_BUNDLED_MOBILE_WEB) else _DEV_MOBILE_WEB
DB_PATH = os.path.join(DATA_DIR, "fgs_gro_nr1.db")

for _d in (DATA_DIR, PHOTOS_DIR, SIGNATURES_DIR, REPORTS_DIR):
    os.makedirs(_d, exist_ok=True)
