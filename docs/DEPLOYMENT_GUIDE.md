# Quick Deployment Guide

## Backend Deployment on EC2/DigitalOcean

### 1. Server Setup (Ubuntu 22.04)

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install dependencies
sudo apt install -y python3-pip python3-venv postgresql postgresql-contrib nginx git

# Create application user
sudo useradd -m -s /bin/bash appuser
sudo -u appuser mkdir -p /home/appuser/expense-tracker
```

### 2. Clone & Setup Application

```bash
cd /home/appuser/expense-tracker

# Clone your repository
git clone <your-repo-url> .

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Create .env file
cat > .env << EOF
DEBUG=False
DATABASE_URL=postgresql://appuser:password@localhost:5432/expense_tracker
JWT_SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
OPENAI_API_KEY=your_openai_key
ONESIGNAL_API_KEY=your_onesignal_key
TIMEZONE=Asia/Karachi
EOF

chmod 600 .env
```

### 3. Database Setup

```bash
# Connect to PostgreSQL
sudo -u postgres psql

# Create database and user
CREATE DATABASE expense_tracker;
CREATE USER appuser WITH PASSWORD 'secure_password';
ALTER ROLE appuser SET client_encoding TO 'utf8';
ALTER ROLE appuser SET default_transaction_isolation TO 'read committed';
ALTER ROLE appuser SET default_transaction_deferrable TO ON;
ALTER ROLE appuser SET default_transaction_level TO 'read committed';
GRANT ALL PRIVILEGES ON DATABASE expense_tracker TO appuser;
\q

# Run migrations
cd /home/appuser/expense-tracker
source venv/bin/activate
alembic upgrade head
```

### 4. Systemd Service Setup

Create `/etc/systemd/system/expense-tracker.service`:

```ini
[Unit]
Description=Expense Tracker FastAPI Application
After=network.target postgresql.service

[Service]
User=appuser
WorkingDirectory=/home/appuser/expense-tracker
Environment="PATH=/home/appuser/expense-tracker/venv/bin"
EnvironmentFile=/home/appuser/expense-tracker/.env

ExecStart=/home/appuser/expense-tracker/venv/bin/uvicorn main:app \
    --host 127.0.0.1 \
    --port 8000 \
    --workers 4 \
    --worker-class uvicorn.workers.UvicornWorker

Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
# Enable and start service
sudo systemctl daemon-reload
sudo systemctl enable expense-tracker
sudo systemctl start expense-tracker
sudo systemctl status expense-tracker

# View logs
sudo journalctl -u expense-tracker -f
```

### 5. Nginx Reverse Proxy

Create `/etc/nginx/sites-available/expense-tracker`:

```nginx
upstream expense_tracker {
    server 127.0.0.1:8000;
}

server {
    listen 80;
    listen [::]:80;
    server_name api.yourexpensetracker.com;

    client_max_body_size 10M;

    location / {
        proxy_pass http://expense_tracker;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_redirect off;
        proxy_request_buffering off;
    }

    # Health check endpoint
    location /health {
        access_log off;
        proxy_pass http://expense_tracker;
    }
}
```

```bash
# Enable site
sudo ln -s /etc/nginx/sites-available/expense-tracker /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

### 6. SSL Certificate (Let's Encrypt)

```bash
sudo apt install -y certbot python3-certbot-nginx

sudo certbot certonly --nginx -d api.yourexpensetracker.com

# Update nginx to use SSL
# Then restart nginx
sudo systemctl restart nginx
```

### 7. Monitoring & Logs

```bash
# Check application status
curl http://127.0.0.1:8000/health

# View real-time logs
sudo journalctl -u expense-tracker -f

# Check database connection
psql -U appuser -d expense_tracker -c "SELECT COUNT(*) FROM users;"

# Monitor server resources
htop
```

### 8. Backup Strategy

```bash
# Create backup script: /home/appuser/backup.sh
#!/bin/bash

BACKUP_DIR="/home/appuser/backups"
DB_NAME="expense_tracker"
DB_USER="appuser"
DATE=$(date +%Y%m%d_%H%M%S)

mkdir -p $BACKUP_DIR

# PostgreSQL backup
pg_dump -U $DB_USER $DB_NAME | gzip > $BACKUP_DIR/db_$DATE.sql.gz

# Keep only last 7 days
find $BACKUP_DIR -name "db_*.sql.gz" -mtime +7 -delete

echo "Backup completed: $BACKUP_DIR/db_$DATE.sql.gz"

# Setup cron job (daily at 2 AM)
# 0 2 * * * /home/appuser/backup.sh >> /home/appuser/backup.log 2>&1
```

---

## Mobile App Deployment

### iOS Deployment

```bash
# Build for iOS
eas build --platform ios --profile release

# Submit to App Store
eas submit --platform ios --latest

# Alternatively, build and sign locally
eas build --platform ios --local
```

Configure in `app.json`:
```json
{
  "build": {
    "production": {
      "ios": {
        "buildType": "app-store"
      }
    }
  },
  "ios": {
    "bundleIdentifier": "com.expensetracker.app",
    "buildNumber": "1",
    "team": "YOUR_TEAM_ID",
    "config": {
      "usesNonExemptEncryption": false
    }
  }
}
```

### Android Deployment

```bash
# Build for Android
eas build --platform android --profile release

# Submit to Play Store
eas submit --platform android --latest
```

