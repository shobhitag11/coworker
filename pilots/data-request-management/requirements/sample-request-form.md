# Sample data request form (synthetic)

| Field | Description | Required |
|---|---|---|
| Title | Short name of the request | Yes |
| Business purpose | Why the data is needed and how it will be used | Yes |
| Data subject | What the data describes (e.g. half-hourly consumption, network asset register) | Yes |
| Category | One of: consumption, network-assets, outages, customer-service | Yes |
| Geography | Region or area the data covers | No |
| Date range | Start and end date of the data requested | Yes |
| Granularity | e.g. half-hourly, daily, monthly | No |
| Urgency | low, normal, high | No (defaults to normal) |
| Requested format | csv, xlsx or json | Yes |
