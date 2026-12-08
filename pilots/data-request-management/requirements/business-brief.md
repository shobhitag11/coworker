# Business brief - Data Request Management (synthetic pilot material)

> Synthetic material prepared for the Digital Co-worker pilot. It contains no
> real organisation, person or customer data.

## Problem

An energy and utilities organisation receives data requests from internal
business teams and other authorised stakeholders. Handling a request involves
manual intake, clarification, classification, identifying data owners,
access checks, approvals, data retrieval, validation, response preparation
and audit logging. Requests arrive by e-mail and spreadsheet, are often
incomplete, and are routed by hand.

## Desired outcome

An application that streamlines the request lifecycle: a consistent intake
form, automatic identification of missing information, routing to the
configured data owner, controlled approval with recorded reasons, and an
auditable history of every action and decision.

## Users

- Requester - submits a request and tracks its status.
- Data owner - reviews assigned requests and fulfils approved requests.
- Approver - approves, rejects or requests changes to access or release.
- Administrator - manages request categories, routing rules, the owner directory and reference data.
- Auditor - reviews status history, decisions and evidence.

## Constraints

- Synthetic or explicitly approved sample data only.
- No direct connection to production utility data platforms.
- Sensitive data is never released autonomously; release requires a human approver.
- Enterprise identity federation is out of scope for the pilot.

## Success measures

- Time from request submission to triage.
- Percentage of requests returned for clarification.
- Approval cycle time.
