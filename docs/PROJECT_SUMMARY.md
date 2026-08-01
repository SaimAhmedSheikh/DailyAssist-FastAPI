# AI-Powered Expense Tracker - Project Summary

## Executive Overview

A complete expense tracking application that combines AI, push notifications, and scheduling to help users manage their finances effortlessly. Built with FastAPI backend and Expo mobile app, tailored for the Pakistan market with Urdu/English support.

---

## What You're Building

### Core Features

1. **AI-Powered Expense Input**
   - Users speak or type expenses in Urdu or English
   - Claude/OpenAI AI agent extracts: title, amount, category, notes
   - No manual data entry required

2. **Three Expense Types**
   - **One-time**: Regular expenses (groceries, shopping)
   - **Recurring**: Bills that repeat (electricity, internet - daily/weekly/monthly/yearly)
   - **Scheduled**: Expenses with specific due dates (car insurance, rent)

3. **Smart Daily Notifications**
   - Every morning at 9 AM, check for due expenses
   - Push notification if recurring expense is due
   - Push notification if scheduled expense due today
   - User clicks notification → opens app → records payment

4. **Expense Tracking**
   - View all expenses by category
   - See spending trends and patterns
   - Mark expenses as paid
   - Export expense history

---

## Architecture at a Glance

```
┌─────────────────────────────────────────────────────────────┐
│                   EXPO MOBILE APP                            │
│        (Voice Input | Manual Entry | Notifications)         │
└────────────────┬──────────────────────────┬─────────────────┘
                 │                          │
         POST /add-expense        GET /expenses
                 │                          │
┌────────────────▼──────────────────────────▼─────────────────┐
│                    FASTAPI BACKEND                            │
│  ┌──────────────────────────────────────────────────────┐   │
│  │ AI Agent (Claude/OpenAI) - Parse expenses           │   │
│  │ REST APIs - CRUD operations                         │   │
│  │ Scheduler Job - Check due expenses daily @ 9 AM     │   │
│  │ Notification Service - Send push notifications      │   │
│  └──────────────────────────────────────────────────────┘   │
└────────────────┬──────────────────────────┬─────────────────┘
                 │                          │
          SQL Queries              Push Notifications
                 │                   (OneSignal/FCM)
┌────────────────▼──────────────────────────▼─────────────────┐
│              POSTGRESQL DATABASE                              │
│  • Users      • Recurring Expenses   • Notification Logs     │
│  • Expenses   • Scheduled Expenses   • Expense Records       │
└──────────────────────────────────────────────────────────────┘
```

---

## Key Technologies

| Component          | Technology             | Why?                                                      |
| ------------------ | ---------------------- | --------------------------------------------------------- |
| Mobile App         | Expo (React Native)    | Cross-platform (iOS/Android), Rapid development, JS-based |
| Backend            | FastAPI                | Fast, modern, async support, excellent for AI integration |
| Database           | PostgreSQL             | Reliable, ACID compliant, great for complex queries       |
| AI/LLM             | OpenAI / Claude        | State-of-the-art NLP for expense parsing                  |
| Scheduling         | APScheduler            | Lightweight, in-process task scheduling                   |
| Push Notifications | OneSignal / FCM        | Reliable delivery, good for both iOS/Android              |
| Deployment         | AWS EC2 / DigitalOcean | Scalable, cost-effective hosting                          |

---

## User Journey

### Day 1: Setup

1. Download Expo app → Open expense tracker
2. Sign up with email/password
3. Select preferred language (Urdu/English)
4. Allow push notifications

### Daily Workflow

1. **Morning @ 9 AM**: App sends push notification if expense is due
2. **User Action**: Click notification → App opens
3. **Add Expense**:
   - Voice: "میں نے 1000 روپے کھانے پر خرچ کیے" (I spent 1000 on food)
   - Or text input
4. **AI Processing**: Extracts → title, amount, category
5. **Save**: Expense saved to database
6. **Confirmation**: Visual feedback

### Weekly: View Spending

- Open "View Expenses" tab
- See expenses grouped by category
- Check spending trends
- Review budget health

---

## Database Schema (Simplified)

