import os

# Try to load environment variables from .env file if it exists
if os.path.exists(".env"):
    with open(".env", "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, val = line.split("=", 1)
                os.environ[key.strip()] = val.strip().strip('"').strip("'")

# Configuration constants
BOT_TOKEN = os.getenv("BOT_TOKEN", "8772278483:AAEGcqMwfgkRwzPp6JOzwOHesVFTq4QGgjg")
SUPER_ADMIN_ID = int(os.getenv("SUPER_ADMIN_ID", "5672908862"))
GROUP_LINK = os.getenv("GROUP_LINK", "https://t.me/+cLZiIVr40KpjZThi")

