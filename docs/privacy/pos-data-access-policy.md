# POS data access policy - product draft

Status: NOT legally approved; runtime connector remains unimplemented.

Separate RestroPilot login, local restaurant access and provider consent. Only an
active eligible owner/manager may initiate the reviewed connection workflow. The
server verifies the local link/role and remote merchant/location binding; browser
restaurant IDs and review/coverage JSON never grant permission.

For each capability, require a trusted immutable source-privacy review of exact
endpoint/query, fields, required read scopes and response shape. Prohibit full-body
fetch/subscription when the response can include forbidden data and source exclusion
is unverified. Discarding fields after receipt is not compliance with no-retrieval.

Keep provider credentials protected server-side. Future code must use secret-manager
references or tested envelope encryption with separate key control, rotation and
restricted service access. A reference field alone is not encryption. No secrets in
Git, frontend state/storage, responses, logs, analytics, failed jobs or artifacts.

Disconnect stops future jobs and fences in-flight work by connection generation;
provider revocation and permanent data deletion remain distinct actions. Scheduled
sync needs a current connection-scoped service grant, not permanent impersonation
of the user who connected it. Agent access remains a separately authorized feature.
