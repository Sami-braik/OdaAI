# 09 | Separate GitHub repository and continuous pushes

Scope: backend code and its documentation only. Suggested repository name oda-room-backend. Use the actual owner and repository supplied by the user. No frontend code, generated dist, original ZIP, .env, .venv, database files, photos or credentials. The Markdown client snapshots are intentional contract documentation. Use a private repository for team work unless the owner chooses otherwise. Never publish to a guessed destination.

## Prepare once in Windows PowerShell

Check git --version, gh --version and gh auth status. If needed use gh auth login interactively or Git Credential Manager. Do not paste a token into a URL or prompt. If gh is unavailable, ordinary Git works. Run from a directory outside the frontend repository.

### A. Empty GitHub repository

Create an empty repository on GitHub under your account. In this example the folder already contains the extracted kit. Replace OWNER and the name before executing. Check that the remote really is empty with git ls-remote. If it has commits use B. Run only on a new directory outside any other Git tree.

```powershell
Set-Location .\oda-room-backend
git init -b main
git remote add origin https://github.com/OWNER/oda-room-backend.git
git remote -v
git ls-remote origin
git status --short
git add -- CLAUDE.md START_HERE_AR.md docs
git diff --cached --stat
git diff --cached
git commit -m "docs: add Oda backend implementation brief"
git push -u origin main
git switch -c feature/room-assistant-api
```

Only the initial documentation bootstrap goes to an empty main. For a protected default branch use the owner's required initialization flow. Mark S00 as verified in the next progress update after checking the remote.

### B. Repository already has history

Clone first, inspect existing documentation and merge kit files without overwriting the team's CLAUDE.md. Use the actual default branch reported by git remote show origin. For an already cloned repository skip clone and inspect status first.

```powershell
git clone https://github.com/OWNER/oda-room-backend.git
Set-Location .\oda-room-backend
git remote show origin
git status --short --branch
git switch -c feature/room-assistant-api
# Copy or merge the documentation kit now
git add -- CLAUDE.md START_HERE_AR.md
git add -- docs/01-PRODUCT.md
git add -- docs/02-ARCHITECTURE.md
git add -- docs/03-STACK-SQLSERVER.md
git add -- docs/04-DATA.md
git add -- docs/05-HTTP.md
git add -- docs/06-AI-LAYOUT.md
git add -- docs/07-QUALITY.md
git add -- docs/08-DELIVERY.md
git add -- docs/09-GITHUB.md
git add -- docs/PROGRESS.md
git add -- docs/reference/API_CONTRACT.md
git add -- docs/reference/CLIENT.md
git add -- docs/reference/TYPES.md
git diff --cached
git commit -m "docs: add Oda backend implementation brief"
git push -u origin feature/room-assistant-api
```

For an existing feature branch, switch to it and inspect divergence before proceeding. Never discard unstaged edits or silently change an existing origin. If a repository has unrelated docs, enumerate only the kit files. Do not re-run S00 if the user already did it.

## Every implementation slice

Use one feature branch throughout this build so dependent slices are visible immediately. Use a single review PR when requested, preserve individual commits and do not auto-merge. Adapt the paths to the actual slice. Never stage the entire working tree blindly.

```powershell
git status --short --branch
git fetch origin
git branch --show-current
# Run relevant tests, update docs/PROGRESS.md, stage only intended files
git add -- docs/PROGRESS.md
# Add actual source, migrations and test paths by name
git diff --cached --check
git diff --cached --stat
git diff --cached
# Example only, use the actual subject for the completed work
git commit -m "feat: validate room dimensions and openings"
$branch = git branch --show-current
if (!$branch -or $branch -in @("main","master")) { throw "Expected feature branch" }
git push -u origin $branch
if ($LASTEXITCODE -ne 0) { throw "Push failed" }
$local = git rev-parse HEAD
$remoteLine = git ls-remote origin "refs/heads/$branch"
if (!$remoteLine -or (($remoteLine -split "\s+")[0] -ne $local)) { throw "Remote SHA mismatch" }
git log -1 --oneline
```

Verify the branch is the approved one before committing as well. Confirm the last commit and test status in the session report. Keep CI status separate from push success. Fetch and inspect before resuming. If another developer pushed, compare history and reconcile without force or overwriting. Do not bypass protections or checks. When offline keep one local commit per slice, list pending SHAs and push in order when access returns. Never run git reset --hard, git clean -fd or git push --force as routine recovery.

After review, if authorized, use gh pr create with the real base and head and a summary of scope, validation, migrations, privacy and pending checks. Prefer a merge strategy preserving separate commits. No PR, merge, release or deployment solely because a push succeeded.

References: [GitHub existing local code](https://docs.github.com/en/repositories/creating-and-managing-repositories/adding-locally-hosted-code-to-github), [Git push](https://git-scm.com/docs/git-push), [Claude Code project instructions](https://code.claude.com/docs/en/memory).