```sql
Users Table
├─ id, email, password
├─ preferred_language (en/ur)
├─ push_notification_token
└─ created_at

Expenses Table (One-time records)
├─ id, user_id, title, amount, category
├─ paid_date, created_at
└─ notes

Recurring Expenses Table
├─ id, user_id, title, amount, category
├─ frequency (daily/weekly/monthly/yearly)
├─ next_due_date, last_paid_date
└─ is_active

Scheduled Expenses Table
├─ id, user_id, title, amount, category
├─ due_date, is_paid
└─ paid_date

Notification Logs Table
├─ id, user_id, expense_id
├─ notification_type, sent_at
└─ is_read
```

---

## API Endpoints (Core)

```
Authentication
POST   /api/auth/register
POST   /api/auth/login

Expenses
POST   /api/expenses/add                    # Add via voice/text
GET    /api/expenses/                       # List all
GET    /api/expenses/recurring              # List recurring
GET    /api/expenses/scheduled              # List scheduled
POST   /api/{id}/mark-paid                  # Mark as paid
DELETE /api/{id}                            # Delete

Analytics
GET    /api/expenses/summary                # Monthly stats
GET    /api/expenses/trends                 # Spending trends

Notifications
GET    /api/notifications/                  # Notification history
PUT    /api/notifications/{id}/read         # Mark as read
```

---

## Daily Scheduler Flow

```
9:00 AM (Every Day)
│
├─→ Check RecurringExpenses WHERE next_due_date <= TODAY
│   └─→ Send notification: "Pay [expense] - PKR [amount]"
│
├─→ Check ScheduledExpenses WHERE due_date = TODAY AND is_paid = false
│   └─→ Send notification: "Pay [expense] - PKR [amount]"
│
└─→ Log all notifications in notification_logs table
```

---

## Key Technical Decisions

### 1. Why FastAPI over Django/Flask?

- ✅ Async support (better performance)
- ✅ Built-in data validation (Pydantic)
- ✅ Auto-generated API documentation
- ✅ Excellent for AI/LLM integrations

### 2. Why Expo over Native iOS/Android?

- ✅ Write once, run on iOS/Android
- ✅ Hot reload during development
- ✅ Large community and libraries
- ✅ Easier to find developers

### 3. Why PostgreSQL over MongoDB?

- ✅ ACID compliance (financial data integrity)
- ✅ Complex queries (analytics)
- ✅ Foreign key relationships (expenses → users)
- ✅ Better for structured data

### 4. Why OpenAI/Claude over local NLP?

- ✅ Better accuracy for natural language
- ✅ Supports multiple languages (Urdu/English)
- ✅ Handles edge cases better
- ✅ No need to train custom models

---

## Deployment Architecture

```
┌─────────────────────────────────────────────────────────┐
│                  INTERNET                                │
└────────────────────┬────────────────────────────────────┘
                     │
        ┌────────────▼───────────────┐
        │   Route 53 / DNS           │
        │   (Domain: api.example.com)│
        └────────────┬───────────────┘
                     │
        ┌────────────▼──────────────┐
        │   Cloudflare CDN           │
        │   (DDoS Protection, SSL)   │
        └────────────┬──────────────┘
                     │
        ┌────────────▼──────────────┐
        │   Nginx Reverse Proxy      │
        │   (Port 80/443)            │
        └────────────┬──────────────┘
                     │
        ┌────────────▼──────────────────────────┐
        │  FastAPI Application (Ubuntu Server)  │
        │  ├─ Uvicorn Workers (4 workers)       │
        │  ├─ APScheduler (Scheduler Jobs)      │
        │  └─ Environment Variables             │
        └────────────┬──────────────────────────┘
                     │
        ┌────────────▼──────────────┐
        │  PostgreSQL Database      │
        │  ├─ Automated Backups     │
        │  ├─ SSL Encryption        │
        │  └─ Read Replicas (prod)  │
        └───────────────────────────┘
```

---

## Development Timeline

### Week 1-2: Foundation

- [ ] FastAPI + PostgreSQL setup
- [ ] Database schema & migrations
- [ ] JWT authentication
- [ ] Basic CRUD endpoints

### Week 3-4: AI Integration

- [ ] OpenAI/Claude integration
- [ ] Expense parsing logic
- [ ] Multi-language support
- [ ] Error handling

### Week 5-6: Mobile App