Configure in `app.json`:
```json
{
  "android": {
    "package": "com.expensetracker.app",
    "versionCode": 1,
    "permissions": [
      "android.permission.RECORD_AUDIO",
      "android.permission.INTERNET",
      "android.permission.CAMERA"
    ]
  }
}
```

---

## Performance Optimization

### 1. Database Indexing

```sql
-- Add indexes for frequently queried columns
CREATE INDEX idx_user_id ON expenses(user_id);
CREATE INDEX idx_category ON expenses(category);
CREATE INDEX idx_next_due_date ON recurring_expenses(next_due_date);
CREATE INDEX idx_due_date ON scheduled_expenses(due_date);
CREATE INDEX idx_user_created ON expenses(user_id, created_at DESC);

-- Analyze query performance
EXPLAIN ANALYZE
SELECT * FROM expenses WHERE user_id = 'user-id' ORDER BY created_at DESC;
```

### 2. Redis Caching

```python
# Add to main.py
from redis import Redis
from fastapi_cache2 import FastAPICache2
from fastapi_cache2.backends.redis import RedisBackend

# Initialize Redis
redis = Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT)
FastAPICache2.init(RedisBackend(redis), prefix="expense-tracker")

# Use cache decorator
from fastapi_cache2.decorator import cache

@app.get("/expenses")
@cache(expire=300)  # 5 minutes
async def get_expenses(current_user = Depends(get_current_user)):
    # ...
    pass
```

### 3. Connection Pooling

```python
# In database.py
from sqlalchemy.pool import QueuePool

engine = create_engine(
    DATABASE_URL,
    poolclass=QueuePool,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
    echo=False
)
```

### 4. Gzip Compression

```python
from fastapi.middleware.gzip import GZIPMiddleware

app.add_middleware(GZIPMiddleware, minimum_size=1000)
```

---

## Monitoring & Alerts

### Using CloudWatch (AWS)

```python
# main.py
import boto3
from aws_lambda_powertools import Logger

logger = Logger()
cloudwatch = boto3.client('cloudwatch')

@app.get("/health")
async def health_check():
    # Send custom metric
    cloudwatch.put_metric_data(
        Namespace='ExpenseTracker',
        MetricData=[
            {
                'MetricName': 'HealthCheck',
                'Value': 1,
                'Unit': 'Count'
            }
        ]
    )
    return {"status": "healthy"}
```

### Using Sentry for Error Tracking

```python
import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration

sentry_sdk.init(
    dsn=os.getenv("SENTRY_DSN"),
    integrations=[FastApiIntegration()],
    traces_sample_rate=0.1
)
```

---

## Docker Deployment (Alternative)

### Dockerfile

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY . .

# Create non-root user
RUN useradd -m appuser && chown -R appuser:appuser /app
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8000/health')"

# Run application
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
```

### Docker Compose

```yaml
version: '3.8'

services:
  db:
    image: postgres:15
    environment:
      POSTGRES_DB: expense_tracker
      POSTGRES_USER: appuser
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U appuser"]
      interval: 10s
      timeout: 5s
      retries: 5

  api:
    build: .
    ports:
      - "8000:8000"
    environment:
      DATABASE_URL: postgresql://appuser:${DB_PASSWORD}@db:5432/expense_tracker
      OPENAI_API_KEY: ${OPENAI_API_KEY}
      JWT_SECRET_KEY: ${JWT_SECRET_KEY}
    depends_on:
      db:
        condition: service_healthy
    restart: unless-stopped

  nginx:
    image: nginx:latest
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf
      - ./certs:/etc/nginx/certs
    depends_on:
      - api
    restart: unless-stopped

volumes:
  postgres_data:
```

Deploy with:
```bash
docker-compose up -d
docker-compose logs -f api
```

---

## Security Checklist

- [ ] Enable HTTPS/SSL
- [ ] Set strong JWT_SECRET_KEY
- [ ] Use environment variables for all secrets
- [ ] Enable CORS only for allowed origins
- [ ] Implement rate limiting
- [ ] Add input validation & sanitization
- [ ] Use prepared statements (SQLAlchemy handles this)
- [ ] Regular security updates
- [ ] Monitor logs for suspicious activity
- [ ] Regular backups and disaster recovery tests
- [ ] Use secrets management (AWS Secrets Manager, HashiCorp Vault)
- [ ] Enable database encryption at rest

---

## Troubleshooting

```bash
# Check application logs
sudo journalctl -u expense-tracker -n 50

# Check Nginx logs
sudo tail -f /var/log/nginx/error.log

# Check database connection
psql -U appuser -d expense_tracker -c "SELECT version();"

# Restart services
sudo systemctl restart expense-tracker
sudo systemctl restart nginx
sudo systemctl restart postgresql

# Check open ports
sudo netstat -tlnp | grep LISTEN

# Monitor running processes
ps aux | grep uvicorn
```

---

## Cost Optimization

1. **AWS Free Tier**: Use EC2 t2.micro + RDS free tier
2. **DigitalOcean**: $5/month droplet is sufficient for starting
3. **Database**: Use managed PostgreSQL (RDS/DigitalOcean) for automatic backups
4. **CDN**: Use Cloudflare (free tier) for DDoS protection
5. **Monitoring**: Use CloudWatch free tier or open-source alternatives

---

## Next Steps

1. Set up CI/CD pipeline (GitHub Actions, GitLab CI)
2. Implement automated testing
3. Set up monitoring and alerting
4. Plan for auto-scaling
5. Document runbooks for common operations
