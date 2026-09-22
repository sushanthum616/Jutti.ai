# RestroPilot

Restaurant operations intelligence platform combining software, data, forecasting,
and a manager-led agent layer.

## Frontend checkpoint

The React/TypeScript frontend is ready for local demonstration. It uses synthetic
data and a scripted assistant by default. Existing restaurant and inventory APIs
can be inspected through the read-only Backend connection screen. The analytics
and agent integrations are pending backend contracts.

```sh
cd frontend
npm ci
npm run dev
```

- [Frontend setup, features and checks](frontend/README.md)
- [Integration handoff and remaining backend dependencies](docs/frontend-handoff.md)
- [Five-minute demo and acceptance checklist](docs/frontend-demo.md)
- [Existing database operations](docs/database-operations.md)
- [Existing restaurant API handoff](docs/restaurant-api-handoff.md)
- [Existing inventory read contract](docs/inventory-api-contract.md)
- [ML setup](ml/README.md)

This working copy has not been pushed to GitHub. See the handoff for merging the
frontend additions into an authenticated clone of the team repository.
