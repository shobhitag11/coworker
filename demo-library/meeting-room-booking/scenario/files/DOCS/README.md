# Meeting Room Booking

Employees reserve meeting rooms through shared calendars and chat. Rooms get double-booked, nobody can see what is free and room details are out of date.

## What it does

- See rooms and availability by day
- Book a slot without double-booking
- Cancel a booking
- Manage rooms and capacity

## Roles

- **Employee** - Looks for a free room, books it and cancels their own bookings.
- **Administrator** - Manages rooms and capacity and can cancel any booking.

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
