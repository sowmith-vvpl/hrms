# HRMS Deployment to Vercel (Single Project - Frontend + Backend)

This guide walks through deploying both frontend (Vite + React) and backend (FastAPI) together on Vercel as a single project.

## Architecture

```
Vercel Project: https://hrms.vercel.app
├─ /                    → frontend/dist (Vite build)
├─ /api/health          → Backend health check
├─ /api/auth/*          → Backend auth endpoints
├─ /api/employees/*     → Backend API routes
└─ /api/...             → All other API routes
```

**All API calls stay same-origin** → no CORS issues!

## Prerequisites

- GitHub account with HRMS repo access
- Vercel account (free tier)
- Supabase PostgreSQL connection string

## Step 1: Prepare GitHub Repository

The repository is already configured:

✅ `/vercel.json` - Routing configuration for Vercel
✅ `/api/index.py` - Serverless entrypoint for FastAPI
✅ `frontend/.env` - API base URL set to `/api`
✅ `backend/app/core/startup.py` - Database initialization module
✅ `backend/main.py` - Updated with serverless initialization

## Step 2: Create Vercel Project

1. Go to [Vercel Dashboard](https://vercel.com/dashboard)
2. Click **Add New...** → **Project**
3. Import from GitHub:
   - **Repository**: `sowmith-vvpl/hrms`
   - **Framework Preset**: Leave empty (or select "Other")
4. Click **Import**

## Step 3: Configure Environment Variables

After importing, go to **Settings** → **Environment Variables** and add:

**Production Variables:**

```
ENVIRONMENT = production
DEBUG = false
ENABLE_DOCS = false
HOST = 0.0.0.0
PORT = 3000
database_url = postgresql://user:password@db.xxxxx.supabase.co:5432/postgres
SECRET_KEY = {generate with: python -c "import secrets; print(secrets.token_hex(64))"}
CORS_ORIGINS = https://hrms.vercel.app
ALLOWED_HOSTS = *.vercel.app
ALLOW_WILDCARD_IN_PRODUCTION = false
```

Replace:
- `database_url`: Your Supabase PostgreSQL connection string
- `SECRET_KEY`: Generate a strong random key

## Step 4: Configure Build Settings

1. In Vercel project settings:
   - **Build Command**: `cd frontend && npm install && npm run build`
   - **Output Directory**: `frontend/dist`
   - **Install Command**: Leave default
   - **Dev Command**: Leave default

2. Click **Save**

## Step 5: Deploy

1. Click **Deploy** in Vercel dashboard
2. Wait for deployment (~3-5 min):
   - Installs dependencies
   - Builds frontend (Vite)
   - Packages backend (FastAPI)
   - On first request, initializes database (creates tables + seeds roles)

3. Once deployed, note your Vercel URL (e.g., `https://hrms.vercel.app`)

## Step 6: Test the Deployment

### Test Backend Health
```bash
curl https://hrms.vercel.app/api/health
# Expected: {"status": "healthy"}
```

### Test Frontend
1. Open `https://hrms.vercel.app`
2. See the HRMS login page
3. Try signing up with Supabase Auth
4. After signup, backend sync creates local user
5. Login successful → redirected to dashboard

### Check Logs
In Vercel dashboard:
- Go to your project
- Click **Deployments** → Latest deployment → **Functions** tab
- Click on the `/api` function
- View real-time logs:
  - `Initializing database...`
  - `Database tables verified/created`
  - `Default RBAC roles seeded`

## What Happens on First Request

When someone accesses `https://hrms.vercel.app/api/health`:

1. Vercel routes request to `/api/index.py`
2. FastAPI app boots (from `backend/main.py`)
3. Lifespan event fires → `initialize_database()` called
4. All tables created (if missing)
5. Default RBAC roles seeded (if missing)
6. Response sent to client

This all happens in <1 second on first request, then cached in memory.

## Frontend Configuration

The frontend is pre-configured:

- `VITE_API_BASE_URL=/api` → All API calls go to same domain
- No CORS issues (same-origin)
- Works on Vercel, localhost, Docker, etc.

## Backend Configuration

The backend handles both environments:

**On Traditional Server (Render, VPS, etc.):**
- Lifespan event fires on startup
- Database initialized immediately
- Ready to serve requests

**On Vercel Serverless:**
- Lifespan event may not fire
- Middleware checks on first request
- Database initialized on first API call
- Subsequent requests use cached initialization

Both paths guarantee database is ready before processing requests.

## Troubleshooting

### "Database connection failed" on first request
- Verify `database_url` in Vercel env vars is correct
- Check Supabase is running and accessible
- Wait 10-15 seconds for first initialization
- Refresh the page

### "CORS blocked" or API 404
- Check routing: `curl https://hrms.vercel.app/api/health`
- Verify `/api/index.py` exists
- Check `vercel.json` rewrites are configured
- Redeploy: Vercel dashboard → Deployments → Redeploy

### "Login not working"
- Check Supabase credentials in frontend `.env`
- Verify backend can reach Supabase
- Check `/api/auth/sync-supabase` endpoint: test with curl
- Check browser DevTools → Network for failed requests

### Deployment stuck or timing out
- Backend initialization may take >30 seconds if tables are large
- Vercel free tier has 10 second timeout for serverless functions
- Solution: Use paid tier or increase function timeout in `vercel.json` → `maxDuration`

### "Tables missing" or "Role not found" on login
- Database creation works, but doesn't persist (Vercel is stateless)
- Check Supabase dashboard to verify tables exist
- Retry login - should work on second attempt

## Production Checklist

- [x] Frontend builds without errors (Vite)
- [x] Backend imports without errors (FastAPI)
- [x] Database initialization works (create_all + seed roles)
- [x] CORS disabled (same-origin, no cross-domain requests)
- [ ] SECRET_KEY is strong (64 hex characters)
- [ ] database_url is set correctly
- [ ] CORS_ORIGINS matches Vercel domain
- [ ] DEBUG=false and ENABLE_DOCS=false
- [ ] Test login flow end-to-end
- [ ] Check Vercel function logs for errors

## Performance Notes

- **First request**: ~2-5 seconds (database init + cold start)
- **Subsequent requests**: <100ms (warm)
- **Vercel free tier**: May sleep after 15 minutes idle
- **Recommended**: Upgrade to Vercel Pro ($20/mo) for production

## Free Tier Limits

- **Vercel**: 100 GB bandwidth/month, unlimited deployments
- **Supabase PostgreSQL**: 500 MB storage, 2 connections
- **Total cost**: $0 (Supabase free tier covers database)

## Upgrade Path

As your HRMS grows:

1. **Small team** (1-50 users): Vercel free tier works fine
2. **Growing** (50-500 users): 
   - Upgrade Vercel to Pro ($20/mo)
   - Upgrade Supabase to Pro ($25/mo)
3. **Large** (500+ users):
   - Move to Render + dedicated PostgreSQL
   - Or Vercel + managed PostgreSQL (AWS RDS, etc.)

## Next Steps

1. **Monitor**: Check Vercel Logs regularly
2. **Backup**: Configure Supabase automated backups
3. **Testing**: Run automated tests on deployment
4. **Analytics**: Set up error tracking (Sentry, etc.)
5. **Custom Domain**: Point `hrms.company.com` → Vercel project

---

**Status**: Deployed to Vercel ✅
**Domain**: `https://hrms.vercel.app`
**Database**: Supabase PostgreSQL (auto-initialized)
**Cost**: Free tier (~$0/month)
