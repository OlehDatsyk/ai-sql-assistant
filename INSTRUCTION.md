# Installation Guide (Beginner-Friendly)

This guide assumes no prior experience with Python, Git, or deployment. Follow the steps in order for your operating system.

## 1. Install Python

You need **Python 3.11 or newer** (the project targets 3.13).

- **Windows:** Download from [python.org/downloads](https://www.python.org/downloads/). During install, **check the box "Add Python to PATH"** before clicking Install.
- **macOS:** Download from [python.org/downloads](https://www.python.org/downloads/), or if you use Homebrew: `brew install python`.
- **Verify it worked** - open a terminal (Command Prompt/PowerShell on Windows, Terminal on macOS) and run:
  ```bash
  python --version
  ```
  If that fails on macOS, try `python3 --version` instead.

## 2. Install Git

- **Windows:** Download and install from [git-scm.com](https://git-scm.com/download/win) (default options are fine).
- **macOS:** Run `git --version` in Terminal - if it's not installed, macOS will prompt you to install the Xcode Command Line Tools; accept and wait for it to finish.

## 3. Install Visual Studio Code (optional but recommended)

Download from [code.visualstudio.com](https://code.visualstudio.com/). This gives you a code editor with a built-in terminal, syntax highlighting, and a Python extension (install the "Python" extension from the Extensions panel once VS Code is open).

## 4. Get the project

Open a terminal and run:
```bash
git clone https://github.com/<your-username>/ai-sql-assistant.git
cd ai-sql-assistant
```
(If you downloaded a ZIP instead of using Git, extract it and `cd` into the extracted folder.)

## 5. Create a virtual environment

A virtual environment keeps this project's Python packages separate from everything else on your computer.

**Windows (Command Prompt/PowerShell):**
```bash
python -m venv venv
venv\Scripts\activate
```

**macOS (Terminal):**
```bash
python3 -m venv venv
source venv/bin/activate
```
You'll know it worked because your terminal prompt now starts with `(venv)`.

## 6. Install dependencies

```bash
pip install -r requirements.txt
```
This installs FastAPI, Uvicorn, SQLAlchemy, and the optional AI provider SDKs. It can take a minute or two the first time.

## 7. Set API keys (optional)

The app works fully **without any API key** - SQL generation, explanation, optimization, and validation all use built-in rule-based engines. If you'd like AI-enhanced results:

1. Copy the example environment file:
   - Windows: `copy .env.example .env`
   - macOS: `cp .env.example .env`
2. Open `.env` in a text editor and paste in your key, e.g.:
   ```
   OPENAI_API_KEY=sk-...your-key...
   ```
   You only need **one** of `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GEMINI_API_KEY`. Never share this file or commit it to GitHub - `.gitignore` already excludes it.

## 8. Run the app locally

```bash
uvicorn app:app --reload
```
Then open your browser to **http://127.0.0.1:3004**. The `--reload` flag automatically restarts the server when you edit code - useful while developing, remove it for a production-style run.

**Alternative - one-click start scripts** (do steps 5-8 for you automatically):
- Windows: double-click **`Start App.bat`**
- macOS: double-click **`Start App (Mac).command`** (if macOS blocks it as "unidentified developer", right-click it and choose **Open** once, or run `chmod +x "Start App (Mac).command"` first)

## 9. Deploying to Render

1. Push your project to a GitHub repository (create one on [github.com](https://github.com/new), then `git remote add origin <your-repo-url>`, `git add .`, `git commit -m "Initial commit"`, `git push -u origin master`).
2. Create a free account at [render.com](https://render.com).
3. Click **New -> Blueprint**, connect your GitHub account, and select your repository. Render will read `render.yaml` and configure everything automatically.
4. If you want AI features, add your key under the service's **Environment** tab (`OPENAI_API_KEY`, etc.) - leave it blank to run in rule-based mode.
5. Click **Deploy**. After a couple of minutes your app will be live at a `*.onrender.com` URL. You can verify it's healthy by visiting `<your-url>/api/health`.

## 10. Deploying to Railway

1. Push your project to GitHub (see step 9.1 above if you haven't already).
2. Create a free account at [railway.app](https://railway.app).
3. Click **New Project -> Deploy from GitHub repo** and select your repository. Railway detects `railway.json` and uses Nixpacks to build automatically.
4. Under the **Variables** tab, add any AI provider key you want (optional).
5. Railway assigns a public URL automatically once the deploy finishes - check `/api/health` there too.

## 11. Troubleshooting

| Problem | Fix |
|---|---|
| `python: command not found` | Use `python3` instead of `python` (common on macOS/Linux). |
| `pip: command not found` | Make sure the virtual environment is activated (you should see `(venv)` in your prompt), or use `python -m pip install -r requirements.txt`. |
| Port 3004 already in use | Run `uvicorn app:app --reload --port 8001` and open `http://127.0.0.1:8001` instead. |
| `ModuleNotFoundError` for a package | Your virtual environment isn't activated, or `pip install -r requirements.txt` didn't finish successfully - re-run it. |
| macOS blocks `Start App (Mac).command` | Right-click the file -> **Open** -> confirm, or run `chmod +x "Start App (Mac).command"` in Terminal first. |
| App loads but AI features say "rule-based" only | That's expected without an API key - it's not an error. Add a key to `.env` (local) or the platform's environment variables (Render/Railway) to enable AI mode. |
| Render/Railway deploy fails on build | Check the build logs for the exact error; almost always it's a typo in an environment variable name or a version mismatch - confirm `requirements.txt` matches what's committed. |
| Database resets after every deploy | This is expected with the default local SQLite file on ephemeral hosting - point `DATABASE_URL` at a managed Postgres database for persistence across deploys. |

If you get stuck, re-read the exact error message in the terminal - it almost always names the missing file, module, or variable directly.
