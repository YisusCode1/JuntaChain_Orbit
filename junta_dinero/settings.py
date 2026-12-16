import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv
load_dotenv()
# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.getenv("SECRET_KEY", "django-insecure-tu-clave-aqui")

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.getenv("DEBUG", "True") == "True"

ALLOWED_HOSTS = [
    'localhost',
    '127.0.0.1',
    '0.0.0.0',
    '.vercel.app',
]

CSRF_TRUSTED_ORIGINS = [
    'https://*.vercel.app',
]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'app_dinero',
    'corsheaders',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'junta_dinero.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'app_dinero.utils.privy_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'junta_dinero.wsgi.application'

DATABASES = {
    'default': dj_database_url.config(
        default=os.environ["DATABASE_URL"],
        conn_max_age=600,
        conn_health_checks=True,
        ssl_require=True,
    )
}

LANGUAGE_CODE = 'es-es'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = []
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
CORS_ALLOW_ALL_ORIGINS = True

# ======================================================
# CONFIGURACIÓN DE BLOCKCHAIN (DIRECCIONES Y LLAVES)
# ======================================================

RPC_URL = os.getenv("RPC_URL", "").strip()
if not RPC_URL:
    raise RuntimeError("RPC_URL no está configurada en el entorno")
ADMIN_WALLET = (os.getenv("ADMIN_WALLET") or "0x9934E7Bbe72444f177f5978809e032b896120718").strip()

# Limpieza inteligente de la llave privada
raw_key = os.getenv("ADMIN_PRIVATE_KEY", "").strip()
if not raw_key:
    raise RuntimeError("ADMIN_PRIVATE_KEY no está configurada en el entorno")

if raw_key.startswith('0x'):
    ADMIN_PRIVATE_KEY = raw_key[2:]
else:
    ADMIN_PRIVATE_KEY = raw_key

print("ADMIN_PRIVATE_KEY cargada:", ADMIN_PRIVATE_KEY[:6] + "..." if ADMIN_PRIVATE_KEY else "VACÍA")

ADMINPOOL_ADDRESS = (os.getenv("ADMINPOOL_ADDRESS") or "0x2d1e9D7BF93262E5176A5c2D175f97D520939bf8").strip()
USDC_ADDRESS = (os.getenv("USDC_ADDRESS") or "0xd786478b40194330a3834462F1f8b8F41dfb7b15").strip()

PRIVY_APP_ID = os.getenv("PRIVY_APP_ID", "").strip()
PRIVY_CLIENT_ID = os.getenv("PRIVY_CLIENT_ID", "").strip()

# Validación en Logs
if not ADMIN_PRIVATE_KEY:
    print("⚠️ ADVERTENCIA: ADMIN_PRIVATE_KEY vacía.")
elif len(ADMIN_PRIVATE_KEY) != 64:
    print(f"❌ ERROR: Llave privada inválida ({len(ADMIN_PRIVATE_KEY)} chars).")
else:
    print(f"✅ Blockchain vinculada. Admin: {ADMIN_WALLET[:6]}... USDC: {USDC_ADDRESS[:6]}...")

