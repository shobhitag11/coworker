# ADR-008: Development identity provider

- Status: Accepted for development only
- Date: 2026-11-27

## Context
Enterprise SSO and the role model are open decisions (README 16).

## Decision
A fixed directory of synthetic users (`infra/environments/dev-users.yaml`)
signs in without passwords and receives an HS256 JWT. Roles are per project in
`project_members` and checked on every request. The provider refuses to run when
`COWORKER_ENVIRONMENT=production`.

## Consequences
Authorisation logic is production-shaped; authentication is not. Replace the
identity integration with the approved OIDC/SAML provider before any shared use.
