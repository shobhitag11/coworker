# Equipment Loan Tracker

Engineering teams share test equipment, laptops and tools. Loans are agreed over chat and spreadsheets, so nobody knows what is available, requests go unanswered and overdue items are discovered late.

## What it does

- Browse and search equipment
- Request a loan
- Approve or reject requests
- See overdue loans on a dashboard

## Roles

- **Staff** - Engineers who browse equipment and request loans.
- **Manager** - Approves or rejects requests and tracks overdue equipment.

## Run it

Use the one-click launcher in the release package, or:

```
cd backend
pip install -r requirements.txt
cd ../frontend && npm install && npm run build
cd ../backend
uvicorn app.main:create_app --factory --port 8000
```

The application seeds demo data on first start. Choose who you are signed in as from the selector at the top right.
