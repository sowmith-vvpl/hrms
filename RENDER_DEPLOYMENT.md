# HRMS Backend Deployment to Render.com

This guide walks through deploying the HRMS backend to Render.com with Supabase PostgreSQL.

## Prerequisites

- GitHub account with HRMS repo access
- Render.com account (free tier available)
- Supabase PostgreSQL database connection string

## Step 1: Prepare Supabase Connection String

From your Supabase dashboard:
1. Go to **Settings** → **Database**
2. Copy the connection string (looks like `postgresql://user:password@db.xxxxx.supabase.co:5432/postgres`)
3. Keep this safe - you'll need it for Render

## Step 2: Deploy Backend to Render

### Option A: Connect via GitHub (Recommended)

1. Go to [Render Dashboard](https://dashboard.render.com)
2. Click **New +** → **Web Service**
3. Connect your GitHub account and select the `sowmith-vvpl/hrms` repository
4. Configure the service:
   - **Name**: `hrms-backend`
   - **Environment**: `Python 3`
   - **Build Command**: `pip install -r backend/requirements.txt`
   - **Start Command**: `cd backend && gunicorn -w 4 -k uvicorn.workers.UvicornWorker -b 0.0.0.0:$PORT main:app`
   - **Plan**: Free (or paid if needed)

5. Add Environment Variables:
   - `ENVIRONMENT` = `production`
   - `DEBUG` = `false`
   - `ENABLE_DOCS` = `false`
   - `DATABASE_URL` = (paste your Supabase connection string)
   - `SECRET_KEY` = Generate with: `python -c "import secrets; print(secrets.token_hex(64))"`
   - `HOST` = `0.0.0.0`
   - `PORT` = `8000`
   - `CORS_ORIGINS` = `https://your-vercel-frontend-domain.vercel.app` (we'll set this after frontend deployment)

6. Click **Create Web Service**

7. Wait for deployment to complete (~5 min)

8. Note the backend URL (e.g., `https://hrms-backend.onrender.com`)

### What Happens on Startup

When the backend starts, it automatically:
- ✅ Creates all database tables (from SQLAlchemy models)
- ✅ Seeds default RBAC roles (Super Admin, HR Executive, HR Manager)
- ✅ Syncs shared departments
- ✅ No manual migrations needed!

## Step 3: Deploy Frontend to Vercel

1. Go to [Vercel Dashboard](https://vercel.com)
2. Click **New Project** → Import from GitHub
3. Select the HRMS repository
4. Configure:
   - **Root Directory**: `frontend`
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
   - **Install Command**: `npm install`

5. Add Environment Variables:
   - `VITE_SUPABASE_URL` = Your Supabase URL
   - `VITE_SUPABASE_ANON_KEY` = Your Supabase Anon Key
   - `VITE_API_BASE_URL` = `https://hrms-backend.onrender.com` (from Step 2)

6. Click **Deploy**

7. Wait for deployment to complete (~2 min)

8. Note the frontend URL (e.g., `https://hrms.vercel.app`)

## Step 4: Update Backend CORS

Now that you have the frontend URL:

1. Go back to Render dashboard
2. Find your `hrms-backend` service
3. Go to **Settings** → **Environment**
4. Update `CORS_ORIGINS` to match your Vercel frontend URL
5. Click **Save**
6. Service will automatically redeploy (~1 min)

## Step 5: Test the Deployment

### Test Backend Health
```bash
curl https://hrms-backend.onrender.com/api/health
# Should return: {"status": "healthy"}
```

### Test Frontend
1. Open your Vercel frontend URL
2. You should see the HRMS login page
3. Try creating an account or logging in with Supabase Auth
4. After Supabase login, backend sync endpoint creates/updates the user
5. You should be redirected to the dashboard

### Check Backend Logs
In Render dashboard:
- Go to your `hrms-backend` service
- Click **Logs** tab
- You should see:
  - `Database tables verified/created`
  - `Default RBAC roles seeded` (or `already exist` if redeployed)
  - `Shared departments synced`

## Troubleshooting

### "Database connection failed"
- Verify `DATABASE_URL` is correct in Render environment variables
- Check Supabase is running and accessible
- Render logs will show the exact error

### "CORS blocked" in frontend
- Make sure `CORS_ORIGINS` in backend env vars matches your Vercel URL exactly
- Wait 1-2 min for backend to redeploy after CORS update

### "Login not working"
- Check Supabase credentials in frontend `.env`
- Verify backend sync endpoint is reachable: `POST /api/auth/sync-supabase`
- Check browser DevTools Network tab for failed requests

### "Tables missing"
- Backend auto-creates tables on startup
- Check Render logs for creation status
- If tables still missing, restart service from Render dashboard

## Production Considerations

### Security
- ✅ `DEBUG=false` and `ENABLE_DOCS=false` are set
- ✅ `SECRET_KEY` is a strong random string
- ✅ Database password is in `DATABASE_URL` - don't log this
- Keep CORS_ORIGINS specific (not `*`) in production

### Performance
- Render free tier sleeps after 15 min inactivity (normal for testing)
- For production, upgrade to paid plan or use UptimeRobot to keep alive
- PostgreSQL queries are optimized with indexes auto-created on startup

### Backups
- Supabase automatically backs up PostgreSQL
- Configure backup frequency in Supabase settings

### Monitoring
- Check Render logs regularly for errors
- Set up email alerts in Render settings
- Monitor Supabase usage dashboard

## Free Tier Limits

- Render: 750 hrs/month (always running ~31 days) or sleepy instances
- Supabase PostgreSQL: 500 MB, 2 concurrent connections
- Vercel: Unlimited deployments, generous free tier

**Estimated Cost: $0** for 1-2 months testing phase

## Next Steps

1. Create a Super Admin user via the backend:
   ```bash
   # Use Supabase Auth to create account
   # Then backend /api/auth/sync-supabase creates local user
   # Assign Super Admin role via /api/auth/users/{id}/role endpoint
   ```

2. Set up monitoring and alerting
3. Plan migration to paid tier before production
4. Configure automated backups and disaster recovery

---

For detailed troubleshooting, check:
- Render logs: Dashboard → Service → Logs
- Supabase logs: Dashboard → Logs
- Browser console: DevTools → Console
- Network requests: DevTools → Network
