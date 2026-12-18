# ------------------------------------------------------------------
# Paste this ENTIRE file into the WSGI configuration file on the
# PythonAnywhere "Web" tab (replace everything that is there).
# Then change the 3 lines marked  <-- CHANGE
# ------------------------------------------------------------------
import os
import sys

USERNAME = "YOURUSERNAME"                                   # <-- CHANGE (your PythonAnywhere username)

path = f"/home/{USERNAME}/PCU_Attendance_Portal"
if path not in sys.path:
    sys.path.insert(0, path)

os.environ["DJANGO_SETTINGS_MODULE"] = "attendance_portal.settings"
os.environ["DEBUG"] = "0"
os.environ["SECRET_KEY"] = "PASTE-A-LONG-RANDOM-KEY-HERE"   # <-- CHANGE (see guide, step 7)
os.environ["ALLOWED_HOSTS"] = f"{USERNAME}.pythonanywhere.com"
os.environ["PUBLIC_BASE_URL"] = f"https://{USERNAME}.pythonanywhere.com"

from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
