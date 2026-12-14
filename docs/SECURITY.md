# Security & privacy (as implemented)
* Authentication: Django sessions, scrypt password hashing, password validators, HTTP-only cookies, CSRF on all writes, X-Frame-Options DENY.
* Workspace isolation: every query is scoped to the session's verified workspace membership; other workspaces' documents return 404; the graph uses one SelfGraph namespace per workspace. Tested.
* Roles: owner > admin > member > viewer, enforced server-side (viewer cannot upload; only admins manage members; only owners delete a workspace). Tested.
* Uploads: extension allow-list, size limit (`MAX_UPLOAD_MB`), file-signature check, SHA-256 duplicate detection, sanitised names, random storage names, path never exposed. Deleting a contract removes the file, text, findings and graph entities.
* Contract text is not logged. Error messages stored on documents contain exception types/short messages only.
* LLM: contract text is sent to the configured provider **only** if `LLM_API_KEY` is set. Without it everything stays local.
* Secrets: environment / `.env` (git-ignored). **Rotate any key that has been pasted into chats or tickets.**
* Not done: rate limiting, audit log, virus scanning, encryption at rest, SSO. Set `DJANGO_DEBUG=false`, `ALLOWED_HOSTS`, HTTPS and a real WSGI server for deployment.
