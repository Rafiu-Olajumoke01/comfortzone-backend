import os
import re
import secrets
import string
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

with open(os.path.join(BASE, "manage.py"), encoding="utf-8") as f:
    found = re.search(r"DJANGO_SETTINGS_MODULE['\"],\s*['\"]([^'\"]+)", f.read())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", found.group(1))

import django

django.setup()

from django.contrib.auth import get_user_model

EMAIL = "kabeeru4real@gmail.com"

User = get_user_model()
alphabet = string.ascii_letters + string.digits
temp = "".join(secrets.choice(alphabet) for _ in range(12)) + "#7"

user = User.objects.filter(email__iexact=EMAIL).first()
created = user is None
if created:
    user = User(username=EMAIL.split("@")[0], email=EMAIL)

user.role = "admin"
user.is_staff = True
user.is_superuser = True
user.is_active = True
user.set_password(temp)
user.save()

print("DONE")
print("Created new user:" if created else "Updated existing user:", user.username)
print("Login email:", user.email)
print("Role:", user.role)
print("Temporary password:", temp)
print("Give him this password. He must change it in Settings straight after logging in.")