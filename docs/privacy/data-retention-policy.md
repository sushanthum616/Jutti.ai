# Data retention policy - product draft

Status: NOT legally approved. No retention worker/storage is implemented in Phase A.
Real ingestion must remain blocked until an approved named policy has concrete
periods, responsible operator, legal/audit exceptions and tested backup expiry.
Do not interpret an unset duration as permission to retain data forever.

| Data class | Phase A / proposed requirement |
| --- | --- |
| Prohibited data / raw provider archives | Zero collection and zero retained copies, including logs/failed jobs |
| OAuth state | Short lived, single use; exact expiry selected and tested with connection implementation |
| Provider credentials | Only while connection needs access; revoke/rotate/destroy through a reviewed process |
| Normalized operational facts | Restaurant-approved operational purpose and retention period before real import |
| Audit and reconciliation evidence | Separately approved preservation obligations; no blind cascade deletion |
| Sync diagnostics / inbox user state | Bounded purpose-specific retention; exact periods before deployment |
| Backups and exports | Document expiry, restore-time deletion handling and tenant-specific access |

This draft deliberately invents no statutory retention period. A commercial release
must record concrete decisions rather than ship these unresolved placeholders as a
complete policy. Disconnect by itself does not delete saved orders or audit history.
