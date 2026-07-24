# AI-Powered Expense Tracking App - Implementation Guide

## Project Overview

An intelligent expense tracking system that:

- Sends daily push notifications for due recurring/scheduled expenses
- Accepts voice/text input in the user's native language
- Uses AI (Claude/OpenAI) to extract expense details
- Stores expenses in PostgreSQL with recurring and scheduled support
- Runs daily scheduler jobs to check due expenses

---

## Tech Stack

- **Mobile**: Expo (React Native)
- **Backend**: FastAPI (Python)
- **Database**: PostgreSQL
- **AI**: OpenAI API / Claude API / LangChain
- **Push Notifications**: OneSignal / Firebase Cloud Messaging
- **Task Scheduling**: APScheduler / Celery

---

## Database Schema

### Users Table

```sql
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    phone_number VARCHAR(20),
    preferred_language VARCHAR(10) DEFAULT 'en', -- e.g., 'ur', 'en'
    timezone VARCHAR(50),
    push_notification_token VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Expenses Table (One-time & historical)

```sql
CREATE TABLE expenses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    category VARCHAR(100) NOT NULL, -- e.g., 'Food', 'Transport', 'Bills'
    expense_type VARCHAR(20) NOT NULL, -- 'one_time', 'recurring', 'scheduled'
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    paid_date TIMESTAMP,
    notes TEXT,
    CONSTRAINT amount_positive CHECK (amount > 0)
);
```

### Recurring Expenses Table

```sql
CREATE TABLE recurring_expenses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expense_id UUID REFERENCES expenses(id) ON DELETE SET NULL,
    title VARCHAR(255) NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    category VARCHAR(100) NOT NULL,
    frequency VARCHAR(20) NOT NULL, -- 'daily', 'weekly', 'monthly', 'yearly'
    frequency_day INTEGER, -- For weekly: 0-6 (Mon-Sun), For monthly: 1-31
    last_paid_date TIMESTAMP,
    next_due_date TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT amount_positive CHECK (amount > 0)
);
```

### Scheduled Expenses Table

```sql
CREATE TABLE scheduled_expenses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expense_id UUID REFERENCES expenses(id) ON DELETE SET NULL,
    title VARCHAR(255) NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    category VARCHAR(100) NOT NULL,
    due_date DATE NOT NULL,
    is_paid BOOLEAN DEFAULT FALSE,
    paid_date TIMESTAMP,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT amount_positive CHECK (amount > 0)
);
```

### Expense Records Table (Track individual payments)

```sql
CREATE TABLE expense_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    recurring_expense_id UUID REFERENCES recurring_expenses(id) ON DELETE CASCADE,
    scheduled_expense_id UUID REFERENCES scheduled_expenses(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    amount DECIMAL(10, 2) NOT NULL,
    paid_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Notification Log Table (Track sent notifications)

```sql
CREATE TABLE notification_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expense_id VARCHAR(36),
    expense_type VARCHAR(20), -- 'recurring' or 'scheduled'
    notification_type VARCHAR(50), -- 'reminder', 'overdue'
    sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_read BOOLEAN DEFAULT FALSE
);
```

---

## FastAPI Backend Structure

```
expense-tracker-backend/
├── main.py                 # App entry point
├── config.py              # Configuration & environment variables
├── database.py            # Database connection & setup
├── models/
│   ├── __init__.py
│   ├── user.py
│   ├── expense.py
│   ├── recurring_expense.py
│   ├── scheduled_expense.py
│   └── notification.py
├── schemas/               # Pydantic schemas for validation
│   ├── expense.py
│   ├── user.py
│   └── notification.py
├── routers/              # API routes
│   ├── expenses.py
│   ├── recurring.py
│   ├── scheduled.py
│   ├── auth.py
│   └── users.py
├── services/             # Business logic
│   ├── ai_agent.py       # Claude/OpenAI integration
│   ├── expense_service.py
│   ├── notification_service.py
│   └── scheduler_service.py
├── utils/
│   ├── auth.py          # JWT token handling
│   ├── language.py      # Multi-language support
│   └── helpers.py
├── tasks/
│   └── scheduled_jobs.py # APScheduler jobs
└── requirements.txt
```

---

## Key Components

### 1. AI Agent Service (`services/ai_agent.py`)

Responsible for parsing natural language input and extracting expense details.

**Features:**

- Accepts voice transcription or text input in Urdu/English
- Uses Claude or OpenAI to extract: title, amount, category, notes
- Returns structured JSON response
- Handles currency conversion (PKR, USD, etc.)
- Supports multiple languages

```python
from langchain.chat_models import ChatOpenAI
from langchain.prompts import PromptTemplate
from langchain.output_parsers import PydanticOutputParser
from pydantic import BaseModel, Field

class ExpenseData(BaseModel):
    title: str = Field(..., description="Expense name")
    amount: float = Field(..., description="Expense amount in PKR")
    category: str = Field(..., description="Category: Food, Transport, Bills, etc.")
    notes: str = Field(default="", description="Additional notes")

class ExpenseCollector:
    def __init__(self, api_key: str):
        self.llm = ChatOpenAI(
            api_key=api_key,
            model="gpt-4-turbo",
            temperature=0.3
        )
        self.parser = PydanticOutputParser(pydantic_object=ExpenseData)

    async def parse_expense(
        self,
        user_input: str,
        language: str = "en",
        currency: str = "PKR"
    ) -> ExpenseData:
        """Parse expense from natural language input"""

        prompt_template = PromptTemplate(
            template="""
            Extract expense information from the following user input.
            User's language: {language}
            Currency: {currency}

            User input: {user_input}

            {format_instructions}

            Return only valid JSON without any markdown or extra text.
            """,
            input_variables=["user_input", "language", "currency"],
            partial_variables={"format_instructions": self.parser.get_format_instructions()}
        )

        chain = prompt_template | self.llm | self.parser
        result = await chain.ainvoke({
            "user_input": user_input,
            "language": language,
            "currency": currency
        })

        return result
```

### 2. Scheduler Service (`services/scheduler_service.py`)

Handles daily checks for due recurring and scheduled expenses.

```python
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime, timedelta
import pytz

class SchedulerService:
    def __init__(self, db_session, notification_service):
        self.scheduler = BackgroundScheduler()
        self.db = db_session
        self.notification_service = notification_service

    def start(self):
        """Start the scheduler"""
        # Run daily at 9:00 AM (user's timezone)
        self.scheduler.add_job(
            self.check_due_expenses,
            CronTrigger(hour=9, minute=0),
            id="check_due_expenses",
            name="Check due expenses daily"
        )
        self.scheduler.start()

    async def check_due_expenses(self):
        """Check for due recurring and scheduled expenses"""

        # Get all active users
        users = self.db.query(User).filter(User.is_active == True).all()

        for user in users:
            # Check recurring expenses
            recurring = self.db.query(RecurringExpense).filter(
                RecurringExpense.user_id == user.id,
                RecurringExpense.is_active == True,
                RecurringExpense.next_due_date <= datetime.now()
            ).all()

            for exp in recurring:
                await self.notification_service.send_notification(
                    user_id=user.id,
                    title=f"Pay recurring expense: {exp.title}",
                    body=f"Amount: PKR {exp.amount}",
                    data={
                        "type": "recurring",
                        "expense_id": str(exp.id)
                    }
                )

            # Check scheduled expenses
            scheduled = self.db.query(ScheduledExpense).filter(
                ScheduledExpense.user_id == user.id,
                ScheduledExpense.is_paid == False,
                ScheduledExpense.due_date <= datetime.now().date()
            ).all()

            for exp in scheduled:
                await self.notification_service.send_notification(
                    user_id=user.id,
                    title=f"Pay scheduled expense: {exp.title}",
                    body=f"Amount: PKR {exp.amount}",
                    data={
                        "type": "scheduled",
                        "expense_id": str(exp.id)
                    }
                )

    def stop(self):
        """Stop the scheduler"""
        self.scheduler.shutdown()
```

### 3. Notification Service (`services/notification_service.py`)

Handles push notifications via OneSignal or Firebase.

```python
import httpx
from enum import Enum

class NotificationProvider(str, Enum):
    ONESIGNAL = "onesignal"
    FCM = "fcm"

class NotificationService:
    def __init__(self, provider: NotificationProvider, api_key: str):
        self.provider = provider
        self.api_key = api_key
        self.client = httpx.AsyncClient()

    async def send_notification(
        self,
        user_id: str,
        title: str,
        body: str,
        data: dict = None
    ):
        """Send push notification to user"""

        if self.provider == NotificationProvider.ONESIGNAL:
            await self._send_onesignal(user_id, title, body, data)
        elif self.provider == NotificationProvider.FCM:
            await self._send_fcm(user_id, title, body, data)

    async def _send_onesignal(self, user_id: str, title: str, body: str, data: dict):
        """Send via OneSignal"""

        # Get user's notification token from DB
        # Then send notification

        headers = {
            "Authorization": f"Basic {self.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "include_external_user_ids": [user_id],
            "contents": {"en": body},
            "headings": {"en": title},
            "data": data or {},
            "ios_badgeType": "Increase",
            "ios_badgeCount": 1
        }

        response = await self.client.post(
            "https://onesignal.com/api/v1/notifications",
            json=payload,
            headers=headers
        )

        return response.json()
```

### 4. Expense Routes (`routers/expenses.py`)

```python
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime

router = APIRouter(prefix="/api/expenses", tags=["expenses"])

@router.post("/add")
async def add_expense(
    user_input: str,
    expense_type: str,  # 'one_time', 'recurring', 'scheduled'
    language: str = "en",
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
    ai_service = Depends(get_ai_service)
):
    """
    Add expense from natural language input.

    Args:
        user_input: Voice transcription or text (Urdu or English)
        expense_type: 'one_time', 'recurring', or 'scheduled'
        language: 'en' or 'ur'

    Example input (Urdu):
    "میں نے آج کھانے پر پانچ سو روپے خرچ کیے"
    (I spent 500 rupees on food today)
    """

    try:
        # Parse expense using AI
        expense_data = await ai_service.parse_expense(
            user_input=user_input,
            language=language,
            currency="PKR"
        )

        if expense_type == "one_time":
            # Save as one-time expense
            expense = Expense(
                user_id=current_user.id,
                title=expense_data.title,
                amount=expense_data.amount,
                category=expense_data.category,
                expense_type="one_time",
                paid_date=datetime.now()
            )
            db.add(expense)
            db.commit()

            return {
                "id": str(expense.id),
                "title": expense.title,
                "amount": expense.amount,
                "category": expense.category,
                "status": "saved"
            }

        elif expense_type == "recurring":
            # recurring_data should include frequency, frequency_day
            recurring = RecurringExpense(
                user_id=current_user.id,
                title=expense_data.title,
                amount=expense_data.amount,
                category=expense_data.category,
                frequency="monthly",  # Parse from input if needed
                is_active=True
            )
            db.add(recurring)
            db.commit()

            return {
                "id": str(recurring.id),
                "type": "recurring",
                "title": recurring.title,
                "amount": recurring.amount,
                "next_due": recurring.next_due_date
            }

        elif expense_type == "scheduled":
            # scheduled_data should include due_date
            scheduled = ScheduledExpense(
                user_id=current_user.id,
                title=expense_data.title,
                amount=expense_data.amount,
                category=expense_data.category,
                due_date=datetime.now().date()  # Parse from input
            )
            db.add(scheduled)
            db.commit()

            return {
                "id": str(scheduled.id),
                "type": "scheduled",
                "title": scheduled.title,
                "amount": scheduled.amount,
                "due_date": scheduled.due_date
            }

    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/")
async def get_expenses(
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db),
    category: str = None,
    expense_type: str = None
):
    """Get user's expenses with optional filtering"""

    query = db.query(Expense).filter(Expense.user_id == current_user.id)

    if category:
        query = query.filter(Expense.category == category)

    if expense_type:
        query = query.filter(Expense.expense_type == expense_type)

    expenses = query.order_by(Expense.created_at.desc()).all()

    return [
        {
            "id": str(e.id),
            "title": e.title,
            "amount": e.amount,
            "category": e.category,
            "type": e.expense_type,
            "date": e.created_at
        }
        for e in expenses
    ]


@router.get("/recurring")
async def get_recurring_expenses(
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all recurring expenses for current user"""

    recurring = db.query(RecurringExpense).filter(
        RecurringExpense.user_id == current_user.id,
        RecurringExpense.is_active == True
    ).all()

    return [
        {
            "id": str(r.id),
            "title": r.title,
            "amount": r.amount,
            "category": r.category,
            "frequency": r.frequency,
            "next_due": r.next_due_date,
            "last_paid": r.last_paid_date
        }
        for r in recurring
    ]


@router.get("/scheduled")
async def get_scheduled_expenses(
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all scheduled expenses for current user"""

    scheduled = db.query(ScheduledExpense).filter(
        ScheduledExpense.user_id == current_user.id,
        ScheduledExpense.is_paid == False
    ).all()

    return [
        {
            "id": str(s.id),
            "title": s.title,
            "amount": s.amount,
            "category": s.category,
            "due_date": s.due_date,
            "is_paid": s.is_paid
        }
        for s in scheduled
    ]


@router.post("/{expense_id}/mark-paid")
async def mark_expense_paid(
    expense_id: str,
    expense_type: str,  # 'recurring' or 'scheduled'
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Mark recurring or scheduled expense as paid"""

    if expense_type == "recurring":
        recurring = db.query(RecurringExpense).filter(
            RecurringExpense.id == expense_id,
            RecurringExpense.user_id == current_user.id
        ).first()

        if not recurring:
            raise HTTPException(status_code=404, detail="Expense not found")

        recurring.last_paid_date = datetime.now()
        # Calculate next due date based on frequency
        recurring.next_due_date = calculate_next_due_date(
            recurring.frequency,
            recurring.frequency_day
        )

        db.commit()

        return {"status": "marked_paid"}

    elif expense_type == "scheduled":
        scheduled = db.query(ScheduledExpense).filter(
            ScheduledExpense.id == expense_id,
            ScheduledExpense.user_id == current_user.id
        ).first()

        if not scheduled:
            raise HTTPException(status_code=404, detail="Expense not found")

        scheduled.is_paid = True
        scheduled.paid_date = datetime.now()

        db.commit()

        return {"status": "marked_paid"}
```

---

## Expo Mobile App Structure

```
expense-app/
├── app/
│   ├── (auth)/
│   │   ├── login.tsx
│   │   └── register.tsx
│   ├── (tabs)/
│   │   ├── home.tsx        # Dashboard
│   │   ├── expenses.tsx    # View expenses
│   │   ├── add.tsx         # Add expense
│   │   └── profile.tsx
│   └── _layout.tsx
├── components/
│   ├── ExpenseForm.tsx
│   ├── RecurringList.tsx
│   ├── ScheduledList.tsx
│   ├── ExpenseCard.tsx
│   └── VoiceInput.tsx
├── services/
│   ├── api.ts             # API client
│   ├── auth.ts            # Authentication
│   ├── notifications.ts   # Push notification handling
│   └── storage.ts         # Local storage
├── hooks/
│   ├── useExpenses.ts
│   ├── useAuth.ts
│   └── useNotifications.ts
├── screens/
│   ├── AddExpenseScreen.tsx
│   ├── VoiceInputScreen.tsx
│   └── DashboardScreen.tsx
├── i18n/
│   ├── en.json           # English translations
│   └── ur.json           # Urdu translations
└── app.json
```

### Key Mobile Components

#### 1. Voice Input Component (`components/VoiceInput.tsx`)

```typescript
import React, { useState } from 'react';
import { View, Button, Text, ActivityIndicator } from 'react-native';
import { Audio } from 'expo-av';
import * as Speech from 'expo-speech';

interface VoiceInputProps {
  onTranscription: (text: string) => void;
  language: 'en' | 'ur';
}

export const VoiceInput: React.FC<VoiceInputProps> = ({
  onTranscription,
  language
}) => {
  const [isRecording, setIsRecording] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [recording, setRecording] = useState<Audio.Recording | null>(null);

  const startRecording = async () => {
    try {
      await Audio.requestPermissionsAsync();
      await Audio.setAudioModeAsync({
        allowsRecordingIOS: true,
        playsInSilentModeIOS: true,
      });

      const rec = new Audio.Recording();
      await rec.prepareToRecordAsync(
        Audio.RecordingOptionsPresets.HIGH_QUALITY
      );
      await rec.startAsync();

      setRecording(rec);
      setIsRecording(true);
    } catch (error) {
      console.error('Failed to start recording:', error);
    }
  };

  const stopRecording = async () => {
    try {
      if (!recording) return;

      await recording.stopAndUnloadAsync();
      const uri = recording.getURI();

      setIsRecording(false);
      setIsTranscribing(true);

      // Send audio to backend for transcription
      const transcription = await transcribeAudio(uri, language);

      onTranscription(transcription);
      setIsTranscribing(false);
    } catch (error) {
      console.error('Failed to stop recording:', error);
    }
  };

  return (
    <View style={{ padding: 20 }}>
      {isTranscribing && <ActivityIndicator size="large" color="#0000ff" />}

      <Button
        title={isRecording ? "Stop Recording" : "Start Recording"}
        onPress={isRecording ? stopRecording : startRecording}
        disabled={isTranscribing}
      />

      <Text style={{ marginTop: 10, color: '#666' }}>
        Language: {language === 'en' ? 'English' : 'Urdu'}
      </Text>
    </View>
  );
};

async function transcribeAudio(uri: string, language: string): Promise<string> {
  // Use Whisper API or local transcription service
  const formData = new FormData();
  formData.append('audio', {
    uri,
    type: 'audio/wav',
    name: 'recording.wav',
  } as any);
  formData.append('language', language);

  const response = await fetch('https://your-api.com/transcribe', {
    method: 'POST',
    body: formData,
  });

  const data = await response.json();
  return data.transcription;
}
```

#### 2. Expense Form Component (`components/ExpenseForm.tsx`)

```typescript
import React, { useState } from 'react';
import {
  View,
  Text,
  TextInput,
  TouchableOpacity,
  StyleSheet,
  Alert
} from 'react-native';
import { Picker } from '@react-native-picker/picker';
import { addExpense } from '../services/api';

interface ExpenseFormProps {
  onSuccess: () => void;
  language: 'en' | 'ur';
}

export const ExpenseForm: React.FC<ExpenseFormProps> = ({
  onSuccess,
  language
}) => {
  const [title, setTitle] = useState('');
  const [amount, setAmount] = useState('');
  const [category, setCategory] = useState('Food');
  const [expenseType, setExpenseType] = useState('one_time');
  const [notes, setNotes] = useState('');
  const [loading, setLoading] = useState(false);

  const categories = ['Food', 'Transport', 'Bills', 'Entertainment', 'Health', 'Other'];

  const handleSubmit = async () => {
    if (!title.trim() || !amount.trim()) {
      Alert.alert('Error', 'Please fill in all required fields');
      return;
    }

    setLoading(true);
    try {
      const response = await addExpense({
        user_input: `${title} - Amount: ${amount}`,
        expense_type: expenseType,
        language: language,
      });

      if (response.ok) {
        Alert.alert('Success', 'Expense added successfully');
        setTitle('');
        setAmount('');
        setNotes('');
        onSuccess();
      }
    } catch (error) {
      Alert.alert('Error', 'Failed to add expense');
      console.error(error);
    } finally {
      setLoading(false);
    }
  };

  return (
    <View style={styles.container}>
      <TextInput
        style={styles.input}
        placeholder="Expense title"
        value={title}
        onChangeText={setTitle}
      />

      <TextInput
        style={styles.input}
        placeholder="Amount (PKR)"
        value={amount}
        onChangeText={setAmount}
        keyboardType="decimal-pad"
      />

      <Picker
        selectedValue={category}
        onValueChange={setCategory}
        style={styles.picker}
      >
        {categories.map(cat => (
          <Picker.Item key={cat} label={cat} value={cat} />
        ))}
      </Picker>

      <Picker
        selectedValue={expenseType}
        onValueChange={setExpenseType}
        style={styles.picker}
      >
        <Picker.Item label="One-time" value="one_time" />
        <Picker.Item label="Recurring" value="recurring" />
        <Picker.Item label="Scheduled" value="scheduled" />
      </Picker>

      <TextInput
        style={[styles.input, { height: 80 }]}
        placeholder="Notes (optional)"
        value={notes}
        onChangeText={setNotes}
        multiline
      />

      <TouchableOpacity
        style={[styles.button, loading && styles.buttonDisabled]}
        onPress={handleSubmit}
        disabled={loading}
      >
        <Text style={styles.buttonText}>
          {loading ? 'Adding...' : 'Add Expense'}
        </Text>
      </TouchableOpacity>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    padding: 20,
  },
  input: {
    borderWidth: 1,
    borderColor: '#ddd',
    borderRadius: 8,
    padding: 12,
    marginBottom: 12,
    fontSize: 16,
  },
  picker: {
    marginBottom: 12,
    borderWidth: 1,
    borderColor: '#ddd',
    borderRadius: 8,
  },
  button: {
    backgroundColor: '#007AFF',
    padding: 15,
    borderRadius: 8,
    alignItems: 'center',
  },
  buttonText: {
    color: 'white',
    fontSize: 16,
    fontWeight: 'bold',
  },
  buttonDisabled: {
    opacity: 0.6,
  },
});
```

---

## Setup Instructions

### Backend Setup

1. **Create virtual environment:**

   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

2. **Install dependencies:**

   ```bash
   pip install fastapi uvicorn sqlalchemy psycopg2-binary python-dotenv python-jose bcrypt pydantic apscheduler httpx langchain openai
   ```

3. **Set up environment variables (.env):**

   ```
   DATABASE_URL=postgresql://user:password@localhost/expense_tracker
   OPENAI_API_KEY=your_openai_key
   ONESIGNAL_API_KEY=your_onesignal_key
   JWT_SECRET_KEY=your_jwt_secret
   TIMEZONE=Asia/Karachi
   ```

4. **Initialize database:**

   ```bash
   alembic init alembic
   alembic revision --autogenerate -m "Initial migration"
   alembic upgrade head
   ```

5. **Run the server:**
   ```bash
   uvicorn main:app --reload
   ```

### Mobile Setup

1. **Create Expo app:**

   ```bash
   npx create-expo-app expense-tracker
   cd expense-tracker
   npm install expo-av expo-speech expo-notifications @react-native-picker/picker i18next react-i18next
   ```

2. **Configure notifications:**

   ```bash
   eas build --platform ios --profile preview  # For OneSignal setup
   ```

3. **Run the app:**
   ```bash
   npx expo start
   ```

---

## Testing Checklist

- [ ] User registration and login
- [ ] Add one-time expense (text and voice)
- [ ] Add recurring expense (daily/weekly/monthly/yearly)
- [ ] Add scheduled expense with due date
- [ ] Scheduler job runs daily and checks due expenses
- [ ] Push notification sent to mobile app
- [ ] User clicks notification and opens app
- [ ] Mark expense as paid
- [ ] View expense history by category
- [ ] Multi-language support (Urdu/English)
- [ ] Offline functionality (local cache, sync on reconnect)

---

## Security Considerations

1. **JWT Authentication**: All API endpoints require valid JWT tokens
2. **Password Hashing**: Use bcrypt for storing passwords
3. **Input Validation**: Use Pydantic schemas for all inputs
4. **HTTPS Only**: Always use HTTPS in production
5. **Rate Limiting**: Implement rate limiting on API endpoints
6. **CORS**: Configure CORS properly for Expo app
7. **Environment Variables**: Never commit secrets to git

---

## Performance Optimization

1. **Database Indexing**:

   ```sql
   CREATE INDEX idx_user_id ON expenses(user_id);
   CREATE INDEX idx_next_due_date ON recurring_expenses(next_due_date);
   CREATE INDEX idx_due_date ON scheduled_expenses(due_date);
   ```

2. **Caching**: Use Redis for caching user expenses
3. **Pagination**: Implement pagination for large expense lists
4. **Async Operations**: Use async/await for I/O operations
5. **Connection Pooling**: Configure database connection pooling

---

## Deployment

### Backend (AWS/DigitalOcean)

```bash
# Build Docker image
docker build -t expense-tracker-api .

# Deploy to AWS ECS or DigitalOcean App Platform
```

### Mobile (Expo)

```bash
# Build and submit to app stores
eas build --platform all
eas submit --platform ios --latest
eas submit --platform android --latest
```

---

## Future Enhancements

1. **Analytics Dashboard**: Visualize spending patterns
2. **Budget Alerts**: Notify user when approaching budget limit
3. **Export Reports**: Generate PDF/CSV reports
4. **Sharing**: Share expenses with family/roommates
5. **OCR Integration**: Extract data from receipt photos
6. **Multi-currency Support**: Convert between currencies
7. **Predictive Analytics**: ML-based spending forecasts
8. **WhatsApp Integration**: Get summaries via WhatsApp (especially for Pakistan)

---

## References

- FastAPI Documentation: https://fastapi.tiangolo.com/
- Expo Documentation: https://docs.expo.dev/
- SQLAlchemy ORM: https://docs.sqlalchemy.org/
- OpenAI API: https://platform.openai.com/docs/
- LangChain: https://python.langchain.com/
- APScheduler: https://apscheduler.readthedocs.io/
