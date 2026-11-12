# Self-hosted runners

Audience: person

CI (`.github/workflows/validate.yml`) runs on two runners the maintainer hosts: a Linux runner in a container
and a Windows runner on the same machine. A private repository pays for every minute on GitHub's own
runners; a self-hosted runner costs nothing. Jobs wait in the queue while the machine or Docker is off, and
start once it is back.

> **Before this repository goes public, remove these runners and switch the workflow's labels back to
> `ubuntu-latest` and `windows-latest`.** On a public repository anyone can open a pull request, and a
> self-hosted runner would run that pull request's code on this machine. GitHub's runners are free for
> public repositories.

Registering a runner needs a one-time token. Only someone who can open the repository's settings can take
one: **Settings > Actions > Runners > New self-hosted runner**. The page shows the token inside the commands it
lists; it expires after an hour. Nothing in this folder holds a token.

## Linux runner (Docker)

Docker must be running. From the repository root, with a token from the page above (choose Linux there only to
read the token; the commands it shows are not needed):

```bash
RUNNER_TOKEN=<token> docker compose -f .github/runners/docker-compose.yml up -d
docker compose -f .github/runners/docker-compose.yml logs -f linux
```

The log ends with `Listening for Jobs` when the runner is ready. It registers once: its home is the named
volume `amk-runner_home`, so later starts (`docker compose ... up -d`, or Docker starting again after a reboot,
since it restarts unless stopped) need no token.

- Stop: `docker compose -f .github/runners/docker-compose.yml stop`
- Remove for good: `docker compose -f .github/runners/docker-compose.yml down -v`, then delete the runner on the
  Runners page.

It uses the official image `ghcr.io/actions/actions-runner` (Ubuntu 24.04, with git and Python); the runner
updates itself inside the volume.

## Windows runner

Open PowerShell **as administrator** (installing a service needs it) and go to the drive root first:

```powershell
cd C:\
```

An administrator PowerShell starts in `C:\Windows\System32`, and the page's first command
(`mkdir actions-runner; cd actions-runner`) is relative. A runner unpacked there registers, but its service
cannot start: `RunnerService.exe` is a 32-bit program, Windows redirects a 32-bit program's `System32` to
`SysWOW64`, so it finds no configuration and fails with "This application could not be started"
(`Exit code -2146232576 ... RunnerService.exe init`).

Then, on the Runners page, choose **Windows** and run the commands it shows. They create
`C:\actions-runner`. When `config.cmd` asks:

- runner group, name, labels and work folder: press Enter for the defaults (the default labels
  `self-hosted`, `Windows`, `X64` are what the workflow asks for);
- **run as a service: answer Y**, so it starts with Windows and needs nobody logged in.

The Windows job parses `extract_access.ps1` with Windows PowerShell 5.1 and, when a pull request touches the
Access automation, the workflow or the requirements, runs the tests. It does not run Access itself.

- Remove: in the runner folder, `./config.cmd remove --token <token from the Runners page>`.

### Python for the Windows runner (once)

`actions/setup-python` installs Python on Windows with an installer that needs administrator rights, and the
service runs as `NETWORK SERVICE`, so on this runner it fails with "Error happened during Python
installation". Install the version the workflow asks for into the runner's tool cache once, from an
administrator PowerShell; `setup-python` then finds it and installs nothing:

```powershell
$zip = "$env:TEMP\python-3.11.9-win32-x64.zip"
Invoke-WebRequest "https://github.com/actions/python-versions/releases/download/3.11.9-9947079978/python-3.11.9-win32-x64.zip" -OutFile $zip
Expand-Archive $zip "$env:TEMP\python-3.11.9-setup" -Force
cd "$env:TEMP\python-3.11.9-setup"
$env:RUNNER_TOOL_CACHE = "C:\actions-runner\_work\_tool"
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

It ends with `Create complete file`. This is the same package and script `setup-python` uses (from
`actions/python-versions`); only the account that runs it differs. Repeat it when the workflow's
`python-version` changes. Running the service as an administrator would also work, and would give every job
administrator rights on this machine.

## What the workflow expects

| Job | Labels | Runs |
| :--- | :--- | :--- |
| `scope` | `self-hosted`, `linux` | decides from the changed files how much a pull request runs |
| `validate (linux, 3.11)` | `self-hosted`, `linux` | compile, structure, stage cards, tests |
| `validate (windows, 3.11)` | `self-hosted`, `windows` | the same, tests only when needed, and the PowerShell parse |
| `validate (macos, 3.11)` | GitHub's `macos-latest` | only when the workflow is started by hand with `macos` ticked (billed while private) |

`actions/setup-python` installs Python 3.11 into the runner's tool cache on the first run, so the first job on
each runner takes a few minutes longer.

The tests use every core (`pytest -n auto`); a run on the machine you work on competes with your work for
the few minutes it takes.
