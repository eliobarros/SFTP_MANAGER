import os
from dotenv import load_dotenv, set_key

KEY_MAP = {
    "host": "SFTP_HOST",
    "port": "SFTP_PORT",
    "user": "SFTP_USER",
    "password": "SFTP_PASSWORD",
    "path": "SFTP_PATH",
    "key_file": "SFTP_KEY_FILE",
    "last_count": "LAST_COUNT",
    "last_update": "LAST_UPDATE"
}

CONFIG_FILE = "credenciais_sftp.env"

def load_config():
    load_dotenv(CONFIG_FILE)
    return {
        "host": os.getenv("SFTP_HOST"),
        "port": os.getenv("SFTP_PORT", "2201"),
        "user": os.getenv("SFTP_USER"),
        "password": os.getenv("SFTP_PASSWORD"),
        "path": os.getenv("SFTP_PATH", "/"),
        "key_file": os.getenv("SFTP_KEY_FILE"),
        "last_count": os.getenv("LAST_COUNT", "0"),
        "last_update": os.getenv("LAST_UPDATE", "")
    }

def save_config(data):
    for k, v in data.items():
        env_key = KEY_MAP.get(k, k)
        if v is not None:
            set_key(CONFIG_FILE, env_key, str(v))
