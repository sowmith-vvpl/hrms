# Completely FREE Deployment - Vercel + Supabase + Render

## All Free Tiers (First 1-2 Months)

### Services Used
1. **Frontend**: Vercel (Free - unlimited deployments, 100GB bandwidth)
2. **Backend**: Render.com (Free - 15min auto-sleep, need to keep alive)
3. **Database**: Supabase (Free - 500MB, 1GB bandwidth)
4. **Keep-Alive**: UptimeRobot (Free - ping every 10min)

---

## 1. Supabase Setup (5 minutes)

### Create Project

```
1. Go to https://supabase.com
2. Sign up with GitHub (free)
3. Click "New project"
4. Project name: hrms-free
5. Database password: [Create strong one - save it]
6. Region: Asia (Singapore)
7. Click "Create new project"
8. Wait 10 minutes...
```

### Get Connection Details

After creation, go to **Settings → Database → Connection pooling**

```
Save these:

Host: db.xxxxx.supabase.co
Port: 5432 (or 6543 for pooling)
Database: postgres
User: postgres
Password: [your password]

Connection string:
postgresql://postgres:PASSWORD@db.xxxxx.supabase.co:5432/postgres
```

### Migrate Database

```bash
# Export from your local DB
pg_dump -U postgres -h localhost hrms_database > backup.sql

# Import to Supabase
psql postgresql://postgres:PASSWORD@db.xxxxx.supabase.co:5432/postgres < backup.sql

# Test
psql postgresql://postgres:PASSWORD@db.xxxxx.supabase.co:5432/postgres
postgres=> SELECT COUNT(*) FROM candidates;
postgres=> \q
```

---

## 2. Backend on Render.com (5 minutes)

Render.com has FREE tier but app goes to sleep after 15 min of inactivity. We'll keep it alive with UptimeRobot.

### Step 1: Prepare Backend

Create `Dockerfile` in backend root:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y gcc && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "$PORT"]
```

Create `.dockerignore`:

```
__pycache__
*.pyc
.env.local
.git
.pytest_cache
.venv
venv
uploads
```

Update `backend/main.py` to read PORT from environment:

```python
import os
import uvicorn

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=port,
        reload=False
    )
```

### Step 2: Deploy to Render

```
1. Go to https://render.com
2. Sign up with GitHub (free)
3. Click "New +" → "Web Service"
4. Connect your GitHub repository
5. Configure:
   - Name: hrms-api
   - Environment: Docker
   - Region: Singapore or closest to you
6. Click "Create Web Service"
7. Wait 5 minutes for build and deploy...
```

### Step 3: Add Environment Variables

In Render dashboard:

1. Go to your service → Environment
2. Add variables:

```
DATABASE_URL=postgresql://postgres:PASSWORD@db.xxxxx.supabase.co:5432/postgres
CORS_ORIGINS=http://localhost:5173,https://your-app.vercel.app
JWT_SECRET=your-random-secret-key-here
ENVIRONMENT=staging
```

3. Click "Save and Deploy"

### Step 4: Get Your Backend URL

After deployment, copy the URL from Render dashboard (looks like):
```
https://hrms-api.onrender.com
```

---

## 3. Frontend on Vercel (5 minutes)

### Step 1: Prepare Frontend

Create `frontend/.env`:

```env
VITE_API_BASE_URL=https://hrms-api.onrender.com/api
```

Verify `package.json` has build script:

```json
{
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview"
  }
}
```

### Step 2: Deploy to Vercel

```
1. Go to https://vercel.com
2. Sign up with GitHub (free)
3. Click "New Project"
4. Click "Import Git Repository"
5. Select your HRMS repository
6. Configure:
   - Framework: React
   - Root Directory: frontend (if monorepo)
   - Build Command: npm run build
   - Output Directory: dist
7. Add environment variable:
   VITE_API_BASE_URL = https://hrms-api.onrender.com/api
