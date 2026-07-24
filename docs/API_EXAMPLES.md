# API Request & Response Examples

## Authentication Endpoints

### Register User

**Request:**
```bash
POST /api/auth/register
Content-Type: application/json

{
  "email": "user@example.com",
  "password": "secure_password_123",
  "full_name": "John Doe",
  "phone_number": "+923001234567",
  "preferred_language": "ur",
  "timezone": "Asia/Karachi"
}
```

**Response:**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "email": "user@example.com",
  "full_name": "John Doe",
  "preferred_language": "ur",
  "timezone": "Asia/Karachi",
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer"
}
```

### Login

**Request:**
```bash
POST /api/auth/login
Content-Type: application/json

{
  "email": "user@example.com",
  "password": "secure_password_123"
}
```

**Response:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in": 86400,
  "user": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "email": "user@example.com",
    "full_name": "John Doe"
  }
}
```

---

## Expense Endpoints

### Add Expense from Voice/Text Input

**Request (Urdu Voice Input):**
```bash
POST /api/expenses/add
Content-Type: application/json
Authorization: Bearer {access_token}

{
  "user_input": "میں نے آج کھانے پر پانچ سو روپے خرچ کیے",
  "expense_type": "one_time",
  "language": "ur",
  "currency": "PKR"
}
```

**Request (English Text Input):**
```bash
POST /api/expenses/add
Content-Type: application/json
Authorization: Bearer {access_token}

{
  "user_input": "I spent 500 rupees on groceries from grocery store",
  "expense_type": "one_time",
  "language": "en",
  "currency": "PKR"
}
```

**Response:**
```json
{
  "id": "660e8400-e29b-41d4-a716-446655440001",
  "title": "Groceries",
  "amount": 500,
  "category": "Food",
  "expense_type": "one_time",
  "paid_date": "2024-06-27T14:30:00Z",
  "status": "saved"
}
```

### Add Recurring Expense

**Request:**
```bash
POST /api/expenses/add
Content-Type: application/json
Authorization: Bearer {access_token}

{
  "user_input": "میں نے 5000 روپے ماہانہ بجلی کا بل دینا ہے",
  "expense_type": "recurring",
  "language": "ur",
  "additional_data": {
    "frequency": "monthly",
    "frequency_day": 27
  }
}
```

**Response:**
```json
{
  "id": "770e8400-e29b-41d4-a716-446655440002",
  "title": "بجلی کا بل (Electricity Bill)",
  "amount": 5000,
  "category": "Bills",
  "expense_type": "recurring",
  "frequency": "monthly",
  "next_due_date": "2024-07-27T00:00:00Z",
  "is_active": true,
  "created_at": "2024-06-27T14:30:00Z"
}
```

### Add Scheduled Expense

**Request:**
```bash
POST /api/expenses/add
Content-Type: application/json
Authorization: Bearer {access_token}

{
  "user_input": "میں نے 15000 روپے موبائل بل 30 جون کو دینا ہے",
  "expense_type": "scheduled",
  "language": "ur",
  "additional_data": {
    "due_date": "2024-06-30"
  }
}
```

**Response:**
```json
{
  "id": "880e8400-e29b-41d4-a716-446655440003",
  "title": "موبائل بل (Mobile Bill)",
  "amount": 15000,
  "category": "Bills",
  "expense_type": "scheduled",
  "due_date": "2024-06-30",
  "is_paid": false,
  "created_at": "2024-06-27T14:30:00Z"
}
```

### Get All Expenses

**Request:**
```bash
GET /api/expenses/?category=Food&expense_type=one_time
Authorization: Bearer {access_token}
```

**Response:**
```json
{
  "total": 5,
  "count": 5,
  "expenses": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "title": "Groceries",
      "amount": 1200,
      "category": "Food",
      "expense_type": "one_time",
      "created_at": "2024-06-27T10:00:00Z",
      "paid_date": "2024-06-27T10:00:00Z"
    },
    {
      "id": "550e8400-e29b-41d4-a716-446655440001",
      "title": "Restaurant",
      "amount": 800,
      "category": "Food",
      "expense_type": "one_time",
      "created_at": "2024-06-26T18:30:00Z",
      "paid_date": "2024-06-26T18:30:00Z"
    }
  ]
}
```

### Get Recurring Expenses

