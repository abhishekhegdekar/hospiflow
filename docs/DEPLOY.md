# Deploying HospiFlow for free

| Part | Service | Why |
|---|---|---|
| App | **Render** (free web service) | Runs the Django app. No card needed. |
| Database | **Neon** (free PostgreSQL) | Render's own free database is deleted after 30 days, and Neon's isn't. |
| Keep-alive | **UptimeRobot** (free monitor) | Render's free tier sleeps after 15 minutes without traffic. A ping every 5 to 10 minutes keeps it awake. |

Free-tier limits change, so check each service's pricing page when you sign up.

## 1. Push to GitHub
Make sure the repository is on GitHub and **public**, so recruiters can see it.

## 2. Create the database on Neon
1. Go to https://neon.tech and sign up with GitHub.
2. Create a project named `hospiflow` and choose the region closest to India (Singapore if it's offered).
3. Copy the **connection string**. It looks like `postgresql://...neon.tech/neondb?sslmode=require`.

## 3. Create the app on Render
1. Go to https://render.com and sign up with GitHub.
2. Click **New → Blueprint** and pick your `hospiflow` repository. Render reads `render.yaml`.
3. When it asks for `DATABASE_URL`, paste the Neon connection string.
4. Click **Apply**. The first build takes about 3 to 5 minutes. It installs everything, migrates the database and loads the demo data.
5. Your site will be at `https://hospiflow-xxxx.onrender.com`.

If Blueprint isn't available, use **New → Web Service** instead:
- Build command: `./build.sh`
- Start command: `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 1 --threads 4`
- Environment: `PYTHON_VERSION=3.13.1`, `DEBUG=0`, `SECRET_KEY=<any long random text>`, `DATABASE_URL=<Neon string>`

## 4. Keep it awake with UptimeRobot
1. Go to https://uptimerobot.com and create a free account.
2. **Add New Monitor** → type **HTTP(s)**.
3. URL: `https://<your-app>.onrender.com/healthz/`
4. Interval: **5 minutes**. Save it.

This check is deliberately light: it never touches the database, so the free Neon database can still sleep when nobody is using the site (Render pings it every few seconds). For a full check including the database, open `/healthz/?deep=1`.

## 5. Final touches
- Add the live link to the top of `README.md` and to your resume.
- In GitHub, open the repository's **About** section (the gear icon) and add the website link and topics such as `django`, `python`, `healthcare` and `hospital-management`.

## Using it for real (not a demo)
Set `DEMO_MODE=0` and `SHOW_DEMO_LOGINS=0`, create a real admin with `python manage.py createsuperuser`, and change every password.
