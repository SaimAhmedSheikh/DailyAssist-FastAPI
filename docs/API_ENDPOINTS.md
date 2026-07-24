# Expense Tracking API - All Endpoints

**Total Endpoints: 74**

---

## Core Endpoints

### Health & Root

- `GET /` - Welcome message
- `GET /health` - Health check with database and scheduler status

---

## Authentication (`/api/auth`)

| Method | Endpoint                    | Description                         |
| ------ | --------------------------- | ----------------------------------- |
| POST   | `/api/auth/register`        | Register new user                   |
| POST   | `/api/auth/login`           | User login                          |
| POST   | `/api/auth/refresh-token`   | Refresh JWT token                   |
| GET    | `/api/auth/me`              | Get current authenticated user info |
| POST   | `/api/auth/change-password` | Change user password                |
| POST   | `/api/auth/logout`          | Logout user                         |
| POST   | `/api/auth/forgot-password` | Request password reset              |

---

## Users (`/api/users`)

| Method | Endpoint                            | Description                      |
| ------ | ----------------------------------- | -------------------------------- |
| GET    | `/api/users/profile`                | Get user profile                 |
| PUT    | `/api/users/profile`                | Update user profile              |
| GET    | `/api/users/settings/notifications` | Get notification settings        |
| PUT    | `/api/users/settings/notifications` | Update notification settings     |
| POST   | `/api/users/notification-token`     | Register push notification token |
| POST   | `/api/users/verify-email`           | Send email verification          |
| POST   | `/api/users/verify-email/{token}`   | Verify email with token          |
| GET    | `/api/users/stats`                  | Get user expense statistics      |
| DELETE | `/api/users/account`                | Delete user account              |
| GET    | `/api/users/preferences`            | Get all user preferences         |
| POST   | `/api/users/export-data`            | Export user data (GDPR)          |
| GET    | `/api/users/activity-log`           | Get activity log                 |

---

## Expenses (`/api/expenses`)

| Method | Endpoint                               | Description                                               |
| ------ | -------------------------------------- | --------------------------------------------------------- |
| POST   | `/api/expenses/add`                    | Add expense from natural language input                   |
| GET    | `/api/expenses/`                       | Get all one-time expenses (with optional category filter) |
| GET    | `/api/expenses/recurring`              | Get all recurring expenses                                |
| GET    | `/api/expenses/scheduled`              | Get all scheduled expenses                                |
| POST   | `/api/expenses/{expense_id}/mark-paid` | Mark expense as paid                                      |

---

## Recurring Expenses (`/api/recurring`)

| Method | Endpoint                                | Description                                |
| ------ | --------------------------------------- | ------------------------------------------ |
| POST   | `/api/recurring/`                       | Create recurring expense                   |
| GET    | `/api/recurring/`                       | List all recurring expenses (with filters) |
| GET    | `/api/recurring/{expense_id}`           | Get specific recurring expense             |
| PUT    | `/api/recurring/{expense_id}`           | Update recurring expense                   |
| POST   | `/api/recurring/{expense_id}/mark-paid` | Mark as paid & calculate next due          |
| POST   | `/api/recurring/{expense_id}/pause`     | Pause recurring expense                    |
| POST   | `/api/recurring/{expense_id}/resume`    | Resume paused recurring expense            |
| DELETE | `/api/recurring/{expense_id}`           | Delete recurring expense                   |
| GET    | `/api/recurring/{expense_id}/history`   | Get payment history                        |

---

## Scheduled Expenses (`/api/scheduled`)

| Method | Endpoint                                  | Description                                        |
| ------ | ----------------------------------------- | -------------------------------------------------- |
| POST   | `/api/scheduled/`                         | Create scheduled expense                           |
| GET    | `/api/scheduled/`                         | List scheduled expenses (with sorting & filtering) |
| GET    | `/api/scheduled/{expense_id}`             | Get specific scheduled expense                     |
| PUT    | `/api/scheduled/{expense_id}`             | Update scheduled expense                           |
| POST   | `/api/scheduled/{expense_id}/mark-paid`   | Mark as paid                                       |
| POST   | `/api/scheduled/{expense_id}/mark-unpaid` | Mark as unpaid (undo payment)                      |
| DELETE | `/api/scheduled/{expense_id}`             | Delete scheduled expense                           |
| GET    | `/api/scheduled/overdue/list`             | Get overdue expenses                               |
| GET    | `/api/scheduled/due-soon/list`            | Get expenses due within N days                     |
| GET    | `/api/scheduled/by-date/{target_date}`    | Get expenses for specific date                     |

---

## Expense Sessions (`/api/sessions`)

| Method | Endpoint                               | Description                       |
| ------ | -------------------------------------- | --------------------------------- |
| GET    | `/api/sessions/active`                 | Get active session with questions |
| POST   | `/api/sessions/{session_id}/start`     | Mark session as started           |
| POST   | `/api/sessions/{session_id}/answer`    | Answer a question in session      |
| GET    | `/api/sessions/{session_id}/progress`  | Get session progress              |
| GET    | `/api/sessions/{session_id}/questions` | Get all session questions         |
| POST   | `/api/sessions/{session_id}/skip`      | Skip/close session                |
| GET    | `/api/sessions/history`                | Get past sessions                 |
| GET    | `/api/sessions/today/summary`          | Get today's expense summary       |

---

## Authentication Requirements

Most endpoints require authentication via **JWT Bearer Token**:

```
Authorization: Bearer {access_token}
```

Public endpoints (no auth required):

- `POST /api/auth/register`
- `POST /api/auth/login`
- `POST /api/auth/forgot-password`

---

## Response Codes

| Code | Description           |
| ---- | --------------------- |
| 200  | Success               |
| 201  | Created               |
| 400  | Bad Request           |
| 401  | Unauthorized          |
| 403  | Forbidden             |
| 404  | Not Found             |
| 500  | Internal Server Error |

---

**Last Updated:** 2026-06-29