- [ ] Expo project setup
- [ ] Login/Register screens
- [ ] Expense add screen (voice + text)
- [ ] View expenses screen
- [ ] API integration

### Week 7-8: Advanced Features

- [ ] Scheduler job setup
- [ ] Push notifications
- [ ] Analytics/trends
- [ ] Testing & deployment

---

## Cost Estimation (Monthly)

| Component              | Provider     | Cost       | Notes                               |
| ---------------------- | ------------ | ---------- | ----------------------------------- |
| **Server**             | DigitalOcean | $5-12      | Droplet, scales as needed           |
| **Database**           | AWS RDS      | $10-30     | Managed PostgreSQL                  |
| **Push Notifications** | OneSignal    | Free-$15   | Based on volume                     |
| **LLM API**            | OpenAI       | $0-100     | Based on usage (~$0.01 per expense) |
| **Storage**            | AWS S3       | $1-5       | For backups                         |
| **Domain**             | Namecheap    | $10/year   | .com domain                         |
| **Monitoring**         | Sentry Free  | Free       | Error tracking                      |
| **Total**              |              | **$27-72** | Very affordable                     |

---

## Competitive Advantages

1. **AI-Powered**: No manual entry needed
2. **Urdu Support**: Tailored for Pakistani users
3. **Push Notifications**: Proactive, not reactive
4. **Free/Low-Cost**: Accessible to average users
5. **Multi-expense Types**: Handles complex scenarios
6. **Open Source Ready**: Can be shared and extended

---

## Growth Potential

### Phase 1 (Current)

- Individual expense tracking
- Recurring/scheduled expenses
- Basic analytics

### Phase 2 (Future)

- Budget management
- Family sharing (split expenses)
- Investment tracking
- Receipt OCR

### Phase 3 (Long-term)

- WhatsApp integration (Pakistan)
- JazzCash/EasyPaisa integration
- AI-powered financial advice
- Predictive spending analysis

---

## Security Considerations

✅ **Implemented**

- JWT token-based authentication
- Password hashing (bcrypt)
- HTTPS/SSL encryption
- Environment variables for secrets
- Input validation (Pydantic)
- SQL injection prevention (SQLAlchemy)

⚠️ **To Implement**

- Rate limiting on APIs
- 2FA support
- Data encryption at rest
- Regular security audits
- Backup encryption

---

## Success Metrics

Track these KPIs:

- **User Acquisition**: New users per week
- **Retention**: % of users active after 7/30 days
- **Daily Active Users (DAU)**: Active users per day
- **Average Revenue Per User (ARPU)**: Income per user
- **API Response Time**: < 200ms (95th percentile)
- **Error Rate**: < 0.1%
- **Notification Delivery**: > 95% success rate

---

## Common Questions

**Q: Can I use a different LLM?**
A: Yes! Claude (Anthropic), Gemini, or even open-source LLMs work. Just update `ai_agent.py`.

**Q: What if the scheduler fails?**
A: Notifications might be missed. Add monitoring and fallback mechanisms.

**Q: How much data can it handle?**
A: PostgreSQL easily handles millions of expenses. Optimize queries as you scale.

**Q: Can I add a web dashboard?**
A: Yes! Create a separate Next.js/React app using the same FastAPI backend.

**Q: How do I monetize this?**
A: Freemium model (free basic, paid premium features), ads, or B2B licensing.

---

## Support & Resources

- 📚 **Documentation**: See project README
- 💬 **Community**: FastAPI Discord, Expo Forums
- 🐛 **Issues**: Create GitHub issues
- 📧 **Email Support**: Setup support@yourapp.com

---

## Next Steps

1. **Start coding**: Follow the QUICK_START_CHECKLIST
2. **Test locally**: Get MVP working on your machine
3. **Deploy early**: Get it on a real server
4. **Gather feedback**: Let users test early
5. **Iterate**: Build based on feedback

---

**Project Status**: Ready for Development ✅
**Last Updated**: June 27, 2024
**Estimated Completion**: 8-12 weeks with focused team

Good luck! 🚀

---

## Document References

- [Implementation Guide](./dailyassist_implementation.md)
- [Deployment Guide](./DEPLOYMENT_GUIDE.md)
- [API Examples](./API_EXAMPLES.md)
- [Quick Start Checklist](./QUICK_START_CHECKLIST.md)
