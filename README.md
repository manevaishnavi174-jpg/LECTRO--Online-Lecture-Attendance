# Online Lecture Attendance Portal — Windows, no virtual environment

This is your Django-based teacher/student attendance portal, prepared to run on your own Windows PC using the normal system Python installation. It does **not** create or use a `.venv` folder.

## 1. One-time setup

1. Install Python 3.10 or newer from https://www.python.org/downloads/
2. During Python installation, tick **Add Python to PATH**.
3. Extract this ZIP file to a normal folder, for example `C:\Lectro`.
4. Make sure your PC has an internet connection for the first run so Python can install Django and openpyxl.
5. Double-click **run.bat**.

The first run installs the required packages for your Windows user, prepares the SQLite database, and starts the website. Later, double-click `run.bat` again. It checks/installs dependencies and starts the server.

## 2. Open the portal

- Local PC: http://127.0.0.1:8000/
- Teacher/admin login: http://127.0.0.1:8000/login/

Keep the black Command Prompt window open while using the portal. Press `Ctrl+C` in that window to stop it.

## 3. Create the first admin account (one time only)

Open a second Command Prompt in this project folder and run:

```bat
py manage.py createsuperuser
```

If the `py` command is unavailable but `python` works, use:

```bat
python manage.py createsuperuser
```

Follow the prompts to create your admin username and password. Then log in at `/login/`.

## 4. Important: local-only deployment

This setup is intentionally bound to `127.0.0.1`, so the website runs only on this PC. Other students/teachers cannot open it from their phones or computers, and a student joining link generated on this PC is not a public internet link.

If you later want students to access it from outside your PC, you will need a network-accessible hosting/tunnel setup. This ZIP does not configure a paid hosting service or Google API. Google Meet links continue to be the links you enter in the portal.

## 5. Data safety

- The database is `db.sqlite3` in this folder. It stores teacher accounts, subjects, lectures, and attendance records.
- Back up `db.sqlite3` regularly before replacing/updating the project.
- Do not delete `db.sqlite3` if you want to keep your existing data.
- Do not share your admin password or database publicly.

## 6. Troubleshooting

**`py` or `python` is not recognized:** reinstall Python and select **Add Python to PATH**, then reopen Command Prompt.

**`No module named django` / package error:** connect to the internet and run `run.bat` again.

**Port 8000 is already in use:** close the other running copy of the portal, or stop the other process using port 8000.

## Student links (Cloudflare Tunnel) - one file only

Install cloudflared once (`winget install Cloudflare.cloudflared`), then just double-click **run.bat**.
It starts the portal AND the public tunnel, and opens your browser on the public address
(https://something.trycloudflare.com). Log in on that address and the student link will work
on students' own PCs and phones. The address changes every time you start run.bat.


## Student Report and Homework (new)

- **Student Report** (menu or dashboard): choose a subject, enter the student's Ticket No. and see the average attendance for that subject (attended / total lectures, %), a lecture-by-lecture Present/Absent list, and that student's homework with submission status and marks.
- **Homework** (menu): create homework for a subject, share the student link (`/h/<code>/`), and enter marks for each submission. Students only need the link, Name and Ticket No.
- After copying these files, run `run.bat` once; it applies the new database migration automatically. Existing data is kept.
- Uploaded files are stored in the `media` folder next to `db.sqlite3` (back it up together with the database).
