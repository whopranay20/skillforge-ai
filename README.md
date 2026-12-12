# SkillForge AI

SkillForge AI is a Streamlit portfolio project that turns résumé evidence and a job description into an explainable skill comparison and practice plan. It uses Python, SQLite, local keyword rules, and versioned occupational reference data from four sources. The demo opens with fictional data and requires no account or API key.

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

## 60-second recruiter walkthrough

1. **0–10 seconds.** Open Home and click **Try demo**. The matcher opens with a fictional résumé and Business Intelligence Intern posting.
2. **10–25 seconds.** Read **3/5 (60%)** under Skill coverage. Python, SQL, and Excel have positive résumé snippets. Power BI and Tableau are required and show **Not evidenced in this résumé**.
3. **25–45 seconds.** Scroll to **Preview Impact** on the same screen. The suggested deliverable is a Power BI dashboard with three KPIs and a regional drill-down. Compare current coverage with **4/5 (80%)** if the project is completed and documented in the résumé.
4. **45–60 seconds.** Expand **View fictional résumé and posting** to review the input. Choose **Compare your own résumé** to use a reviewed upload or pasted text with a job description you supply.

Skill coverage divides positive résumé mentions of recognized required skills by the number of distinct recognized required skills. Preferred and unclear wording stays visible for review. Label must-haves separately when a posting uses alternatives, examples, or conflicting priorities. The preview changes only the hypothetical coverage. [Recruiter demo screenshot](docs/screenshots/recruiter-demo.png)

## Occupation Explorer

Open **Browse occupation profiles** from Home. The offline catalog contains 2,691 profiles from O*NET 31.0, Canada's NOC, Australia's OSCA, and the existing three-role ESCO fixture. Search by job title, alias, or source code, then filter by region or occupation group. Open a profile to review its source, save it, compare up to three occupations, or carry it into Career Planning. **Custom occupation** builds a provisional profile from wording you provide. [Occupation profile screenshot](docs/screenshots/occupation-explorer.png)

The public occupation index is shipped with the app. See [occupation data and licenses](docs/OCCUPATION_DATA.md) for the exact rebuild command and table design. [Implementation progress](docs/IMPLEMENTATION_PROGRESS.md) records testing, measurements, and the remaining platform work.

## Occupation matcher and learning resources

- In **Try demo**, use **Demo occupation** to switch between Data Analyst, Sales Associate, and Graphic Designer. Each uses a fictional résumé and posting plus a practical exercise for the missing required skills. **Open occupation roadmap** takes you to that role's ESCO reference and learning steps.
- Compare any pasted posting from **Job Description Matcher**. Under **Review unfamiliar skill phrases**, copy a skill as written in the posting and confirm it. The requirement keeps the priority supported by the posting. The résumé is checked independently for evidence. Confirmations apply to the current posting in this browser session.
- Choose **Country of practice** and **Learning language** independently. The country is used to look up verified regulator links when a posting signals licensing. The verified signpost currently covers UK nursing and midwifery. The language filters linked resources. No course or practice project grants permission to practise.
- The curated learning catalog records each official link, provider, language, level, access terms and last-checked date. Free reading, software access, and graded activities can have different terms. The matcher and roadmap use local fixtures. The resources are checked manually and opening a provider page requires internet access.

