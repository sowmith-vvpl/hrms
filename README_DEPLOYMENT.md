# HRMS - Ready to Deploy! 🚀

Your HRMS application is fully configured and ready to deploy to Vercel (or any other platform).

## 📋 What Was Configured

### ✅ Frontend (Vite + React)
- Uses `/api` as base URL (no CORS needed on same domain)
- Supabase Auth integration
- Builds to `frontend/dist`
- Ready for Vercel

### ✅ Backend (FastAPI)
- Supabase PostgreSQL support
- Automatic database initialization
- RBAC role seeding
- Serverless-safe (works on Vercel)
- API routes at `/api/*`

### ✅ Vercel Configuration
- `vercel.json` - Unified routing (frontend + backend)
- `/api/index.py` - Serverless entrypoint
- Automatic builds and deployments from GitHub

### ✅ Database
- PostgreSQL via Supabase (free tier: 500 MB)
- Auto-creates tables on first startup
- Auto-seeds RBAC roles
- No manual migrations needed

## 🚀 Deploy in 10 Minutes

### Quick Start (Vercel Recommended)

**Read**: `VERCEL_QUICK_START.md` (5 min read + 10 min deploy)

Steps:
1. Create Vercel project (import from GitHub)
2. Add environment variables (database_url, SECRET_KEY)
3. Click Deploy
4. Done!

### Full Documentation

- **Vercel (Easiest)** → `VERCEL_SINGLE_PROJECT.md`
- **Render + Vercel** → `RENDER_DEPLOYMENT.md`
- **All Options** → `DEPLOYMENT_OPTIONS.md`

## 🏗️ Architecture (After Deployment)

```
User Browser
     │
     ├─ GET https://hrms.vercel.app
     │     ↓ Vercel serves frontend/dist (Vite build)
     │     ↓ React app boots, shows login page
     │
     └─ POST https://hrms.vercel.app/api/auth/login
           ↓ Vercel routes to /api/index.py (serverless)
           ↓ FastAPI processes request
           ↓ SQLAlchemy queries Supabase PostgreSQL
           ↓ Response sent back (same domain, no CORS!)

Result: HRMS fully functional, all requests on same domain!
```

## 📊 Repository Structure

```
hrms/
├── frontend/              # React + Vite app
│   ├── src/              # Source code
│   ├── dist/             # Built app (deployed to Vercel)
│   ├── .env              # Frontend env vars
│   └── vite.config.js    # Vite configuration
│
├── backend/              # FastAPI app
│   ├── main.py          # FastAPI entrypoint
│   ├── app/             # Application modules
│   ├── requirements.txt  # Python dependencies
│   └── .env             # Backend env vars
│
├── api/                 # Vercel serverless entrypoint
│   └── index.py         # Routes to FastAPI
│
├── vercel.json          # Vercel configuration
├── .env.vercel          # Vercel env template
│
└── Deployment guides:
    ├── VERCEL_QUICK_START.md           # 10-min deploy guide
    ├── VERCEL_SINGLE_PROJECT.md        # Detailed guide
    ├── RENDER_DEPLOYMENT.md            # Alternative option
    └── DEPLOYMENT_OPTIONS.md           # Compare all options
```

## ⚙️ Environment Variables Needed

For Vercel deployment, set these in Vercel Settings:

```
ENVIRONMENT=production
DEBUG=false
ENABLE_DOCS=false
HOST=0.0.0.0
PORT=3000
database_url=postgresql://...  # From Supabase
SECRET_KEY=...                 # 64 hex chars, generate with Python
CORS_ORIGINS=https://hrms.vercel.app
ALLOWED_HOSTS=*.vercel.app
ALLOW_WILDCARD_IN_PRODUCTION=false
```

## 🔄 Deployment Flow

1. **Push to GitHub** → Automatic webhook to Vercel
2. **Vercel builds**: 
   - `npm install && npm run build` (frontend)
   - Packages backend Python files
