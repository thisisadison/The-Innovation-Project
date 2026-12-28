# The Innovation Dashboard — Simple Presentation Script (5–6 Minutes)

*Spoken in simple, clear English for native Chinese editorial offices. Every section answers four questions: **What it is**, **What insights you get**, **How often it updates**, and **Tradeoffs**.*

---

### 1. Opening
*[Screen: Overview — point to the top-right **EN / 简体中文** switch]*

> Good morning everyone. Today I will show you our Innovation Dashboard.
>
> It brings all 15 Innovation journals—our flagship and sister journals—into one place, so every office can track citations, spot hot topics, and manage promotion without digging through spreadsheets.
>
> You can switch between **English and Chinese** anytime at the top right.

---

### 2. Portfolio & Overview
*[Click: **Overview** / **Journals** / **Collections**]*

> **What it is:** Our full catalog of published and planned papers across all 15 journals and Virtual Collections.
>
> **Insights:** You can see output by journal, article type, and collection—and see one consistent WeChat coverage number across the whole site, without blank Excel cells distorting the rate.
>
> **How often it updates:** Whenever someone uploads an updated Master Excel workbook, or edits a paper directly inside the dashboard.
>
> **Tradeoff:** Uploading a new Excel workbook replaces the whole catalog in the dashboard, so any edits made on the webpage would be overwritten. To prevent accidents, the upload window now shows a clear warning and asks you to tick a confirmation box first.

---

### 3. Impact & Reach
*[Click: **Impact & Reach**]*

> **What it is:** Citation performance and estimated Impact Factors pulled from **OpenAlex** (a free, open scholarly database).
>
> **Insights:**
> - **Estimated Impact Factor:** Tracks both the flagship and brand-new sister journals early, before Clarivate releases official numbers once a year.
> - **Real vs. Skewed Performance:** Because one mega-paper can pull averages way up, we always show the **median** and **uncited rate** alongside the average.
> - **Citation Spikes:** Shows which Innovation papers are suddenly getting cited in the last **14 days**.
>
> **How often it updates:** Automatically **once a day**, plus a manual **Refresh Live Data** button anytime.
>
> **Tradeoffs:**
> - Instead of paid Web of Science data, our Impact Factor uses OpenAlex's vetted peer-reviewed list (**CWTS Core**). Because that list includes more journals than Web of Science, our estimate runs **consistently higher** (by a steady band) than official Clarivate JCR. Think of it as an early directional tracker, not the official JCR score.
> - Citation Spikes use **14 days** instead of 7 days because publishers take several days to upload new reference lists—a 7-day list would just reflect who uploaded fastest that week.

---

### 4. Research Topics & CNS Benchmarks
*[Click: **Research Topics** → **Preprints**, **Global Science**, **Cell / Nature / Science**]*

> **What it is:** A three-speed radar to see what the world is researching right now, checked automatically against our 15 journals.
>
> 1. **Preprints (14–30 days):** Earliest ideas from arXiv, bioRxiv, medRxiv, and ChemRxiv—months before peer review finishes.
> 2. **Global Science (30 days to 12 months):** Broad peer-reviewed research across all fields worldwide.
> 3. **Cell / Nature / Science (3 months to 3 years):** Where the top three flagship journals are focusing.
>
> **Insights:** Every hot topic is labeled against our own papers: **Gap** (we have zero papers—great for commissioning a Review or Special Issue), **Early Coverage**, or **Strong Presence**.
>
> **How often it updates:** Automatically **every 24 hours** (staggered so it doesn't clash with citation sync), plus a manual **Sync CNS** button.
>
> **Tradeoffs:**
> - **Preprints are not peer-reviewed**, and arXiv makes up most of the combined list (leaning toward AI and physics)—so biology, medical, and chemistry editors should switch to the **single-server filter** (bioRxiv, medRxiv, ChemRxiv).
> - **Global Science starts at 30 days** (stopping 7 days before today) so irregular weekly publisher uploads don't create fake spikes.
> - **CNS starts at 3 months** because *Cell*, *Nature*, and *Science* publish too few papers per month for shorter trend percentages to mean anything.

---

### 5. Promotion: WeChat, Global Platforms & X (Twitter)
*[Click: **Promotion → WeChat**, **Platforms**, and **X (Twitter)**]*

> **What it is:** One view of how we promote papers across WeChat, international media/social platforms (Altmetric), and our **@The_InnovationJ** X account.
>
> **Insights:**
> - **WeChat:** Shows pending papers and recent 30-day papers still missing a WeChat date so nothing slips through the cracks.
> - **Platforms (Altmetric):** Shows which published papers are getting news, policy, and global social attention.
> - **X (Twitter):** Shows account reach and posting efficiency—for instance, posting **1–2 times a day** gets higher reach per post than flooding 3–5 times a day.
>
> **How often it updates:** WeChat comes from the Excel catalog; Altmetric updates via the **Live Data sync**; X updates whenever we **upload free CSV exports** from X Analytics.
>
> **Tradeoffs:**
> - **Why no hashtag or journal-by-journal rankings on X yet?** X's free CSV export cuts off long post text, slicing off links and hashtags. Rather than showing broken numbers, we left those cards out. If the team approves a small **X API credit (~$10–20)** later, X can auto-sync daily with full links and sister accounts.
> - Also, we intentionally **removed** an older "WeChat vs. Citations lift" chart, because editors mostly promote Research and Reviews on WeChat—so that chart measured editorial article picking, not whether WeChat itself caused citations.

---

### 6. Weekly Brief PDF & Editorial Integrity
*[Click: **Weekly Brief**, then briefly note **Editorial Integrity**]*

> **What it is:**
> - **Weekly Brief PDF:** A one-click Monday meeting summary combining 14-day citation spikes, 30-day global topic gaps, newest Cell/Nature/Science papers, and the full WeChat action queue.
> - **Editorial Integrity (on the office PC):** A manuscript checker for uploaded PDF/Word submissions.
>
> **Insights:** Saves hours preparing Monday editorial meetings, catches fake or broken references against Crossref/OpenAlex/`doi.org`, and flags unusual AI-like writing patterns.
>
> **How often it updates:** Generated **live on demand** whenever you click Export PDF or upload a manuscript.
>
> **Tradeoff:** Reference checking is factual (a DOI works or doesn't), while the AI text score is **advisory only**—even real human papers can trigger it, and many recent papers do, so the two checks never mix and it never auto-rejects any submission.

---

### 7. Closing
> To wrap up: this dashboard gives all 15 editorial offices **daily automatic updates**, **zero paid API subscription fees**, and **honest metrics**—wherever free data has a limit, we built a safeguard or left misleading charts out.
>
> Thank you—happy to take questions or click into any journal you want to see.