**Request:**
```bash
GET /api/expenses/recurring
Authorization: Bearer {access_token}
```

**Response:**
```json
{
  "total": 3,
  "recurring_expenses": [
    {
      "id": "770e8400-e29b-41d4-a716-446655440002",
      "title": "Electricity Bill",
      "amount": 5000,
      "category": "Bills",
      "frequency": "monthly",
      "frequency_day": 27,
      "next_due_date": "2024-07-27T00:00:00Z",
      "last_paid_date": "2024-06-27T09:30:00Z",
      "is_active": true
    },
    {
      "id": "770e8400-e29b-41d4-a716-446655440003",
      "title": "Internet Bill",
      "amount": 2500,
      "category": "Bills",
      "frequency": "monthly",
      "frequency_day": 1,
      "next_due_date": "2024-07-01T00:00:00Z",
      "last_paid_date": "2024-06-01T10:00:00Z",
      "is_active": true
    }
  ]
}
```

### Get Scheduled Expenses

**Request:**
```bash
GET /api/expenses/scheduled
Authorization: Bearer {access_token}
```

**Response:**
```json
{
  "total": 2,
  "scheduled_expenses": [
    {
      "id": "880e8400-e29b-41d4-a716-446655440003",
      "title": "Mobile Bill",
      "amount": 15000,
      "category": "Bills",
      "due_date": "2024-06-30",
      "is_paid": false,
      "notes": "Vodafone recharge"
    },
    {
      "id": "880e8400-e29b-41d4-a716-446655440004",
      "title": "Car Insurance",
      "amount": 25000,
      "category": "Bills",
      "due_date": "2024-07-15",
      "is_paid": false
    }
  ]
}
```

### Mark Expense as Paid

**Request:**
```bash
POST /api/expenses/770e8400-e29b-41d4-a716-446655440002/mark-paid
Content-Type: application/json
Authorization: Bearer {access_token}

{
  "expense_type": "recurring"
}
```

**Response:**
```json
{
  "status": "marked_paid",
  "expense_id": "770e8400-e29b-41d4-a716-446655440002",
  "next_due_date": "2024-07-27T00:00:00Z",
  "message": "Recurring expense marked as paid. Next due: 2024-07-27"
}
```

### Mark Scheduled Expense as Paid

**Request:**
```bash
POST /api/expenses/880e8400-e29b-41d4-a716-446655440003/mark-paid
Content-Type: application/json
Authorization: Bearer {access_token}

{
  "expense_type": "scheduled"
}
```

**Response:**
```json
{
  "status": "marked_paid",
  "expense_id": "880e8400-e29b-41d4-a716-446655440003",
  "paid_date": "2024-06-27T14:35:00Z"
}
```

---

## Statistics & Analytics Endpoints

### Get Expense Summary

**Request:**
```bash
GET /api/expenses/summary?month=2024-06&category=all
Authorization: Bearer {access_token}
```

**Response:**
```json
{
  "month": "2024-06",
  "total_spent": 45200,
  "by_category": {
    "Food": 3500,
    "Bills": 35000,
    "Transport": 4200,
    "Entertainment": 2500
  },
  "one_time_total": 10200,
  "recurring_total": 30000,
  "scheduled_total": 5000,
  "average_daily_spending": 1507
}
```

### Get Expense Trends

**Request:**
```bash
GET /api/expenses/trends?days=30
Authorization: Bearer {access_token}
```

**Response:**
```json
{
  "period": "last_30_days",
  "total_expenses": 45200,
  "daily_average": 1507,
  "highest_spending_day": {
    "date": "2024-06-15",
    "amount": 8500
  },
  "highest_spending_category": {
    "category": "Bills",
    "amount": 35000
  },
  "trend_data": [
    {
      "date": "2024-06-01",
      "amount": 1200,
      "category_breakdown": {
        "Food": 500,
        "Bills": 700
      }
    },
    {
      "date": "2024-06-02",
      "amount": 800,
      "category_breakdown": {
        "Transport": 800
      }
    }
  ]
}
```

---

## Notification Endpoints

### Register Push Notification Token

**Request:**
```bash
POST /api/users/notification-token
Content-Type: application/json
Authorization: Bearer {access_token}

{
  "token": "ExponentPushToken[xxxxxxxxxxxxxxxxxxxxxx]",
  "platform": "ios"
}
```