8. Click "Deploy"
9. Wait 2-3 minutes...
```

After deployment, your app URL is shown (like):
```
https://hrms-app.vercel.app
```

---

## 4. Keep Backend Alive (Free)

Render's free tier sleeps after 15 minutes. Keep it awake with **UptimeRobot** (free):

### Setup UptimeRobot

```
1. Go to https://uptimerobot.com
2. Sign up (free)
3. Click "Add New Monitor"
4. Configure:
   - Monitor Type: HTTP(s)
   - Friendly Name: HRMS Backend
   - URL: https://hrms-api.onrender.com/health
   - Monitoring Interval: 5 minutes
   - Alert Contact: [add your email]
5. Click "Create Monitor"
```

This will ping your backend every 5 minutes, keeping it awake!

---

## 5. Test Everything

### Backend Health

```bash
curl https://hrms-api.onrender.com/health
# Should return: {"status": "ok"}
```

### Database Connection

```bash
curl -H "Authorization: Bearer YOUR_TOKEN" \
  https://hrms-api.onrender.com/api/recruitment/candidates

# Should return: {"items": [], "total": 0, ...}
```

### Frontend

Open in browser:
```
https://hrms-app.vercel.app
```

Should load without errors!

---

## 6. Free Tier Limits

| Service | Free Tier | Limit | Notes |
|---------|-----------|-------|-------|
| Vercel | Hobby | 100GB bandwidth | Enough for ~1M requests |
| Supabase | Free | 500MB database | For small test data |
| Render | Free | 750 hours/month | ~25 hours/day, sleeps after 15min inactivity |
| UptimeRobot | Free | 50 monitors | Keeps backend awake |

---

## 7. Cost Breakdown

| Service | Cost | Why Free |
|---------|------|---------|
| Vercel | $0 | Hobby tier |
| Supabase | $0 | Free tier (500MB) |
| Render | $0 | Free tier (sleeps ok) |
| UptimeRobot | $0 | Free tier |
| **Total** | **$0** | Completely FREE! |

---

## 8. Environment Variables Summary

### Backend (Render)

```
DATABASE_URL=postgresql://postgres:PASSWORD@db.xxxxx.supabase.co:5432/postgres
CORS_ORIGINS=http://localhost:5173,https://hrms-app.vercel.app
JWT_SECRET=your-secret-key
ENVIRONMENT=staging
```

### Frontend (Vercel)

```
VITE_API_BASE_URL=https://hrms-api.onrender.com/api
```

---

## 9. After 1-2 Months - Upgrade if Needed

If you need:
- **More database space**: Supabase Pro ($25/mo)
- **Backend not to sleep**: Render Pro ($12/mo)
- **Better performance**: Vercel Pro ($20/mo)

But keep testing for free first!

---

## 10. Troubleshooting

### "Backend is offline"

Render free tier sleeps. Wait 1-2 min then refresh. UptimeRobot will keep it alive.

### "Database connection failed"

Check password in connection string. Special chars need URL encoding.

### "CORS error"

Make sure Vercel URL is in CORS_ORIGINS in backend.

### "Frontend loads but no data"

Check Network tab → API calls → see the error response from backend.

---

## Quick Checklist

- [ ] Supabase project created
- [ ] Database migrated to Supabase
- [ ] Backend deployed to Render
- [ ] Frontend deployed to Vercel
- [ ] UptimeRobot keeping backend alive
- [ ] All environment variables set
- [ ] Test everything works
- [ ] Ready to test for 1-2 months free!

---

## Your URLs

After setup:

```
Frontend: https://hrms-app.vercel.app
Backend API: https://hrms-api.onrender.com/api
Database: Supabase managed
```

**Total cost: $0 for 1-2 months!**

---

## Need Help?

- Vercel docs: https://vercel.com/docs
- Supabase docs: https://supabase.com/docs
- Render docs: https://render.com/docs
- UptimeRobot: https://docs.uptimerobot.com
