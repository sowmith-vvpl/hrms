# Setup: Vercel (Frontend) + Supabase (Backend) - 1 Month Testing

## Quick Setup (30 minutes)

### 1. Supabase Setup

1. Go to supabase.com → Create account
2. Create new project:
   - Name: `hrms-test`
   - Region: Asia (Singapore)
   - Save password
3. Wait for provisioning (5-10 min)
4. Go to Settings → Database → Connection Info
5. Copy connection string:
   ```
   postgresql://postgres:PASSWORD@db.xxxxx.supabase.co:5432/postgres
   ```

### 2. Migrate Database

```bash
# Export from local
pg_dump -U postgres -h localhost hrms_database > backup.sql

# Import to Supabase
psql postgresql://postgres:PASSWORD@db.xxxxx.supabase.co:5432/postgres < backup.sql

# Verify
psql postgresql://postgres:PASSWORD@db.xxxxx.supabase.co:5432/postgres
postgres=> \dt
```

### 3. Backend Deployment (Choose one)

**Option A: Railway.app (Easiest)**

```bash
# 1. Go to railway.app → New Project → Import from GitHub
# 2. Select your repo
# 3. Add env vars in Railway dashboard:
DATABASE_URL=postgresql://postgres:PASSWORD@db.xxxxx.supabase.co:5432/postgres
CORS_ORIGINS=https://your-app.vercel.app

# 4. Deploy automatically
# 5. Get backend URL from Railway dashboard
```

**Option B: Keep on Your VPS**

```bash
# Just update connection string in .env
SQLALCHEMY_DATABASE_URL=postgresql://postgres:PASSWORD@db.xxxxx.supabase.co:5432/postgres
```

### 4. Frontend - Vercel Deployment

```bash
# 1. Go to vercel.com → New Project
# 2. Import your GitHub repo
# 3. Select "frontend" folder (if monorepo)
# 4. Add environment variables:
VITE_API_BASE_URL=https://your-backend-domain.com/api
VITE_SUPABASE_URL=https://xxxxx.supabase.co
VITE_SUPABASE_ANON_KEY=eyJ...

# 5. Deploy
# 6. Your app is live at: https://your-app.vercel.app
```

## Backend Files to Update

### `backend/.env`

```env
SQLALCHEMY_DATABASE_URL=postgresql://postgres:PASSWORD@db.xxxxx.supabase.co:5432/postgres
CORS_ORIGINS=http://localhost:5173,https://your-app.vercel.app
```

### `backend/requirements.txt` (Add if using Railway)

```
fastapi==0.100.0
uvicorn==0.23.0
sqlalchemy==2.0.0
psycopg2-binary==2.9.0
python-dotenv==1.0.0
```

## Frontend Files to Update

### `frontend/.env`

```env
VITE_API_BASE_URL=https://your-backend-url.com/api
VITE_SUPABASE_URL=https://xxxxx.supabase.co
VITE_SUPABASE_ANON_KEY=eyJ...
```

### `frontend/vite.config.js`

```javascript
export default {
  server: {
    proxy: {
      '/api': {
        target: process.env.VITE_API_BASE_URL,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, '')
      }
    }
  }
}
```

## Testing

```bash
# Backend health
curl https://your-backend-url.com/health

# Frontend
https://your-app.vercel.app
```

## Done! 

Your app is now running on Vercel + Supabase for testing.
