# Keep the app loopback-only

The v1 app binds only to loopback, has no remote-host option or user
authentication, and requires a random per-process capability for editor-opening
requests. Read APIs expose only the current repository model, while all source
paths are resolved from server-held bindings; this deliberately limits remote
use in exchange for a meaningful security perimeter around module imports and
local editor control.
