import os

# Ensure automated tests always exercise real auth enforcement regardless of local .env
os.environ["DEV_AUTH_BYPASS"] = "false"
