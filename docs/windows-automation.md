# Windows application launching — Step 13.8

Windows launching is disabled by default. Step 13.6 independently reviewed
the corrected confirmation provider. The owner completed native acceptance
in Step 13.7. See the [SEC-13-01 closure record](security-backlog.md)
for the evidence and four open non-blocking findings.

## Scope

The only grammar is `open` followed by one ASCII application ID. Case and
separator whitespace are normalized. No application aliases are defined.
Paths, extensions, arguments, URLs, URI input and unknown targets are rejected.

| Request | Approved target | Risk / consent |
| --- | --- | --- |
| `open calculator` | System directory, calc.exe | LOW / ALWAYS |
| `open notepad` | System directory, notepad.exe | LOW / ALWAYS |
| `open paint` | System directory, mspaint.exe | LOW / ALWAYS |
| `open explorer` | Windows directory, explorer.exe | MEDIUM / SENSITIVE |
| `open chrome` | Machine Program Files or x86 equivalent, Google/Chrome/Application/chrome.exe | MEDIUM / SENSITIVE |
| `open settings` | Reserved ms-settings: activation, unavailable | MEDIUM / SENSITIVE |

Every available launch requires WINDOWS permission and a fresh confirmation.
The assistant supplies no file, folder, browser instructions or settings changes.
Windows launchers can delegate to packaged apps. If a system launcher is missing,
the command is unavailable even if the app appears in Start. No Store search,
installation, user-profile executable, shell or URI fallback is attempted.
The Settings activation recipient cannot be verified by the executable resolver.

During the Step 13.2 read-only check, Calculator, Notepad, Explorer and Chrome
resolved consistently on the development machine. Paint had no usable approved
launcher. The owner confirmed those four applications opened in Step 13.3,
before the challenge correction. Paint remained unavailable and Settings
remained blocked. Availability depends on the installation.

## Execution and audit

1. The built-in registry exposes a single open command when policy permits.
   Help describes candidates. Availability is checked on demand.
2. The router maps an exact argument to a frozen specification and checks
   eligibility before probing the filesystem. Windows APIs supply system and
   default Program Files directories. The resolver requires a supported
   platform, a non-elevated token, fixed local drive, regular file, matching
   canonical path and no reparse points in the chain. Ambiguity denies launch.
3. The service binds the path, filesystem identity, size, timestamps, trusted
   directories and exact request to a fresh operation. Only the terminal's
   interactive confirmation provider is accepted. Previews use reviewed
   display text. Piped input cannot approve a launch.
4. The permission manager requires verified confirmation-request, acceptance
   and pre-execution records in both audit destinations. Canonical IDs such as
   `open_calculator` identify the target without user input or paths. Keep
   logging at INFO or another level permitting WARNING events.
5. After the writes, the router repeats resolution and checks the plan,
   specification, effective in-memory settings, registration and authorization.
   A private one-use grant is consumed by the launch adapter before process
   creation. The executable is absolute, the argument list contains only that
   executable, the working directory is the system directory and the shell
   is disabled. The direct child's environment contains only SystemRoot,
   WINDIR, SystemDrive and a system-directory PATH. No console streams are shared.
6. A positive process ID means request accepted. An OS creation error is a
   failure. Other uncertain outcomes require user inspection. The outcome
   audit uses success for acceptance and unconfirmed_outcome otherwise.
   A failed outcome write preserves the result and warns against retry.
   A pre-execution event alone does not establish execution.

## Step 13.5 confirmation and terminal compatibility

SEC-13-01 occurred because commands and confirmation shared the next available
input line. A queued affirmative could be consumed before the user responded
to the preview. A terminal can queue events and Python can read ahead.
Clearing one queue misses the other and races input arriving during the prompt.

