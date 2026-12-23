# Rollcall Classroom Attendance

Rollcall is a local classroom attendance prototype. It has a Python Flask web server, a browser dashboard, SQLite student and attendance records, OpenCV face detection/matching, manual attendance corrections, and `.xlsx` report export. The dashboard and its data run on the computer hosting the server; it does not require paid hosting or Node.js.

## What You Need

- Python 3.10 or newer. Python 3.12 is a suitable choice.
- A computer with a webcam for camera check-in. Manual check-in works without one.
- A modern browser. Camera permission is available on `localhost` / `127.0.0.1`.
- Internet access for the initial Python package installation. The app itself stores records locally.

## Project Files

- `server/app.py`: Flask routes, authentication, SQLite, face processing, and Excel export.
- `server/templates/index.html`: dashboard page.
- `server/static/`: dashboard JavaScript and styles.
- `requirements.txt`: Python packages used by the app.
- `server/data/attendance.sqlite3`: created automatically for student and attendance records.
- `server/data/faces/`: created automatically for extracted face crops.

The `server/data/` directory is intentionally excluded from Git because it can contain student records and sensitive face data. Do not force-add it when sharing or publishing this project.

The original uploaded photo is not retained as-is; the app detects one face and saves a cropped grayscale image for matching. Student details and attendance remain in the SQLite database.

## First-Time Setup: Windows

1. Copy or extract the whole project folder onto the computer where it will run. Open that folder in PowerShell or VS Code's terminal.
2. Check that Python is installed:

   ```powershell
   py --version
   ```

   If `py` is not recognized, install Python 3.10+ and enable the Python launcher during installation. Reopen the terminal after installation.

