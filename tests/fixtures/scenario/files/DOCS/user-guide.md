# User guide

The application uses a **demo identity** for the pilot: open
`/identity`, enter an e-mail address and choose a role. The identity is kept in
a browser cookie. API callers send `X-User` and `X-Role` headers instead.

## Requester

1. Choose the `requester` role and open **New request**.
2. Complete the form. Required: title, business purpose, data subject,
   category, date range (from and to) and requested format. Geography,
   granularity and urgency are optional (urgency defaults to `normal`).
3. Submit. You are taken to the request page showing its reference.
4. If information is missing, the page lists each missing field with an
   explanation and the request shows `CLARIFICATION_REQUIRED`. Fill in the
   missing fields in the form on that page and choose **Supply details**.
   The request stays in clarification until every required field is present.
5. Once complete, the request is routed: `AWAITING_APPROVAL` with the
   owner and queue shown, or `ADMIN_QUEUE` when its category has no rule.
6. **Data requests** lists only your own requests.

## Data owner

Choose the `data_owner` role with the owner e-mail configured in the routing
rules (for example `metering.data.owner@example.test`). The list shows the
requests routed to you.

## Approver

1. Choose the `approver` role. The list shows all requests.
2. Open a request in `AWAITING_APPROVAL`, enter a reason and choose
   **Approve** or **Reject**. A reason is required.
3. The decision, approver, reason and UTC timestamp appear on the request.
   Decisions are final in this release.

## Administrator and auditor

Both roles can view all requests. Routing rule administration and the
history view are planned for the next milestone.

## Routing rules (synthetic)

| Category | Owner | Queue |
|---|---|---|
| consumption | metering.data.owner@example.test | Metering Data |
| network-assets | asset.data.owner@example.test | Network Assets |
| outages | operations.data.owner@example.test | Network Operations |
| customer-service | (none) | Administrator |