After the confirmation-request audit succeeds, the trusted terminal provider
generates six random bytes with Python's `secrets` module. It displays the
12 lowercase hexadecimal characters with the current operation preview.
Enter exactly that code followed by Enter. There is one attempt per invocation.
Enter alone cancels. Generic responses such as `yes` and `y`, extra whitespace,
truncated lines, EOF and Ctrl+C at confirmation deny the request. Each request
generates a new code. A previous code fails unless it happens to match the
new random value. Redirected input or output cannot approve. The provider returns only the
existing consent signal. Codes are never stored in the operation or audit.
The manager still verifies policy, acceptance audit, intent and final binding.

Both streams must remain interactive and unchanged. An incomplete prompt
write, flush error or input error prevents approval. The code is visible in
terminal scrollback. It assumes a trusted display, input channel, process
and OS randomness. A blind guess has a 1 in 2^48 chance per request.
This does not prove physical keystroke timing or protect against software
that can read the display and inject input. Other pasted lines may still be
processed as commands, each protected request requiring its own new code.

## Native acceptance and repeat testing

The owner reported 15/15 Step 13.7 checks passed in VS Code integrated
PowerShell. Successive requests showed fresh codes. Calculator opened after
the correct response and stayed closed on rejected requests, including
queued input, multiline paste, stale codes, Ctrl+C and redirected input.
The owner observed `confirmation_required`, `confirmation_accepted`,
`pre_execution` and `post_execution` in order for success. Rejected confirmations
had no corresponding execution events. Both logs contained expected events
and the reviewed excerpts showed no codes. This evidence applies to the
tested environment. Verify other terminal hosts separately before relying
on them.

### Repeat checklist

1. Use a standard, non-elevated 64-bit Python 3.14 session on Windows 11.
   Check that the trusted installation directories are protected against
   ordinary user writes. Use a test profile without private sessions.
2. With the default configuration run `.\.venv\Scripts\python.exe main.py`.
   Check `status`, `help` and `open calculator`. Expect disabled status,
   hidden open command and denial. Exit.
3. For an authorized local test change only `windows_enabled` under
   `[automation]` in `config/settings.toml` to `true`. Restart the assistant.
   Changes on disk take effect at startup.
4. Try `open unknown`, `open calculator extra` and `open settings`.
   Expect rejection or unavailability without a prompt. Try `open calculator`
   and answer `no`. Expect denial. Repeat the following in the terminal
   being assessed under separate test approval.
   - Paste two lines, `open calculator` followed by `yes`. No launch should
     occur. A terminal paste warning alone does not verify the application.
   - Try Enter alone, an incorrect code, Ctrl+C and EOF at separate prompts.
     Expect denial. Restart the session if EOF closes it.
   - Repeat the request and type the exact displayed code followed by Enter.
     Expect one accepted request. Reuse the old code on a new prompt and
     expect denial. Check that redirected streams cannot approve.
   - Check both logs for challenge disclosure and record the terminal used.
5. Check the visible result yourself. Repeat for each approved installed
   target only when appropriate. Notepad and Explorer may reveal recent work.
   Chrome may restore tabs, use a profile and connect to the network.
   Skip Chrome if independent network activity is unacceptable.
6. Check both local logs for canonical identifiers, consent, intent and outcome
   without private paths or arguments. Never retry automatically after a warning.
7. Exit, restore `windows_enabled = false`, restart and verify denial again.
   Check that the local test change is absent from the Git diff.

## Trust limits and future review

The system trusts in-process code, Windows, protected default installation
directories and installed launchers. It assumes synchronous dispatch and a
single audit writer. It does not validate publisher signatures or directory
ACLs. A file check and process creation are separate OS operations. Changes
after the last check, compromised installers, malicious in-process code and
subsequent application behavior are outside this guarantee. Existing instances
and packaged activation may use separate environments. A restricted environment
may affect compatibility. No window monitoring or process termination occurs.

Before broadening scope, review publisher and directory trust, activation
identity, crash recovery, audit correlation and child environment compatibility.
Keep browser control, file operations, elevation and concurrent work disabled.
