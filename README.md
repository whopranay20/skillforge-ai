# SkillForge AI

SkillForge AI is a local Streamlit app for reviewing resumes, comparing them with job descriptions, and building a career learning plan.

## Set up on Windows

The app was tested on Windows with Python 3.13.7. Open Command Prompt in the project folder. If the project already has a working `.venv`, use it. For a fresh checkout, create it first.

```cmd
py -3.13 -m venv .venv
```

Install the runtime dependencies and start the app.

```cmd
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -B -m streamlit run app.py --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false
```

Open `http://127.0.0.1:8501` in your browser.

## Try the demo

- On **Home**, choose **Load sample** followed by **Compare skills**. The sample matches **3 of 5 skills (60%)** and shows exercises for the two gaps.
- Open **Resume Upload** to upload a text-based PDF or DOCX and review the extracted text.
- Open **Skills Analyzer** to check the evidence for detected skills and confirm uncertain matches.
- Open **Career Roadmap** to choose a target role, track tasks, and download a Markdown copy. Progress is kept in the current browser session. The export includes the plan and progress.

## Learning Hub

Open **Learning Hub** from Home or the sidebar. Try the SQL demo or search for a skill, save it, and create a learning path with your goal, starting level, weekly time, and preferred style. Plans, lesson notes, and progress are saved in this browser for the current app address.

The demo uses authored examples and local planning rules. Custom skills use a practice template and a trusted learning resource you choose. For a future AI-assisted version, the planner interface is in `modules/learning_assets/model.mjs` and the Streamlit data bridge is in `modules/learning_hub.py`. A backend can return the same course structure, keep credentials server-side, and replace browser storage when account sync is needed.

## Run the tests

```cmd
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -B -m pytest -q
```

The runtime and test manifests pin the direct dependencies. Pytest discovers tests under `tests/` and skips local `*_backup.py` files.

Keep local page backups in backups/pages so Streamlit only discovers active files during startup.

If Node.js is available, run `node --test tests/learning_model.test.mjs` to check the learning model. Node.js is only needed for that test command.
