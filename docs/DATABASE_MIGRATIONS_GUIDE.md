# Database Migrations with Alembic - Complete Guide

## What is Alembic?

Alembic is a lightweight database migration tool for SQLAlchemy. It tracks changes to your database schema and allows you to:
- Create database schemas incrementally
- Roll back changes
- Apply migrations in development, staging, and production
- Keep track of all schema changes

---

## Initial Setup (One-time)

### 1. Install Alembic

```bash
pip install alembic
```

### 2. Initialize Alembic in your project

```bash
# Run from project root (where main.py is)
alembic init alembic
```

This creates an `alembic/` directory with:
```
alembic/
├── env.py              # Migration environment configuration
├── script.py.mako      # Template for migration scripts
├── versions/           # Directory for migration files
└── alembic.ini         # Configuration file
```

### 3. Configure Alembic (alembic/env.py)

Update `alembic/env.py` to import your models:

```python
# At the top of env.py, add:
from app.models.user import User
from app.models.expense import Expense, RecurringExpense, ScheduledExpense, ExpenseRecord, NotificationLog

# In env.py, find the line with:
# target_metadata = None
# Replace it with:
from database import Base
target_metadata = Base.metadata
```

### 4. Configure database URL (alembic.ini)

```ini
# Find the sqlalchemy.url line and update it:
sqlalchemy.url = postgresql://user:password@localhost:5432/expense_tracker

# Or better - use environment variable:
sqlalchemy.url = driver://user:pass@localhost/dbname
```

### 5. Create initial migration

```bash
# This creates a migration file that captures your current models
alembic revision --autogenerate -m "Initial migration"
```

### 6. Apply the migration

```bash
# This creates all tables in your database
alembic upgrade head
```

---

## Workflow: Adding or Updating a Model

### Scenario 1: Adding a New Model

**Step 1: Create the model file**

Create `models/budget.py`:

```python
from sqlalchemy import Column, String, Float, DateTime, ForeignKey, Boolean
from database import Base
from datetime import datetime
import uuid

class Budget(Base):
    __tablename__ = "budgets"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category = Column(String(100), nullable=False)
    monthly_limit = Column(Float, nullable=False)
    current_spent = Column(Float, default=0.0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
```

**Step 2: Import the model in main.py or env.py**

In `alembic/env.py`, add:

```python
from models.budget import Budget  # Add this import
```

**Step 3: Create migration file**

```bash
alembic revision --autogenerate -m "Add budgets table"
```

This creates a new migration file in `alembic/versions/` with a name like:
```
001_add_budgets_table.py
```

**Step 4: Review the migration file**

```bash
# View the generated migration
cat alembic/versions/001_add_budgets_table.py
```

The file will look like:

```python
"""Add budgets table

Revision ID: 001add_budgets
Revises: 001_initial
Create Date: 2024-06-28 10:30:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic
revision = '001add_budgets'
down_revision = '001_initial'
branch_labels = None
depends_on = None

def upgrade() -> None:
    # Create the budgets table
    op.create_table(
        'budgets',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('user_id', sa.String(36), nullable=False),
        sa.Column('category', sa.String(100), nullable=False),
        sa.Column('monthly_limit', sa.Float(), nullable=False),
        sa.Column('current_spent', sa.Float(), server_default='0.0', nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default='1', nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )

def downgrade() -> None:
    op.drop_table('budgets')
```

**Step 5: Apply the migration**

```bash
# Apply the migration to your database
alembic upgrade head
```

**Step 6: Verify**

```bash
# Connect to your database and verify the new table
psql -U user -d expense_tracker -c "\dt"

# You should see the new 'budgets' table
```

---

### Scenario 2: Updating an Existing Model (Adding a column)

**Step 1: Update your model**

In `models/user.py`, add a new field:

```python
class User(Base):
    __tablename__ = "users"
    
    # ... existing fields ...
    
    # Add new field
    last_login = Column(DateTime, nullable=True)
```

**Step 2: Create migration**

```bash
alembic revision --autogenerate -m "Add last_login to users table"
```

**Step 3: Review and apply**

```bash
# Review the generated migration
cat alembic/versions/002_add_last_login_to_users.py

# Apply it
alembic upgrade head
```