3. Create and activate a private Python environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   If PowerShell blocks activation, use this only for the current terminal, then activate again:

   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   .\.venv\Scripts\Activate.ps1
   ```

   Alternatively, skip activation and run Python using `.venv\Scripts\python.exe`.

4. Install the project packages:

   ```powershell
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
   ```

5. Choose an administrator password for this terminal session, then start the server:

   ```powershell
   $env:ATTENDANCE_ADMIN_PASSWORD = "your-private-password"
   python server\app.py
   ```

   Keep this terminal open while using Rollcall. The server prints its local address when ready.

6. In a browser on the same computer, open <http://127.0.0.1:5000>, sign in with the password you just set, and allow camera access when prompted.

## Setup: macOS or Linux

Open a terminal in the project folder. Use `python3` if `python` points to an older version:

```sh
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
export ATTENDANCE_ADMIN_PASSWORD='your-private-password'
python server/app.py
```

Open <http://127.0.0.1:5000> in a browser on that computer. Keep the terminal and server running. On Linux, camera access may also require the user account to have permission to access the webcam device.

## Start, Stop, and Restart

- **Start:** Open a terminal in the project folder, activate `.venv`, set `ATTENDANCE_ADMIN_PASSWORD`, then run `python server\app.py` on Windows or `python server/app.py` on macOS/Linux.
- **Use:** Keep the server process running and browse to <http://127.0.0.1:5000>.
- **Stop:** Focus the terminal running Flask and press `Ctrl+C`.
- **Restart:** Start Flask again with the same steps. Set the same administrator password each time; the password is read when the server starts.
- **Restart after a code update:** Stop Flask with `Ctrl+C`, update the project files, then start it again. The SQLite database is not removed by restarting.

If you close the terminal or shut down the computer, the server stops. Start it again to continue using the app. There is no separate background service or paid cloud server.

## Change the Administrator Password

Stop the server with `Ctrl+C`. Set a new password in the terminal before starting it again.

Windows PowerShell:

```powershell
$env:ATTENDANCE_ADMIN_PASSWORD = "your-new-private-password"
python server\app.py
```

macOS/Linux:

```sh
export ATTENDANCE_ADMIN_PASSWORD='your-new-private-password'
python server/app.py
```

This changes the password for the newly started server. Keep using the same value every time you restart. If the variable is not set, this source version falls back to `Attedance@123` (spelled exactly like that). That fallback is for local demonstration only; set your own password before entering real student information. Do not put a real password into a source file or share it in screenshots.

Optionally set `ATTENDANCE_SECRET_KEY` to a long, private random value to keep login sessions valid across server restarts. If it is not set, the app generates a new session key on each launch, so you may need to sign in again after a restart.

## Use the Attendance Dashboard

1. Sign in as administrator.
2. Select **Students**, then **Add student**. Enter a name, student ID, and class. A photo is optional for manual attendance.
3. For automatic face matching, choose a clear photo containing exactly one visible face and check the consent confirmation. Enrollment is rejected if the photo does not contain exactly one detectable face.
4. Return to **Overview** and select **Start camera**. Allow webcam access in your browser. The browser sends camera frames to the local Flask server; face processing takes place on that computer.
5. A recognized student is marked present once per local calendar day. Students who are not recognized can be marked present manually from **Attendance**.
6. Use **Download Excel** / **Export report** to download attendance records as an `.xlsx` file.
7. Use the edit or remove controls in the roster to maintain student records. Removing a student also deletes their attendance history and stored face crop.

## Move Rollcall to Another Computer

1. Stop the server on the old computer with `Ctrl+C`.
2. Copy the full project source folder to the new computer. Do not copy `.venv` or `node_modules`; these are machine-specific and are not needed by this Python app.
3. If you need existing student and attendance data, copy the complete `server/data/` folder, including both `attendance.sqlite3` and `faces/`. Keep these together. Transfer this sensitive data using a method approved by your school; do not email face data or place it in an unprotected shared folder.
4. Follow the first-time setup steps for the new computer to create a fresh `.venv` and install the dependencies.
5. Set `ATTENDANCE_ADMIN_PASSWORD` and start the server on the new computer.
6. Open <http://127.0.0.1:5000> on that computer and check the roster and attendance records.

To move only the application and start with no existing records, do not copy `server/data/`; the app creates a new, empty database the first time it runs. The optional `ATTENDANCE_DATA_DIR` environment variable can store the database and face folder in another directory. Set it before starting Flask, and keep the database and its `faces/` directory together.

## Troubleshooting

- **`py` or `python` is not found:** Install Python 3.10+ and reopen the terminal. On macOS/Linux try `python3`.
- **`No module named flask`, `cv2`, or `numpy`:** Activate `.venv` and run `python -m pip install -r requirements.txt` again.
- **Camera button fails:** Check browser camera permissions, close other apps using the webcam, and open the site using `127.0.0.1` on the same computer. Camera access is not intended for a remote network address.
- **No face profile or no match:** Enroll a clear, front-facing photo with one face. Improve lighting and camera positioning. This matcher is sensitive to pose and lighting and can fail to recognize a student.
- **Port 5000 is already in use:** Stop the other Flask process using `Ctrl+C` in its terminal before starting this one. Do not expose the development server by binding it to a public or school network.
- **Login fails after restarting:** Confirm that the same `ATTENDANCE_ADMIN_PASSWORD` was set in the terminal running Flask. The password is not stored in the database.
- **PowerShell activation is blocked:** Use the current-terminal execution-policy command in the Windows setup, or run `.venv\Scripts\python.exe -m pip install -r requirements.txt` and `.venv\Scripts\python.exe server\app.py` without activating the environment.

## Privacy and Limitations

This is a local prototype, not a production biometric or identity-verification system. Its OpenCV LBPH matcher is sensitive to lighting, pose, and image quality and does not provide liveness or spoof detection. Do not rely on facial matching alone to make attendance decisions. Review attendance records and provide a non-biometric check-in alternative. Obtain appropriate student/guardian consent and follow applicable school policies and laws. Face crops are sensitive biometric data: restrict access to the computer, protect backups, and delete records when no longer needed.

The included Flask server is a development server bound to `127.0.0.1`. It is intended for use on the same computer only; do not deploy it or expose it to a network as-is. The admin password is a single shared password, not separate staff accounts.