# ======================================================
# ABIs
# ======================================================
ADMINPOOL_ABI = [
    {
        "type": "constructor",
        "inputs": [
            {
                "name": "_admin",
                "type": "address",
                "internalType": "address"
            },
            {
                "name": "_usdcToken",
                "type": "address",
                "internalType": "address"
            }
        ],
        "stateMutability": "nonpayable"
    },
    {
        "type": "function",
        "name": "admin",
        "inputs": [],
        "outputs": [
            {
                "name": "",
                "type": "address",
                "internalType": "address"
            }
        ],
        "stateMutability": "view"
    },
    {
        "type": "function",
        "name": "colateralOf",
        "inputs": [
            {
                "name": "",
                "type": "uint256",
                "internalType": "uint256"
            },
            {
                "name": "",
                "type": "address",
                "internalType": "address"
            }
        ],
        "outputs": [
            {
                "name": "",
                "type": "uint256",
                "internalType": "uint256"
            }
        ],
        "stateMutability": "view"
    },
    {
        "type": "function",
        "name": "compensarImpago",
        "inputs": [
            {
                "name": "juntaId",
                "type": "uint256",
                "internalType": "uint256"
            },
            {
                "name": "moroso",
                "type": "address",
                "internalType": "address"
            },
            {
                "name": "amount",
                "type": "uint256",
                "internalType": "uint256"
            }
        ],
        "outputs": [],
        "stateMutability": "nonpayable"
    },
    {
        "type": "function",
        "name": "depositarAporte",
        "inputs": [
            {
                "name": "juntaId",
                "type": "uint256",
                "internalType": "uint256"
            },
            {
                "name": "amount",
                "type": "uint256",
                "internalType": "uint256"
            }
        ],
        "outputs": [],
        "stateMutability": "nonpayable"
    },
    {
        "type": "function",
        "name": "depositarColateral",
        "inputs": [
            {
                "name": "juntaId",
                "type": "uint256",
                "internalType": "uint256"
            },
            {
                "name": "amount",
                "type": "uint256",
                "internalType": "uint256"
            }
        ],
        "outputs": [],
        "stateMutability": "nonpayable"
    },
    {
        "type": "function",
        "name": "devolverColateral",
        "inputs": [
            {
                "name": "juntaId",
                "type": "uint256",
                "internalType": "uint256"
            },
            {
                "name": "participante",
                "type": "address",
                "internalType": "address payable"
            },
            {
                "name": "amount",
                "type": "uint256",
                "internalType": "uint256"
            }
        ],
        "outputs": [],
        "stateMutability": "nonpayable"
    },
    {
        "type": "function",
        "name": "emergencyWithdraw",
        "inputs": [],
        "outputs": [],
        "stateMutability": "nonpayable"
    },
    {
        "type": "function",
        "name": "fondoAportes",
        "inputs": [
            {
                "name": "",
                "type": "uint256",
                "internalType": "uint256"
            }
        ],
        "outputs": [
            {
                "name": "",
                "type": "uint256",
                "internalType": "uint256"
            }
        ],
        "stateMutability": "view"
    },
    {
        "type": "function",
        "name": "owner",
        "inputs": [],
        "outputs": [
            {
                "name": "",
                "type": "address",
                "internalType": "address"
            }
        ],
        "stateMutability": "view"
    },
    {
        "type": "function",
        "name": "payWinner",
        "inputs": [
            {
                "name": "juntaId",
                "type": "uint256",
                "internalType": "uint256"
            },
            {
                "name": "ganador",
                "type": "address",
                "internalType": "address payable"
            },
            {
                "name": "amount",
                "type": "uint256",
                "internalType": "uint256"
            },
            {
                "name": "mes",
                "type": "uint8",
                "internalType": "uint8"
            }
        ],
        "outputs": [],
        "stateMutability": "nonpayable"
    },
    {
        "type": "function",
        "name": "totalColateralBloqueado",
        "inputs": [],
        "outputs": [
            {
                "name": "",
                "type": "uint256",
                "internalType": "uint256"
            }
        ],
        "stateMutability": "view"
    },
    {
        "type": "function",
        "name": "usdcToken",
        "inputs": [],
        "outputs": [
            {
                "name": "",
                "type": "address",
                "internalType": "address"
            }
        ],
        "stateMutability": "view"
    },
    {
        "type": "function",
        "name": "withdrawFees",
        "inputs": [],
        "outputs": [],
        "stateMutability": "nonpayable"
    },
    {
        "type": "event",
        "name": "ColateralDevuelto",
        "inputs": [
            {
                "name": "juntaId",
                "type": "uint256",
                "indexed": True,
                "internalType": "uint256"
            },
            {
                "name": "participante",
                "type": "address",
                "indexed": True,
                "internalType": "address"
            },
            {
                "name": "amount",
                "type": "uint256",
                "indexed": False,
                "internalType": "uint256"
            }
        ],
        "anonymous": False
    },
    {
        "type": "event",
        "name": "ExcedenteRetirado",
        "inputs": [
            {
                "name": "to",
                "type": "address",
                "indexed": True,
                "internalType": "address"
            },
            {
                "name": "amount",
                "type": "uint256",
                "indexed": False,
                "internalType": "uint256"
            }
        ],
        "anonymous": False
    },
    {
        "type": "event",
        "name": "ImpagoCompensado",
        "inputs": [
            {
                "name": "juntaId",
                "type": "uint256",
                "indexed": True,
                "internalType": "uint256"
            },
            {
                "name": "moroso",
                "type": "address",
                "indexed": True,
                "internalType": "address"
            },
            {
                "name": "amount",
                "type": "uint256",
                "indexed": False,
                "internalType": "uint256"
            }
        ],
        "anonymous": False
    },
    {
        "type": "event",
        "name": "PagoGanador",
        "inputs": [
            {
                "name": "juntaId",
                "type": "uint256",
                "indexed": True,
                "internalType": "uint256"
            },
            {
                "name": "ganador",
                "type": "address",
                "indexed": True,
                "internalType": "address"
            },
            {
                "name": "amount",
                "type": "uint256",
                "indexed": False,
                "internalType": "uint256"
            },
            {
                "name": "mes",
                "type": "uint8",
                "indexed": False,
                "internalType": "uint8"
            }
        ],
        "anonymous": False
    }
]

USDC_ABI = [
    {"inputs": [{"internalType": "address", "name": "spender", "type": "address"}, {"internalType": "uint256", "name": "value", "type": "uint256"}], "name": "approve", "outputs": [{"internalType": "bool", "name": "", "type": "bool"}], "stateMutability": "nonpayable", "type": "function"},
    {"inputs": [{"internalType": "address", "name": "account", "type": "address"}], "name": "balanceOf", "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}], "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "decimals", "outputs": [{"internalType": "uint8", "name": "", "type": "uint8"}], "stateMutability": "view", "type": "function"}
]