---

### Scenario 3: Updating an Existing Model (Removing a column)

**Step 1: Update your model**

Remove the field from `models/expense.py`:

```python
# REMOVE this line:
# description = Column(String(500), nullable=True)
```

**Step 2: Create migration**

```bash
alembic revision --autogenerate -m "Remove description from expenses table"
```

**Step 3: Review and apply**

```bash
alembic upgrade head
```

---

### Scenario 4: Updating an Existing Model (Changing column type)

**Step 1: Update your model**

Change a column type:

```python
class Expense(Base):
    # Change from String to Float
    # amount = Column(String(10))  # OLD
    amount = Column(Float)  # NEW
```

**Step 2: Create migration**

```bash
alembic revision --autogenerate -m "Change expense amount type from String to Float"
```

**Step 3: Review the migration**

This is a common problem - Alembic might not detect type changes. You may need to manually edit the migration:

```python
# In the migration file, you might need to:
op.alter_column('expenses', 'amount',
               existing_type=sa.String(),
               type_=sa.Float(),
               existing_nullable=True,
               nullable=False)
```

**Step 4: Apply**

```bash
alembic upgrade head
```

---

## Common Migration Commands

### Check migration status

```bash
# See which migrations have been applied
alembic current

# See the migration history
alembic history
```

### Rollback migrations

```bash
# Rollback to previous migration
alembic downgrade -1

# Rollback to specific migration
alembic downgrade 001_initial

# Rollback everything (be careful!)
alembic downgrade base
```

### Upgrade to specific migration

```bash
# Apply migrations up to a specific point
alembic upgrade 002_add_budgets

# Apply latest (head)
alembic upgrade head
```

### Create blank migration (for manual changes)

```bash
# Create migration without auto-detecting changes
# Use this when Alembic can't auto-detect your changes
alembic revision -m "Custom migration"

# Then edit the file manually in alembic/versions/
```

---

## Best Practices

### 1. Always Review Auto-Generated Migrations

```bash
# Before applying, always check what will happen
alembic upgrade head --sql

# This shows the SQL without applying it
```

### 2. Test Migrations Locally First

```bash
# Apply to local database
alembic upgrade head

# Test your app
python -m pytest

# If something breaks, rollback
alembic downgrade -1
```

### 3. Add Descriptive Migration Names

```bash
# Good ✅
alembic revision --autogenerate -m "Add budget management and monthly_limit column"

# Bad ❌
alembic revision --autogenerate -m "update"
```

### 4. Keep Migration Files Small

One logical change per migration:
```bash
# Good: One migration for one feature
alembic revision --autogenerate -m "Add budgets table"
alembic revision --autogenerate -m "Add alerts table"

# Bad: Multiple unrelated changes in one migration
alembic revision --autogenerate -m "Add budgets and alerts and notifications"
```

### 5. Never Edit Production Database Manually

Always use migrations:
```bash
# ✅ Correct
alembic upgrade head  # On production

# ❌ Wrong - Direct SQL
psql -U user -d db -c "ALTER TABLE..."  # Don't do this!
```

---

## Manual Migration Example (When Auto-Generate Fails)

Sometimes Alembic can't auto-detect changes (like renaming columns). Here's how to write manual migrations:

```bash
# Create empty migration
alembic revision -m "Rename expense title to name"
```

Then edit `alembic/versions/003_rename_expense_title_to_name.py`:

```python
"""Rename expense title to name

Revision ID: 003rename_expense
Revises: 002add_last_login
Create Date: 2024-06-28 11:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '003rename_expense'
down_revision = '002add_last_login'
branch_labels = None
depends_on = None

def upgrade() -> None:
    # Rename column
    op.alter_column('expenses', 'title', new_column_name='name')

def downgrade() -> None:
    # Rollback: rename back
    op.alter_column('expenses', 'name', new_column_name='title')
```

Then apply:
```bash
alembic upgrade head
```

---

## Deployment Workflow

### Development

```bash
# 1. Update your model
# 2. Create migration
alembic revision --autogenerate -m "Add new field"

# 3. Test locally
alembic upgrade head
python -m pytest

# 4. Commit to git
git add alembic/versions/
git add models/
git commit -m "Add new field"
```

