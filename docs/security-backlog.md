# Security backlog from Step 10

All three recommendations remain open. Step 11 keeps command text, arguments,
responses and handler exceptions out of logging. The terminal and router have
no logger and the core logs only fixed lifecycle events. None of these items
blocks local text input under that design.

- **Medium — Sensitive data redaction.** Add structured event filtering before
  expanding logging to include dynamic data. Never log raw input or credentials.
  Test both console and rotated files with synthetic secrets.
- **Low — Log write failures.** Decide how to report write and rollover
  failures without exposing file paths. Test disk and permission failures
  after a handler opens. They can currently leave the process exit code at 0.
- **Low — Foundation tests.** Add rollover and retention tests, invalid UTF-8,
  missing and unexpected fields, security setting changes, duplicate environment
  keys, nonempty credential precedence and handler cleanup on exceptions.
  Reduce dependence on textual replacements in the shared TOML fixture.