This service uses the ESCO classification of the European Commission. The pinned English `v1.2.0` fixture stores original occupation and skill IDs, labels, and essential or optional relationships. SkillForge selects a subset and adds display names and keyword aliases. The Sales Associate demo maps to the ESCO **sales assistant** occupation. ESCO relationships describe a role reference. Employer-specific scoring uses the pasted posting. [ESCO Web Services API](https://esco.ec.europa.eu/en/use-esco/use-esco-services-api/esco-web-service-api) · [ESCO reuse terms](https://esco.ec.europa.eu/en/use-esco/download/privacy-statement)

The matching demo covers three ESCO occupations. The broader Occupation Explorer uses selected fields from multiple national classifications. Learning resource coverage is mainly English with one Spanish Power BI module. The matcher uses keyword evidence and English requirement headings. Unfamiliar phrases can be confirmed manually. Coverage is a résumé-text comparison and Preview Impact assumes a completed, documented work sample. The app does not translate postings, review credentials, resolve regional licensing rules, or refresh course links automatically.

## Review or build on a résumé

- Open **Resume Upload** to upload a text-based PDF, DOCX, or TXT file and review the extracted text.
- Open **Skills Analyzer** to check the evidence for detected skills and confirm uncertain matches.
- Open **Career Roadmap** to choose a target role, track tasks, and download a Markdown copy. Progress is kept in the current browser session. The export includes the plan and progress.

## Ask SkillForge

Open **Ask SkillForge** below Skills Analyzer or Job Description Matcher results. Use **What jobs fit me?** for a guided search or **Where should I study next?** for programme comparisons. Load either fictional example to try the complete flow. You can edit an individual answer after entering it.

Job links use preset role and country terms plus work-mode and experience filters. Enter custom terms directly on the provider’s site. The panel uses résumé skill mentions only if you opt in, and search links contain no résumé content. The study catalog covers two 2027–2029 Erasmus Mundus master’s programmes. Check the official sources for current fees, deadlines, and eligibility before making plans.

## Career workspace

1. Add experience, skills, and preferences in **Career Profile**. You can use a reviewed resume as a starting point or enter your examples manually.
2. Compare illustrative roles in **Career Planning**, or paste and track a posting in **Opportunities**. The comparison labels required, preferred, and unspecified skills and shows the evidence behind its assessment.
3. Save a goal in **Career Planning** and add milestones for a role, skill, or saved posting. Edit the estimated effort, order, status, and notes as you go. A skill milestone can open a matching lesson path in **Learning Hub**.
4. Use **Application Workspace** to review structure, draft from your own material, and practice interview answers. Keep projects and reflections in **Portfolio & Journal**.
5. Use **Your Data** to preview and download JSON, CSV, or a Markdown portfolio. Each editing page supports record deletion.

The localhost command above stores career records in `private_data/career.sqlite3`. Set `SKILLFORGE_DATA_DIR` before launch to use another folder. Career records can include résumé passages that you deliberately save in a profile or draft. **Your Data** shows the storage location and offers a confirmed reset. Reviewed uploads and matcher results stay in the active Streamlit session. **Remove resume data** clears the upload and the matcher copy. Learning Hub has its own browser storage, export, and reset controls.

Posting analysis, draft framing, and interview feedback use local rules. Career descriptions are illustrative. The app can surface wording it cannot classify, and comparisons cover the local skill catalog and skills supplied in the profile. For a future provider, adapt modules/career_evidence.py behind an explicit user action, load credentials from environment variables or Streamlit secrets, and keep provider use optional. Live job data, semantic assessment, and multi-account sync require separate integrations.

## Learning Hub

Open **Learning Hub** from Home or the sidebar. Try the SQL demo or search for a skill, save it, and create a learning path with your goal, starting level, weekly time, and preferred style. Plans, lesson notes, and progress are saved in this browser for the current app address.

Use **Learn inside SkillForge** for the six-lesson SQL curriculum, authored examples, and personalised practice templates. SQL includes three knowledge checks with explanations and retakes. Check history lives in this browser and records quiz results separately from lesson completion. Use **Verified external resources** to browse official provider material and see the listed access conditions. [SQL feedback screenshot](docs/screenshots/sql-knowledge-check.png)

The demo uses authored examples and local planning rules. Custom skills use a practice template and a trusted learning resource you choose. For a future AI-assisted version, the planner interface is in `modules/learning_assets/model.mjs` and the Streamlit data bridge is in `modules/learning_hub.py`. A backend can return the same course structure, keep credentials server-side, and replace browser storage when account sync is needed.

## Hosting a portfolio demo

For a hosted demo, set `SKILLFORGE_SESSION_ONLY=1`. Career records then use an in-memory SQLite database for each Streamlit session. The app also selects this mode when the server has no explicit loopback bind. They are available for download during that session. Use fictional examples for a public link. A hosted service for real personal records would also need authentication, access controls, and a defined retention policy.

For Streamlit Community Cloud, select `app.py` as the entry point and Python 3.13 in Advanced settings. Add `SKILLFORGE_SESSION_ONLY = "1"` in the deployment secrets settings. For a different host, set the same environment variable and bind the server to the address and port required by the host. Verify the host reaches the app and open **Your Data** to confirm it displays in-memory storage. [Streamlit deployment settings](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)

## Run the tests

```cmd
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -B -m pytest -q
```

The runtime and test manifests pin the direct dependencies. Pytest discovers tests under `tests/` and skips local `*_backup.py` files.

Keep local page backups in backups/pages so Streamlit only discovers active files during startup.

If Node.js is available, run `node --test tests/learning_model.test.mjs` to check the learning model. Node.js is only needed for that test command.
