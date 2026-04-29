# NeuraTend AI - Smart Campus System (Local)

Fully local: Flask + SQLite + vanilla HTML/CSS/JS. No cloud, no React, no external services.

## Run

```bash
pip install -r requirements.txt
python server.py
```

Open: http://127.0.0.1:5000

## Demo accounts
- Admin - `admin@neuratend.local` / `admin123`
- Teacher - `teacher@neuratend.local` / `teacher123`
- Student - `aman@neuratend.local` / `student123`

## Campus
- Government Degree College Anantnag - 33.7313, 75.1485, radius 250 m
- Attendance window: 09:00-09:15

## Features
Auth (student/teacher/admin), face-scan attendance (webcam + simulated identity),
geofence + time validation, academic marks, trust score, SOS, wellness, events
with check-in, complaints, analytics, anomaly detection, emergency mode, admin
dev toggles to bypass geo/time during testing.