### Staging

```bash
# Deploy to staging server
git pull
alembic upgrade head  # Apply migrations
python main.py       # Test the app
```

### Production

```bash
# Backup database first!
pg_dump expense_tracker > backup_$(date +%Y%m%d_%H%M%S).sql

# Deploy
git pull
alembic upgrade head  # Apply migrations carefully
systemctl restart expense-tracker
```

---

## Troubleshooting

### Problem: "Target database is not up to date"

```bash
# Solution: Check status
alembic current

# Apply pending migrations
alembic upgrade head
```

### Problem: "Constraint 'fk_...' already exists"

This happens when creating duplicate constraints. Solution:

```bash
# Option 1: Drop and recreate
alembic downgrade -1
alembic upgrade head

# Option 2: Manually remove constraint from migration file and recreate
```

### Problem: "Cannot emit change of datatype for column"

Some database migrations require special handling:

```python
# Instead of:
op.alter_column('table', 'column', type_=sa.NewType())

# Use:
op.execute('ALTER TABLE table ALTER COLUMN column TYPE newtype USING column::newtype')
```

### Problem: Migration fails on production

```bash
# Rollback to last working migration
alembic downgrade -1

# Fix the migration file
# Then try again
alembic upgrade head
```

---

## Git Workflow for Migrations

### 1. In your `.gitignore`, don't ignore migration files:

```
# DO NOT add to .gitignore:
# alembic/versions/

# Only ignore:
*.pyc
__pycache__/
.env
venv/
```

### 2. Commit migrations with code changes

```bash
git add models/
git add alembic/versions/
git commit -m "Add budget feature

- Add Budget model
- Add migration to create budgets table
- Add API endpoints for budget management"
```

### 3. In pull requests, review both model and migration changes

---

## Alembic Configuration Reference

Key settings in `alembic.ini`:

```ini
# Database URL
sqlalchemy.url = postgresql://user:password@localhost/expense_tracker

# Version location (where migration files go)
version_locations = alembic/versions

# Script location
script_location = alembic

# Compare metadata
compare_metadata = true

# Compare type affinity
compare_type = true
```

---

## Example: Complete Workflow

Here's a complete example of adding a new feature:

```bash
# 1. Create new model file
cat > models/notification_preference.py << 'EOF'
from sqlalchemy import Column, String, Boolean, DateTime, ForeignKey
from database import Base
from datetime import datetime
import uuid

class NotificationPreference(Base):
    __tablename__ = "notification_preferences"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    email_on_due = Column(Boolean, default=True)
    sms_on_due = Column(Boolean, default=False)
    daily_summary = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
EOF

# 2. Import model in alembic/env.py
# (Add: from models.notification_preference import NotificationPreference)

# 3. Create migration
alembic revision --autogenerate -m "Add notification preferences table"

# 4. View the migration
cat alembic/versions/*notification_preferences*.py

# 5. Test locally
alembic upgrade head

# 6. Verify table was created
psql -U user -d expense_tracker -c "SELECT * FROM notification_preferences;"

# 7. Commit
git add models/notification_preference.py alembic/versions/
git commit -m "Add notification preferences feature"
```

---

## Summary Checklist

- [ ] Update model file
- [ ] Import model in `alembic/env.py`
- [ ] Run `alembic revision --autogenerate -m "description"`
- [ ] Review generated migration file
- [ ] Test: `alembic upgrade head`
- [ ] Test your app works correctly
- [ ] Commit model + migration files to git
- [ ] Deploy: `git pull && alembic upgrade head`

---

## Useful Aliases (Add to ~/.bashrc or ~/.zshrc)

```bash
# Database migrations
alias am='alembic revision --autogenerate -m'
alias au='alembic upgrade head'
alias ad='alembic downgrade -1'
alias ac='alembic current'
alias ah='alembic history'

# Usage:
# am "Add users table"
# au
# ad
```

---

## References

- [Alembic Documentation](https://alembic.sqlalchemy.org/)
- [SQLAlchemy ORM](https://docs.sqlalchemy.org/en/20/orm/)
- [Alembic Migration Environment](https://alembic.sqlalchemy.org/en/latest/tutorial.html)
