# Customer Complaint Management

A utility's customer service agents receive complaints by phone and e-mail. They are tracked in spreadsheets, routed by hand to the right team and nobody sees how long complaints have been open.

## What it does

- Log a complaint
- Route complaints to the right team
- Update status with notes
- See open complaints by age

## Roles

- **Support agent** - Logs complaints received from customers.
- **Resolution team member** - Works the queue of their own team and updates status with notes.
- **Supervisor** - Monitors open complaints by age and closes resolved complaints.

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
