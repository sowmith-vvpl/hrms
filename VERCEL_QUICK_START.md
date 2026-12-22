# Vercel Deployment - Quick Start

## ✅ Repository Ready for Vercel

All files are in place and configured. No manual changes needed!

## 📋 Deployment Steps (5 minutes)

### Step 1: Create Vercel Project
1. Go to https://vercel.com
2. Sign in or create account
3. Click **Add New** → **Project**
4. **Import Git Repository**
   - Paste: `https://github.com/sowmith-vvpl/hrms`
   - Click **Import**

### Step 2: Configure Environment Variables
After import, go to **Settings** → **Environment Variables**

**Add these (copy from `.env.vercel`):**
```
ENVIRONMENT = production
DEBUG = false
ENABLE_DOCS = false
HOST = 0.0.0.0
PORT = 3000
database_url = postgresql://user:password@db.xxxxx.supabase.co:5432/postgres
SECRET_KEY = {YOUR_SECRET_HERE}
CORS_ORIGINS = https://hrms.vercel.app
ALLOWED_HOSTS = *.vercel.app
ALLOW_WILDCARD_IN_PRODUCTION = false
```

**Replace:**
- `database_url` → Your Supabase PostgreSQL connection string
- `SECRET_KEY` → Generate: `python -c "import secrets; print(secrets.token_hex(64))"`

### Step 3: Deploy
1. Click **Deploy**
2. Wait 3-5 minutes for build to complete
3. Done! Check deployment status

## 🧪 Test the Deployment

```bash
# Test backend health
curl https://your-project.vercel.app/api/health

# Expected response:
# {"status": "healthy"}

# Test frontend
# Open: https://your-project.vercel.app
# Should see login page
```

## 📁 What's Deployed

```
✅ vercel.json              - Routing configuration
✅ api/index.py              - FastAPI entrypoint
✅ frontend/dist/            - Built React app (Vite)
✅ backend/main.py           - FastAPI app
✅ backend/app/              - All backend modules
✅ backend/requirements.txt   - Python dependencies
```

## 🔄 How It Works

```
Request: https://hrms.vercel.app/api/health

1. Vercel receives request
2. Matches /api/* → routes to /api/index.py
3. /api/index.py imports FastAPI app from backend/main.py
4. FastAPI processes request
5. Response sent back (same domain, no CORS!)
```

## 🚀 First Request Flow

**First API request after deploy:**
1. Vercel cold-starts the function
2. FastAPI lifespan event fires
3. Database initialization runs:
   - Creates all tables
   - Seeds default RBAC roles
   - Syncs departments
4. Request processed
5. Response sent

**Subsequent requests:**
- Database already initialized (cached in memory)
- Requests processed instantly (<100ms)

## 🔒 Environment Variables Needed

| Variable | Value | From |
|----------|-------|------|
| `database_url` | PostgreSQL connection string | Supabase Settings → Database |
| `SECRET_KEY` | 64-char hex string | Generate with Python |
| `CORS_ORIGINS` | Your Vercel domain | Auto-detected, e.g., `https://hrms.vercel.app` |
| `ALLOWED_HOSTS` | Vercel host pattern | `*.vercel.app` |

## 🐛 Debugging

**Check logs:**
1. Vercel Dashboard → Deployments → Latest
2. Click **Functions** tab
3. Click `/api` function
4. View real-time logs

**Common issues:**
- "Database connection failed" → Check `database_url` env var
- "Module not found" → Check all files are committed to GitHub
- "Cold start timeout" → Increase `maxDuration` in `vercel.json` (default: 30s)

## 📊 Architecture

```
┌─────────────────────────────┐
│   Vercel Project            │
│                             │
│  ┌──────────────────────┐  │
│  │ Frontend (Vite)      │  │  Serves at /
│  │ React + TypeScript   │  │
│  │ 450 KB (gzipped)     │  │
│  └──────────────────────┘  │
│           │                │
│           └──→ Calls /api  │
│                (same-origin)
│  ┌──────────────────────┐  │
│  │ Backend (FastAPI)    │  │  Serves at /api/*
│  │ Python 3.11          │  │
│  │ SQLAlchemy + Uvicorn │  │
│  └──────────────────────┘  │
│           │                │
│           └──→ Supabase    │  PostgreSQL
│           (db.xxxxx...)    │
│                             │
└─────────────────────────────┘

All requests on same domain: NO CORS! ✅
```

## 💰 Free Tier Coverage

- **Vercel**: 100 GB bandwidth/month ✅
- **Supabase PostgreSQL**: 500 MB storage ✅
- **Total monthly cost**: $0 ✅

## 🎯 Next Steps

1. ✅ Create Vercel project (5 min)
2. ✅ Set environment variables (2 min)
3. ✅ Deploy (3 min)
4. ✅ Test API endpoints (2 min)
5. ✅ Test frontend login (5 min)
6. ⏭️  Add custom domain (optional)
7. ⏭️  Set up monitoring (optional)
8. ⏭️  Configure backups (optional)

## 📞 Support

- **Vercel Docs**: https://vercel.com/docs
- **FastAPI Docs**: https://fastapi.tiangolo.com
- **Supabase Docs**: https://supabase.com/docs

---

**Repository**: https://github.com/sowmith-vvpl/hrms
**Deployment Target**: Vercel
**Status**: ✅ Ready to deploy
**Estimated Time**: 10 minutes
