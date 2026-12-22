# HRMS Deployment Checklist

## ✅ Backend Preparation Complete

- [x] Replaced MySQL with PostgreSQL (`psycopg[binary]`)
- [x] Added `gunicorn` for production WSGI server
- [x] Updated `app/core/database.py` for PostgreSQL compatibility
- [x] Updated `app/core/config.py` to accept `DATABASE_URL` env var
- [x] Added automatic RBAC role seeding in `main.py` on startup
- [x] All database tables auto-created on first startup
- [x] No manual migrations required
- [x] Created `.env.example` with all required variables
- [x] Created `render.yaml` for one-click deploy configuration

## 📋 Deployment Steps

### Phase 1: Backend (Render) - [30 mins]
- [ ] Create Render.com account (free tier)
- [ ] Get Supabase PostgreSQL connection string
- [ ] Connect HRMS GitHub repo to Render
- [ ] Configure backend service:
  - Root directory: `backend/`
  - Build: `pip install -r requirements.txt`
  - Start: `gunicorn -w 4 -k uvicorn.workers.UvicornWorker -b 0.0.0.0:$PORT main:app`
- [ ] Add environment variables (see `.env.example`)
- [ ] Deploy and wait for first startup
- [ ] Check logs for "Database tables verified" and "RBAC roles seeded"
- [ ] Note backend URL (e.g., `https://hrms-backend.onrender.com`)
- [ ] Test health endpoint: `curl https://hrms-backend.onrender.com/api/health`

### Phase 2: Frontend (Vercel) - [20 mins]
- [ ] Create Vercel account (free tier)
- [ ] Connect HRMS GitHub repo to Vercel
- [ ] Configure frontend deployment:
  - Root directory: `frontend/`
  - Build command: `npm run build`
  - Output directory: `dist`
- [ ] Add environment variables:
  - `VITE_SUPABASE_URL` = Supabase URL
  - `VITE_SUPABASE_ANON_KEY` = Supabase Anon Key
  - `VITE_API_BASE_URL` = Backend URL from Phase 1
- [ ] Deploy and wait for completion
- [ ] Note frontend URL (e.g., `https://hrms.vercel.app`)

### Phase 3: Backend CORS Update - [5 mins]
- [ ] Go back to Render backend service
- [ ] Update `CORS_ORIGINS` env var to match frontend URL
- [ ] Save and wait for auto-redeploy
- [ ] Test CORS by accessing frontend

### Phase 4: Testing - [15 mins]
- [ ] Open frontend URL in browser
- [ ] See login page
- [ ] Sign up with Supabase Auth
- [ ] Backend sync creates local user
- [ ] Login successful, redirected to dashboard
- [ ] Verify user role and permissions
- [ ] Test a few features (recruitment, employees, etc.)

## 🔑 Required Credentials

**Supabase:**
- Project URL: `https://zqorycjcyxoddvcuqlrj.supabase.co`
- Anon Key: `sb_publishable_-P5aBPOv_BH-q7svYB1_wg_LeFr3hfY`
- Connection String: `postgresql://postgres:PASSWORD@db.xxxxx.supabase.co:5432/postgres`

**GitHub:**
- Repository: `https://github.com/sowmith-vvpl/hrms`
- Email: `sowmith.d@vaibhav-vyapaar.com`
- Username: `sowmith-vvpl`

## 📊 Architecture After Deployment

```
┌─ Vercel (Frontend) ──────────────────────────┐
│  https://hrms.vercel.app                     │
│  ├─ React + Vite                             │
│  ├─ Supabase Auth (login/password)           │
│  └─ Calls backend API via CORS               │
└──────────┬──────────────────────────────────┘
           │
           │ CORS-enabled requests
           │
┌──────────▼──────────────────────────────────┐
│ Render (Backend) ─────────────────────────── │
│ https://hrms-backend.onrender.com            │
│ ├─ FastAPI                                   │
│ ├─ Uvicorn + Gunicorn                        │
│ ├─ Bearer JWT Auth (backend token)           │
│ └─ SQLAlchemy ORM                            │
└──────────┬──────────────────────────────────┘
           │
           │ SQL queries
           │
┌──────────▼──────────────────────────────────┐
│ Supabase (Database)                          │
│ ├─ PostgreSQL                                │
│ ├─ Automatic backups                         │
│ └─ 500 MB free tier                          │
└──────────────────────────────────────────────┘
```

## 🚨 Common Issues & Fixes

| Issue | Solution |
|-------|----------|
| "Database connection failed" | Check `DATABASE_URL` in Render env vars; verify Supabase is running |
| "CORS blocked" error in browser | Update backend `CORS_ORIGINS` to match frontend URL exactly; wait 2 min for redeploy |
| "Login not working" | Check Supabase credentials in frontend `.env`; verify sync endpoint reachable |
| Render service keeps restarting | Check logs for Python syntax errors; verify all env vars are set |
| "Role/permission denied" errors | Confirm RBAC roles were seeded (check logs); may need to assign role to user |
| Slow first request after deploy | Render free tier sleeps after 15 min; first request wakes it up (~10 sec) |

## 📈 Free Tier Limits

- **Render**: 750 hrs/month (~31 days continuous OR 50 days if sleepy)
- **Vercel**: Unlimited deployments, generous free tier
- **Supabase PostgreSQL**: 500 MB storage, 2 concurrent connections
- **Total Cost**: $0 for 1-2 months testing

## 🔒 Production Pre-Checklist (before going live)

- [ ] Change `DEBUG=false` and `ENABLE_DOCS=false`
- [ ] Generate strong `SECRET_KEY` with `python -c "import secrets; print(secrets.token_hex(64))"`
- [ ] Set specific `CORS_ORIGINS` (not `*`)
- [ ] Configure `ALLOWED_HOSTS` with actual domain
- [ ] Set up monitoring (Render alerts, error logs)
- [ ] Configure Supabase backups
- [ ] Set up UptimeRobot to prevent Render sleep
- [ ] Plan upgrade to paid tier (Render starter plan ~$12/mo)
- [ ] Configure custom domain
- [ ] Set up SSL/TLS (automatic with Render)
- [ ] Load test with expected user count

## 📞 Support

- Render Docs: https://render.com/docs
- Vercel Docs: https://vercel.com/docs
- Supabase Docs: https://supabase.com/docs
- FastAPI Docs: https://fastapi.tiangolo.com
- SQLAlchemy Docs: https://docs.sqlalchemy.org

---

**Status**: Backend ready for deployment ✅
**Next**: Deploy to Render + Vercel
**Timeline**: ~90 mins total