**Response:**
```json
{
  "status": "registered",
  "message": "Notification token registered successfully"
}
```

### Get Notification History

**Request:**
```bash
GET /api/notifications/?limit=20&offset=0
Authorization: Bearer {access_token}
```

**Response:**
```json
{
  "total": 15,
  "notifications": [
    {
      "id": "990e8400-e29b-41d4-a716-446655440005",
      "title": "Pay recurring expense: Electricity Bill",
      "message": "Amount: PKR 5000",
      "expense_type": "recurring",
      "sent_at": "2024-06-27T09:00:00Z",
      "is_read": true,
      "read_at": "2024-06-27T09:15:00Z",
      "data": {
        "expense_id": "770e8400-e29b-41d4-a716-446655440002",
        "action": "pay"
      }
    },
    {
      "id": "990e8400-e29b-41d4-a716-446655440006",
      "title": "Pay scheduled expense: Mobile Bill",
      "message": "Amount: PKR 15000 (Due today)",
      "expense_type": "scheduled",
      "sent_at": "2024-06-27T08:00:00Z",
      "is_read": false,
      "data": {
        "expense_id": "880e8400-e29b-41d4-a716-446655440003",
        "action": "pay"
      }
    }
  ]
}
```

### Mark Notification as Read

**Request:**
```bash
PUT /api/notifications/990e8400-e29b-41d4-a716-446655440006/read
Authorization: Bearer {access_token}
```

**Response:**
```json
{
  "status": "marked_read",
  "notification_id": "990e8400-e29b-41d4-a716-446655440006"
}
```

---

## Error Responses

### 400 Bad Request

```json
{
  "detail": "Invalid input data",
  "error_code": "INVALID_INPUT",
  "timestamp": "2024-06-27T14:40:00Z"
}
```

### 401 Unauthorized

```json
{
  "detail": "Invalid credentials",
  "error_code": "UNAUTHORIZED",
  "timestamp": "2024-06-27T14:40:00Z"
}
```

### 403 Forbidden

```json
{
  "detail": "You don't have permission to access this resource",
  "error_code": "FORBIDDEN",
  "timestamp": "2024-06-27T14:40:00Z"
}
```

### 404 Not Found

```json
{
  "detail": "Expense not found",
  "error_code": "NOT_FOUND",
  "timestamp": "2024-06-27T14:40:00Z"
}
```

### 500 Internal Server Error

```json
{
  "detail": "An unexpected error occurred",
  "error_code": "INTERNAL_ERROR",
  "timestamp": "2024-06-27T14:40:00Z",
  "request_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

---

## Testing with cURL

### Authentication

```bash
# Register
curl -X POST "http://localhost:8000/api/auth/register" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "password123",
    "full_name": "Test User",
    "preferred_language": "en"
  }'

# Login
curl -X POST "http://localhost:8000/api/auth/login" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "password123"
  }'
```

### Add Expense

```bash
TOKEN="your_access_token_here"

curl -X POST "http://localhost:8000/api/expenses/add" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "user_input": "I spent 500 rupees on food today",
    "expense_type": "one_time",
    "language": "en"
  }'
```

### Get Expenses

```bash
TOKEN="your_access_token_here"

curl -X GET "http://localhost:8000/api/expenses/" \
  -H "Authorization: Bearer $TOKEN"
```

### Get Recurring Expenses

```bash
TOKEN="your_access_token_here"

curl -X GET "http://localhost:8000/api/expenses/recurring" \
  -H "Authorization: Bearer $TOKEN"
```

---

## Rate Limiting

All endpoints are rate limited to 100 requests per hour per IP address.

Response headers include:
```
X-RateLimit-Limit: 100
X-RateLimit-Remaining: 95
X-RateLimit-Reset: 1719504000
```

When limit is exceeded (429 Too Many Requests):
```json
{
  "detail": "Rate limit exceeded",
  "error_code": "RATE_LIMIT_EXCEEDED",
  "retry_after": 3600
}
```

---

## Pagination

List endpoints support pagination with `limit` and `offset` query parameters:

```bash
GET /api/expenses/?limit=20&offset=0
GET /api/expenses/?limit=50&offset=100
```

Response format:
```json
{
  "total": 1000,
  "count": 20,
  "limit": 20,
  "offset": 0,
  "has_more": true,
  "data": [...]
}
```
