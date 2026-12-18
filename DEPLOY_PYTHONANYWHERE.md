# Deploy the PCU Attendance Portal online (PythonAnywhere)

Result: a permanent address such as `https://pcuattendance.pythonanywhere.com`
that every PCU teacher can open on a phone or PC, and install like an app.
Students use the same address through the lecture links the portal creates.

Time needed: about 20 minutes. No coding.

## 1. Create the account
1. Go to https://www.pythonanywhere.com and sign up for a **Beginner (free)** account.
2. Pick the username carefully. It becomes your address: `USERNAME.pythonanywhere.com`.
   (The free plan cannot use a custom domain. Paid plans can.)

## 2. Upload the project
1. Zip this folder as `PCU_Attendance_Portal.zip` (or use the zip you received).
2. On PythonAnywhere open the **Files** tab and upload the zip into `/home/USERNAME/`.
3. Open **Consoles → Bash** and run:
   ```bash
   unzip PCU_Attendance_Portal.zip
   ```
   Make sure you now have the folder `/home/USERNAME/PCU_Attendance_Portal/` with `manage.py` directly inside.
   (If the zip created an extra outer folder, move the inner folder up one level.)

## 3. Install the packages
In the same Bash console (use a Python version that PythonAnywhere offers, 3.10 or newer):
```bash
mkvirtualenv --python=/usr/bin/python3.12 pcuenv
cd ~/PCU_Attendance_Portal
pip install -r requirements.txt
```

## 4. Create the database and your admin account
```bash
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py createsuperuser
```
Choose an admin username and a strong password. Keep the password private.

## 5. Create the web app
1. Open the **Web** tab → **Add a new web app** → **Manual configuration** → pick the same Python version as above.
2. Under **Virtualenv**, enter: `/home/USERNAME/.virtualenvs/pcuenv`
3. Under **Code → Source code**, enter: `/home/USERNAME/PCU_Attendance_Portal`

## 6. Static files (so pages look correct)
On the Web tab, in **Static files**, add:

| URL        | Directory                                        |
|------------|--------------------------------------------------|
| `/static/` | `/home/USERNAME/PCU_Attendance_Portal/staticfiles` |

## 7. Set the WSGI file and secret key
1. On the Web tab click the **WSGI configuration file** link.
2. Delete everything inside and paste the contents of `pythonanywhere_wsgi_example.py`.
3. Change `YOURUSERNAME` to your username.
4. Generate a secret key in a Bash console and paste it in place of `PASTE-A-LONG-RANDOM-KEY-HERE`:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(50))"
   ```
5. Save the file.

## 8. Go live
On the Web tab click the green **Reload** button, then open `https://USERNAME.pythonanywhere.com/login/`.
Log in with the admin account from step 4.

## 9. Add teachers
Log in as admin, open **Manage teachers**, and create an account for each teacher. Give each teacher
their username, password and the portal address. Add subjects and class groups from the admin pages.

## 10. Install it like an app (each teacher, one time)
- **Android (Chrome):** open the address → menu (⋮) → **Install app** / **Add to Home screen**.
- **iPhone (Safari):** open the address → Share button → **Add to Home Screen**.
- **PC (Chrome / Edge):** click the install icon at the right end of the address bar.

## Keeping it running
- **Free plan:** log in to PythonAnywhere every few months and press the **"Run until ... months from today"**
  button on the Web tab, otherwise the site is switched off. A paid plan avoids this.
- **Backups:** your data is `db.sqlite3` and the `media/` folder inside `PCU_Attendance_Portal`.
  Download them from the Files tab regularly (for example weekly).
- **Updating the code later:** upload the changed files, run `python manage.py migrate` in Bash if the update
  has database changes, then press **Reload** on the Web tab.
- **Problems?** Web tab → **Error log** shows what went wrong. Send me that message and I can help.

## Security notes
- `DEBUG` must stay `0` online and the `SECRET_KEY` must be your own random key (both set in the WSGI file).
- Never upload your real `db.sqlite3` anywhere public. It holds student names and ticket numbers.
- Use a strong admin password and ask teachers to change weak ones.