3. **Vercel deploys**:
   - Frontend assets served at `/`
   - Backend routes at `/api/*`
4. **First request**:
   - FastAPI initializes database
   - Creates all tables
   - Seeds default RBAC roles
5. **Subsequent requests**: 
   - Instant responses (database cached)

## 💰 Cost Estimate

For 1-2 months testing phase:

| Service | Free Tier | Cost |
|---------|-----------|------|
| Vercel | 100 GB bandwidth | $0 |
| Supabase PostgreSQL | 500 MB | $0 |
| **Total** | | **$0** |

After scaling:
- Vercel Pro: $20/month
- Supabase Pro: $25/month
- Total: $45/month (supports 100+ users)

## ✅ Pre-Deployment Checklist

- [x] Frontend builds locally (`npm run build`)
- [x] Backend imports without errors
- [x] Database initialization works (auto create_all)
- [x] RBAC roles seed automatically
- [x] Supabase connection string is correct
- [x] Frontend uses `/api` as base URL
- [x] No hardcoded API domains
- [x] Vercel configuration in place
- [x] Environment variables documented

## 🧪 Post-Deployment Checklist

After deploying to Vercel:

- [ ] Test health endpoint: `curl https://hrms.vercel.app/api/health`
- [ ] Check Vercel function logs (Deployments → Functions → /api)
- [ ] Look for "Database tables verified/created" in logs
- [ ] Look for "Default RBAC roles seeded" in logs
- [ ] Load frontend at https://hrms.vercel.app
- [ ] Test login with Supabase Auth
- [ ] Check backend sync creates user
- [ ] Access dashboard and test a feature
- [ ] Check Supabase dashboard for created tables

## 🐛 Troubleshooting

**"Database connection failed"**
- Check `database_url` in Vercel env vars
- Verify Supabase is running
- Check connection string format

**"Module not found" or "api not found"**
- Verify all files pushed to GitHub
- Check `/api/index.py` exists
- Redeploy from Vercel dashboard

**"Cold start timeout"**
- Increase `maxDuration` in `vercel.json`
- Or upgrade to Vercel Pro

**"Login not working"**
- Check Supabase credentials in frontend
- Test `/api/auth/sync-supabase` endpoint
- Check browser DevTools Network tab

## 📞 Need Help?

**Documentation:**
- Vercel: https://vercel.com/docs
- FastAPI: https://fastapi.tiangolo.com
- Supabase: https://supabase.com/docs
- React: https://react.dev
- Vite: https://vitejs.dev

**Repository:**
- GitHub: https://github.com/sowmith-vvpl/hrms
- Issues: GitHub Issues tab

## 🎯 Next Steps

1. **Choose deployment option** (see `DEPLOYMENT_OPTIONS.md`)
2. **Read quick start guide** (see `VERCEL_QUICK_START.md`)
3. **Follow 5-step deployment** (10 minutes total)
4. **Test the application**
5. **Configure custom domain** (optional)
6. **Set up monitoring** (optional)

## ✨ Feature Highlights

✅ **Full-stack HRMS** (recruitment, employees, attendance, assets, etc.)
✅ **Supabase Auth** (password-less, managed authentication)
✅ **PostgreSQL Database** (reliable, scalable)
✅ **React Frontend** (modern, responsive UI)
✅ **FastAPI Backend** (fast, type-safe)
✅ **Zero CORS issues** (same domain deployment)
✅ **Free deployment** (Vercel + Supabase free tier)
✅ **Auto-initialization** (no manual migrations)
✅ **RBAC system** (role-based access control)
✅ **Production-ready** (error handling, logging)

---

**Status**: ✅ Ready to deploy
**Estimated time**: 10 minutes
**Cost**: Free tier ($0/month)
**Next step**: Read `VERCEL_QUICK_START.md` and deploy!

**Made with ❤️ for Vaibhav Vyapaar**
