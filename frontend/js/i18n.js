/* Bilingual EN / 简体中文 dictionary for The Innovation Editorial Analytics */

(() => {
  "use strict";

  const DICT = {
    en: {
      brandSub: "Editorial Analytics",
      navModules: "MODULES",
      pillarInnovation: "Portfolio",
      pillarInnovationSub: "Internal publishing portfolio across all 15 journals",
      pillarCitations: "Impact & Reach",
      pillarCitationsSub: "Verified OpenAlex citation counts, editorial impact drivers, and global co-authorship across our portfolio",
      pillarPromotion: "Promotion",
      pillarPromotionSub: "WeChat promotion coverage and actionable pending editorial queue",

      // Live Sync & Refresh Bar
      btnRefreshLive: "Refresh Live Data",
      btnRefreshingLive: "Syncing Live Data...",
      syncStatusChecking: "Checking citation data...",
      syncStatusSynced: (dt, pct) => `Citations synced ${dt} · ${pct}% matched`,
      syncStatusNever: "Citations not synced yet",
      syncStatusRunning: (done, total) => `Syncing OpenAlex... ${done} / ${total} DOIs`,
      syncStatusFailed: "Last sync failed — click to retry",
      syncProgressText: (done, total, matched) =>
        `Fetching live citations from OpenAlex (${done} / ${total} DOIs · ${matched} matched)...`,
      tipRefreshLive:
        "Fetches the latest live citation counts, yearly citation trajectories, and author affiliations for all DOIs from OpenAlex, then refreshes all analytics across the dashboard.",

      subtabOverview: "Overview",
      subtabJournals: "Journals",
      subtabCollections: "Themes & Collections",
      subtabCatalog: "Catalog",
      subtabCitOverview: "Scorecard",
      subtabCitDrivers: "Impact Drivers",
      subtabCitPapers: "Top Cited",
      subtabCitGeography: "Global Reach",
      subtabWechat: "WeChat Dissemination",

      filterFrom: "From",
      filterTo: "To",
      filterScope: "Scope",
      filterPlanned: "Planned",
      filterPlannedTitle: "Include upcoming planned issues (e.g. Dec-2026 planned)",
      filterReset: "Reset",
      btnUploadExcel: "↑ Upload Excel",
      btnExcelMenu: "Excel ▾",
      menuExportExcel: "↓ Export Master Excel (.xlsx)",
      menuExportExcelSub: "Download clean 16-sheet office workbook",
      menuUploadExcel: "↑ Upload Excel (.xlsx)",
      menuUploadExcelSub: "Import or restore from a master workbook",
      btnAddPaper: "+ Add Paper",
      thActions: "Actions",
      thQuickAction: "Quick Action",
      btnEdit: "Edit",
      btnQuickPromote: "✓ Promote",
      btnQuickPending: "Pending",
      btnQuickSave: "Save",
      editorTitleAdd: "Add Publication",
      editorTitleEdit: "Edit Publication",
      editorSubAdd: "Paste a DOI to auto-fill metadata, or batch-import an entire new issue.",
      editorSubEdit: "Update metadata, Virtual Collections, or WeChat promotion status directly in the database.",
      editorTabSingle: "Single Paper",
      editorTabBatch: "Batch Add Issue",
      edDoiLabel: "DOI / DOI URL (paste to auto-fill)",
      edDoiPlaceholder: "e.g. 10.1016/j.xinn.2026.100800 or https://doi.org/...",
      btnAutoFillDoi: "⚡ Auto-Fill from DOI",
      btnAutoFilling: "Looking up...",
      edVolume: "Volume",
      edIssue: "Issue",
      edPlannedLabel: "Planned upcoming issue",
      edTitleEn: "English Title *",
      edTitleEnPlaceholder: "Full article title in English",
      edTitleZh: "Chinese Title (中文标题)",
      edTitleZhPlaceholder: "Optional Chinese title or WeChat headline",
      edDisciplines: "Disciplines",
      edDisciplinesPlaceholder: "e.g. Life Science | Medicine",
      edSource: "Source Citation (optional)",
      edSourcePlaceholder: "e.g. The Innovation 7(1): 100800",
      edCollections: "Virtual Collections (I–XV)",
      edWechatStatus: "WeChat Status",
      edWechatDate: "WeChat Push Date",
      btnDeletePaper: "Delete Paper",
      btnSavePaper: "Save Publication",
      btnSaving: "Saving...",
      btnSaveBatch: "Save Papers to Catalog",
      btnSaveBatchCount: (n) => `Save ${n} New Papers`,
      batchDoiLabel: "Paste DOIs for this issue (one per line or pasted links)",
      batchDoiPlaceholder: "10.1016/j.xinn.2026.100801\n10.1016/j.xinn.2026.100802",
      btnBatchFetch: "⚡ Fetch Metadata for All DOIs",
      batchFetching: "Fetching metadata...",
      batchSummary: (total, found, dups) => `${total} DOIs parsed · ${found} auto-filled · ${dups} already in catalog`,
      autofillFoundOa: (cites) => `✓ Auto-filled from OpenAlex (${cites} live citations cached)`,
      autofillFoundCr: "✓ Auto-filled from Crossref",
      autofillNotFound: "DOI not found online yet — you can still enter details manually.",
      autofillDuplicate: (code, id) => `⚠ This DOI already exists in ${code} (#${id}).`,
      confirmDeletePaper: (title) => `Delete "${title}" from the catalog? This cannot be undone.`,
      batchSavedMsg: (created, skipped) => `Saved ${created} new papers to catalog${skipped ? ` (${skipped} duplicates skipped)` : ""}.`,
      tagDuplicate: "Duplicate",
      tagManual: "Manual",
      scopeAll: () => "All",
      scopeFlagship: "Flagship Only (XINN)",
      scopeSister: (n) => `Sister Journals Only (${n})`,
      scopeIndividualGroup: "Individual Journals",

      sidebarLoading: "Loading catalog...",
      sidebarNoWorkbook: "No workbook loaded",
      sidebarUploadHint: "Click Upload Excel to begin",
      sidebarPubs: (n) => `${n} Publications`,
      sidebarMeta: (j, c) => `${j} journals · ${c} collections`,
      sidebarCollecting: (d) => `Collecting date: ${d}`,

      // Overview KPIs & Charts
      kpiTotalPubs: "Total Publications",
      kpiIssuesSub: (iss, avg, planned) =>
        `${iss} issues · ${avg} avg/issue${planned ? ` · ${planned} planned` : ""}`,
      kpiActiveJournals: "Active Journals",
      kpiFlagshipSisterSub: (f, s) => `Flagship ${f} · Sisters ${s}`,
      kpiOriginalResearch: "Original Research",
      kpiOriginalResearchTag: "Article · Report · Letter",
      kpiResearchSub: (cnt, rev, op) => `${cnt} papers · Reviews ${rev} · Opinion ${op}`,
      kpiWechatCoverage: "WeChat Coverage",
      kpiMedLag: (d) => `Med ${d}d`,
      kpiWechatSub: (prom, pend) => `${prom} promoted · ${pend} pending`,
      kpiInterdisciplinary: "Interdisciplinary",
      kpiVcsTag: (n) => `${n} VCs`,
      kpiInterdiscSub: (cnt) => `${cnt} papers span 2+ Virtual Collections`,

      cardGrowthTitle: "Portfolio Growth: Flagship vs. Sister Journals",
      cardGrowthDesc: "Annual publication volume with YoY growth trajectory",
      cardExpansionTitle: "Journal Family Expansion",
      cardExpansionDesc: "Active journals & issues published per year (2020–2026)",
      axisPapers: "Papers",
      axisYoy: "YoY %",
      axisIssues: "Issues",
      axisJournals: "Journals",
      seriesFlagship: "Flagship (The Innovation)",
      seriesSisters: "Sister Journals (14)",
      seriesYoy: "YoY Growth %",
      seriesIssues: "Issues Published",
      seriesActiveJournals: "Active Journals",
      savePng: "Save PNG",

      // Journals tab
      cardScorecardTitle: "15-Journal Benchmark Scorecard",
      cardScorecardDesc: "Click any column header to sort; click a journal row to preview its papers in a side panel",
      drawerOpenCatalog: "Open in Catalog ↗",
      drawerSearchPlaceholder: "Filter papers in this journal...",
      drawerMeta: (yr, iss, avg) => `Launched ${yr || "—"} · ${iss} issues · ${avg} avg/issue`,
      optAllJournals: "All Journals (in Scope)",
      thJournal: "Journal",
      thLaunched: "Launched",
      thPapers: "Papers",
      thIssues: "Issues",
      thAvgIssue: "Papers / Issue",
      thResearchPct: "Research %",
      thReviewPct: "Review %",
      thOpinionPct: "Commentary %",
      thWechatPct: "WeChat %",
      thMultiVcPct: "Cross-Field %",
      thYoyPct: "YoY %",
      rowClickInspect: (name) => `Click to inspect ${name} publications`,

      cardLeftRankingTitle: "Journal KPI Ranking",
      cardLeftRankingDesc: "Compare all 15 journals side-by-side",
      cardLeftTrajTitle: "Annual Output Trajectories",
      cardLeftTrajDesc: "Multi-year growth curves across sister journals & flagship",
      segRanking: "Ranking",
      segTrajectories: "Trajectories",
      chkPlusFlagship: "+ Flagship",
      metricTotalPubs: "Total Publications",
      metricAvgIssue: "Avg Articles / Issue",
      metricResearchPct: "Original Research (%)",
      metricReviewPct: "Review & Synthesis (%)",
      metricOpinionPct: "Opinion (%)",
      metricWechatPct: "WeChat Coverage (%)",
      metricMultiVcPct: "Multi-VC Overlap (%)",
      axisPapersPerYear: "Papers / Year",
      flagshipStar: "The Innovation ★",

      cardRightMixTitle: "Editorial Mix by Journal",
      cardRightMixDesc: "Original Research (Article + Report + Letter) vs. Review, Opinion & News",
      cardRightCatsTitle: "Top Article Categories",
      cardRightCatsDesc: "Standardized publication formats across selected scope",
      segMixPct: "Mix %",
      segMixCount: "Mix Count",
      segCategories: "Categories",

      // Collections tab
      cardVcBarsTitle: "Virtual Collections (I–XV): Flagship vs. Sister Journals",
      cardVcBarsDesc: "Unique papers in each curated Virtual Collection",
      cardVcHeatmapTitle: "Journal × Virtual Collection Heatmap",
      cardVcHeatmapDesc: "Thematic focus of sister journals vs. multidisciplinary reach of the flagship",
      legendFlagship: "Flagship",
      legendSister: "Sister Journals",
      papersUnit: "papers",

      // WeChat tab
      wcKpiCoverageSub: "Published papers promoted on WeChat",
      wcKpiPromotedTitle: "Promoted Papers",
      wcKpiPromotedSub: "Articles with a recorded WeChat push date",
      wcKpiPendingOnlyTitle: "Pending Queue",
      wcKpiPendingOnlySub: "Marked 待推送 / 等待推送 / 定稿待推 in Excel",
      wcKpiMissingTitle: "Not Yet Promoted",
      wcKpiMissingSub: "Blank or NA in Excel WeChat column",
      cardWcJournalTitle: "WeChat Promotion Rate by Journal",
      cardWcJournalDesc: "Percentage of published articles promoted on WeChat per journal",
      cardWcCatTitle: "WeChat Promotion Rate by Article Category",
      cardWcCatDesc: "Which publication formats are promoted most frequently",
      cardWcQueueTitle: "Actionable Editorial Queue (Pending & Recent Unpromoted)",
      cardWcQueueDesc: "Papers marked 待推送 / 等待推送 / 定稿待推 or recently published without a WeChat date",
      segPendingQueue: "Pending Queue",
      segRecentUnpromoted: "Recent Unpromoted",
      axisRatePct: "Rate %",
      axisMedLagD: "Med Lag (d)",
      seriesCoveragePct: "Coverage %",
      seriesMedLag: "Median Lag (days)",
      tooltipCoverage: "Coverage",
      thVolIssue: "Vol / Issue",
      thIssueDate: "Issue Date",
      thCategory: "Category",
      thTitleBilingual: "Title / 中文标题",
      thStatus: "Status",
      emptyQueue: "No items in this queue for the current filter.",

      // Catalog & Hygiene
      segExplorer: "Publications Explorer",
      segHygiene: "Workbook Hygiene",
      searchPlaceholder: "Search English title, 中文标题, DOI, citation, or discipline...",
      optAllCategories: "All Categories",
      optAllVcs: "All Virtual Collections",
      optAllWechat: "All WeChat Status",
      optPromoted: "Promoted",
      optPending: "Pending (待推送)",
      optNotPromoted: "Not Promoted",
      btnExportCsv: "↓ Export CSV",
      explorerShowing: (shown, total) => `Showing ${shown} of ${total} matching publications`,
      pageInfo: (p, tp) => `Page ${p} of ${tp}`,
      btnPrev: "← Prev",
      btnNext: "Next →",
      thIssue: "Issue",
      thCollections: "Collections",
      thWechat: "WeChat",
      emptyPublications: "No publications match your search and filter criteria.",
      badgePlanned: "Planned",
      statusPromoted: "Promoted",
      statusPending: "Pending",
      statusNotPromoted: "Not promoted",

      dqKpiTotal: "Total Anomalies Caught",
      dqKpiAutoTag: "Auto-Normalized",
      dqKpiTotalSub: "Detected across all 16 sheets during Excel import",
      dqKpiErrors: "Errors",
      dqKpiErrorsTag: "Fix Priority",
      dqKpiErrorsSub: "Missing or unparseable DOIs",
      dqKpiWarnings: "Warnings",
      dqKpiWarningsTag: "Review",
      dqKpiWarningsSub: "Date typos, malformed DOIs, unusual WeChat cells",
      dqKpiInfo: "Info / Standardized",
      dqKpiInfoTag: "Cleaned",
      dqKpiInfoSub: "Category spelling & capitalization variants",
      cardDqTitle: "Workbook Hygiene Audit",
      cardDqDesc: "Anomalies auto-normalized during import — pinned to exact Excel sheet & row numbers for cleanup",
      optAllSeverities: "All Severities",
      optErrors: "Errors",
      optWarnings: "Warnings",
      optInfo: "Info / Standardized Typos",
      thSeverity: "Severity",
      thType: "Type",
      thExcelLoc: "Excel Location",
      thField: "Field",
      thRawValue: "Raw Value",
      thNormalized: "Normalized To",
      thNote: "Note",
      emptyQuality: "No issues in this severity bucket.",
      rowLabel: (r) => `Row ${r}`,

      // Upload modal
      modalTitle: "Upload Updated Master Workbook",
      modalSub: "Drop a newer .xlsx master catalog file to refresh all metrics immediately.",
      dropzoneTitle: "Click to choose an Excel .xlsx file or drag & drop here",
      dropzoneSub: "Expects the 16-sheet Innovation master workbook (Virtual Collection + journal sheets)",
      btnCancel: "Cancel",
      btnImport: "Import & Refresh Dashboard",
      btnImporting: "Importing workbook...",
      selectedFile: (name, mb) => `Selected: ${name} (${mb} MB)`,
      onlyXlsxErr: "Only .xlsx Excel workbooks are supported.",
      importOk: (pubs, journals, cols, dq) =>
        `Imported ${pubs} publications across ${journals} journals and ${cols} Virtual Collections (${dq} hygiene notes).`,

      // Hover tooltips (EN)
      tipTotalPubs: "Total unique articles parsed from the journal sheets within the selected year and scope filters. YoY compares the latest two years in range.",
      tipActiveJournals: "Count of journals with at least 1 publication in the current filter (1 flagship XINN + up to 14 sister journals).",
      tipOriginalResearch: "Percentage of Original Research papers (Article + Report + Letter) out of total publications.",
      tipWechatCoverage: "Percentage of papers with a WeChat promotion date recorded in Column H of Excel (excludes blank, NA, and pending cells).",
      tipInterdisciplinary: "Percentage of unique papers listed in 2 or more Virtual Collections (I–XV), measuring cross-disciplinary overlap.",
      tipDrawerPapers: "Total publications in this journal within the active year and planned-issue filters.",
      tipDrawerResearch: "Original Research share in this journal: (Article + Report + Letter) ÷ total papers.",
      tipDrawerReview: "Review & Synthesis share in this journal: (Review + Guideline + Roadmap + specialized reviews) ÷ total papers.",
      tipDrawerWechat: "WeChat promotion rate: papers with a WeChat push date in Column H ÷ total papers in this journal.",
      tipThAvgIssue: "Average number of published articles per issue (Total Papers ÷ Issues).",
      tipThResearch: "Share of Original Research (Article + Report + Letter).",
      tipThReview: "Share of Review & Synthesis (Review, Guideline, Roadmap, etc.).",
      tipThOpinion: "Share of Opinion & Commentary (Commentary, Perspective, Editorial, Out-of-the-Box, etc.).",
      tipThWechat: "Share of papers with a recorded WeChat push date in Excel.",
      tipThMedLag: "Median days from issue cover date to WeChat push date. Negative values mean promoted online before the issue date.",
      tipThMultiVc: "Share of this journal's papers belonging to 2 or more Virtual Collections.",
      tipThYoy: "Year-over-year publication growth between the latest two years in the current filter.",
      tipWcMedLag: "Median days between issue cover date and WeChat release date (negative = ahead-of-print promotion; excludes month-only dates).",
      tipWcWithin7: "Share of date-tracked WeChat pushes released before or within 7 days after the issue cover date.",
      tipWcPending: "Papers without a WeChat push date: counts blank/NA entries alongside pending editorial statuses (待推送/等待推送/定稿待推).",
      tipDqTotal: "Formatting issues automatically cleaned during import (non-destructive; original Excel file is never altered).",
      tipDqErrors: "Critical issues such as missing or unparseable DOIs that should be fixed first in the master Excel.",
      tipDqWarnings: "Date typos (e.g. Feb-27-205), malformed DOIs (trailing punctuation/spaces), or unusual WeChat entries.",
      tipDqInfo: "Minor category spelling or capitalization inconsistencies standardized automatically (e.g. Perspectives → Perspective).",

      // Spotify-inspired shell & Editorial Insights (EN)
      greetMorning: "Good morning, Editorial Team.",
      greetAfternoon: "Good afternoon, Editorial Team.",
      greetEvening: "Good evening, Editorial Team.",
      greetSubtitle: "Here's what's happening across The Innovation journal family.",
      promoSubtitle: "WeChat promotion coverage across journals, categories, and the pending editorial queue.",
      citOverviewSub: "Exact OpenAlex citation counts, annual accrual, and 15-journal scorecard (zero estimated Impact Factors).",
      citDriversSub: "Which article categories, Virtual Collections, and promotions earn the most citations.",
      citPapersSub: "Most cited papers across The Innovation journal family with clickable DOIs.",
      citGeoSub: "International co-authorship, global partner regions, and top contributing institutions.",

      // Citations & Impact (EN)
      citEmptyTitle: "Live citation data has not been synced yet",
      citEmptyDesc: "Pull live citation counts, yearly citation trajectories, and international co-author affiliations for all DOIs via OpenAlex.",
      btnSyncNow: "↻ Sync Live Citations",
      kpiTotalCites: "Total Citations",
      kpiIndexedTag: (pct) => `${pct}%`,
      kpiTotalCitesSub: (matched, total) => `${matched} of ${total} DOIs matched in OpenAlex`,
      kpiYtdCitesLabel: (yr) => `${yr} Citations`,
      kpiYtdCitesSub: (prevYr, prevVal) => `vs. ${prevVal} accrued in ${prevYr}`,
      kpiAvgCites: "Avg / Paper",
      kpiUncitedChip: (pct) => `${pct}% uncited`,
      kpiAvgCitesSub: (med, citedPct) => `Median ${med} · ${citedPct}% of >1yr papers cited`,
      kpiHighlyCited: "Breakout (50+)",
      kpiHighlyCited100Tag: (n) => `${n} ≥ 100`,
      kpiHighlyCitedSub: "Exact count of papers with 50+ OpenAlex citations",
      kpiIntlReach: "Intl. Reach",
      kpiNonCnTag: "Global",
      kpiIntlReachSub: (intl, aff) => `${intl} of ${aff} papers w/ global co-authors`,

      cardAnnualCitesTitle: "Annual OpenAlex Citations: Flagship vs. Sisters",
      cardAnnualCitesDesc: "Exact calendar-year citations accrued across matched DOIs (2020–2026 YTD)",
      cardCitJournalTitle: "Exact Citations by Journal",
      cardCitJournalDesc: "Direct OpenAlex citation totals per journal — toggle 2026 YTD vs. All-Time",
      segCitYtd: "2026 YTD",
      segCitTotal: "All-Time",
      cardCitScorecardTitle: "15-Journal Verified Citation Scorecard",
      cardCitScorecardDesc: "Exact OpenAlex citation counts per journal (click any column to sort; click a row to inspect papers)",
      thIndexedPapers: "Indexed",
      thTotalCites: "Total Citations",
      thYtdCitesCol: (yr) => `${yr} Citations`,
      thAvgCites: "Avg / Paper",
      thMedianCites: "Median",
      thHigh50: "50+ Cited",
      thUncitedPct: "Uncited (>1yr)",
      thIntlReachPct: "Intl. Reach %",
      badgeNewJournal: (yr) => `New (${yr})`,
      seriesAnnualCites: "Citations Received",
      axisCitations: "Citations",
      ytdSuffix: " YTD",

      cardDriverCatTitle: "Citations by Article Category",
      cardDriverCatDesc: "Which publication formats drive the strongest citation impact (categories with 5+ indexed papers)",
      cardDriverVcTitle: "Citations by Virtual Collection (I–XV)",
      cardDriverVcDesc: "Which research themes attract the highest citation impact across the portfolio",
      cardDriverWcTitle: "WeChat Promotion vs. Citation Impact (Same-Year Cohorts)",
      cardDriverWcDesc: (yr) => `Comparing papers published in the same year (2020–${yr}) so older papers do not skew newer cohorts`,
      segAverage: "Average",
      segMedian: "Median",
      seriesWcPromoted: "WeChat Promoted",
      seriesWcNotPromoted: "Not Promoted",
      wcLiftSummary: (pMed, nMed) => `Overall Median: ${pMed} promoted vs. ${nMed} non-promoted`,
      wcAvgSummary: (pAvg, nAvg) => `Overall Average: ${pAvg} promoted vs. ${nAvg} non-promoted`,

      citSearchPlaceholder: "Search title, 中文标题, DOI, or institution...",
      chkIntlOnly: "International Co-Authors Only",
      thTitleInst: "Title, 中文标题 & Institutions",
      thCountries: "Regions",
      thYtdCites: (yr) => `${yr} Cites`,
      citShowing: (shown, total) => `Showing ${shown} of ${total} indexed papers ranked by live citations`,
      emptyTopCited: "No indexed papers match your current search or filters.",

      kpiGeoIntl: "Intl. Co-Authorship",
      kpiGeoIntlSub: (intl, aff) => `${intl} of ${aff} papers with institution data`,
      kpiGeoMulti: "Multi-Country Papers",
      kpiGeoMultiSub: "Papers co-authored across 2+ countries or regions",
      kpiGeoCountries: "Countries & Regions",
      kpiGeoCountriesSub: "Global geographic footprint across indexed papers",
      kpiGeoInsts: "Contributing Institutions",
      kpiGeoInstsSub: "Distinct universities and research institutes",
      cardGeoJournalTitle: "International Co-Authorship by Journal",
      cardGeoJournalDesc: "Share of indexed papers with co-authors outside Mainland China (key metric for SCIE/Scopus indexing)",
      cardGeoCountriesTitle: "Top Contributing Countries & Regions",
      cardGeoCountriesDesc: "Leading global research hubs publishing in The Innovation family",
      segGlobalPartners: "Global Partners",
      segAllRegions: "All Regions",
      cardGeoInstTitle: "Top 15 Contributing Institutions",
      cardGeoInstDesc: "Most prolific universities & research institutes by published papers and average citations",

      // Citation Tooltips (EN)
      tipCitTotal:
        "Exact sum of OpenAlex citations across all matched DOIs in your current filter — every single paper is auditable in Top Cited.",
      tipCitYtd:
        "Exact count of new OpenAlex citations accrued during the current calendar year across your filtered catalog, compared against last full year.",
      tipCitAvg:
        "Exact mean & median OpenAlex citations across matched papers. Uncited (>1yr) counts mature papers (published last year or earlier) with 0 citations.",
      tipCitHighly:
        "Exact number of matched papers that have reached 50+ (and 100+ in the badge) OpenAlex citations.",
      tipCitIntl:
        "Exact share of affiliated papers with at least one co-author institution outside Mainland China (critical metric for Web of Science / Scopus indexing).",
      tipThIndexed: "Papers matched in OpenAlex out of total papers in the current filter.",
      tipThYtdCites: "Exact OpenAlex citations received during the current calendar year.",
      tipThAvgCites: "Exact arithmetic mean of OpenAlex citations across matched papers in this journal.",
      tipThMedianCites: "Exact median OpenAlex citations — unaffected by single mega-cited outlier papers.",
      tipThUncited: "Exact share of mature papers (published last year or earlier) with 0 citations; brand-new 2026 journals are labeled New (2026).",
      tipThIntlReach: "Exact share of affiliated papers including at least one non-Mainland-China institution.",
      quickSearchPlaceholder: "Search papers, DOIs, or Chinese titles... (Enter)",
      navSectionMain: "THE INNOVATION",
      navSectionCns: "CNS BENCHMARKS",
      navSectionPromo: "PROMOTION",
      pillarCnsH2h: "Head-to-Head",
      pillarCnsFrontiers: "Research Frontiers",
      pillarCnsPapers: "CNS Top Papers",
      cnsH2hSub: "100% exact full-census OpenAlex comparison of The Innovation Flagship vs. Cell, Nature & Science (peer-reviewed articles & reviews — zero sampling or estimated IFs).",
      cnsFrontiersSub: "Exact full-census topic counts for Cell, Nature & Science (2024–2026 vs. 2021–2023) compared against The Innovation coverage.",
      cnsPapersSub: "Exact highest-cited recent peer-reviewed papers in Cell, Nature & Science (2024–2026) with clickable DOIs.",

      cnsSyncChecking: "Checking CNS cache...",
      cnsSyncSynced: (dt, topics, papers) => `CNS synced ${dt} · ${topics} topics · ${papers} papers`,
      cnsSyncNever: "CNS benchmarks not synced yet",
      cnsSyncRunning: (step) => step || "Syncing CNS benchmarks...",
      cnsSyncFailed: "CNS sync failed — click to retry",
      btnRefreshCns: "Refresh CNS Data",
      btnRefreshingCns: "Syncing CNS...",
      tipRefreshCns: "Fetches isolated Cell, Nature, Science & Flagship peer-reviewed benchmark metrics, hot topics, and breakout papers via OpenAlex (~10s). Never modifies your internal catalog.",
      cnsEmptyTitle: "CNS benchmark data has not been synced yet",
      cnsEmptyDesc: "Fetch apples-to-apples peer-reviewed Cell, Nature, and Science metrics via OpenAlex (~10s). Completely separate from your internal catalog.",
      btnSyncCnsNow: "↻ Sync CNS Benchmarks",

      cnsFilterJournal: "Journal",
      cnsFilterField: "Field",
      cnsOptAllCns: "All CNS",
      cnsOptAllFields: "All Fields",
      cnsOptAllYears: "All Years",
      cnsChkWhitespace: "White-Space Targets Only",

      // CNS Head-to-Head Exact Census KPIs & charts (EN)
      kpiCnsCited50: (span) => `50+ Cited (${span})`,
      kpiCnsChip: (val) => `CNS ${val}%`,
      kpiCnsCited50Sub: (cnt, tot) => `${cnt} of ${tot} Flagship peer-reviewed papers`,
      kpiCnsCited100: (span) => `100+ Cited (${span})`,
      kpiCnsCited100Sub: (cnt, tot) => `${cnt} of ${tot} Flagship papers ≥100 citations`,
      kpiCnsCollab: "Multi-Country %",
      kpiCnsCollabChip: (cns) => `CNS ${cns}%`,
      kpiCnsCollabSub: "Exact share co-authored across 2+ countries",
      kpiCnsOa: "Open Access %",
      kpiCnsOaChip: (cns) => `CNS ${cns}%`,
      kpiCnsOaSub: "Exact share freely readable Open Access",

      cardCnsHighImpactTitle: "50+ Cited Paper Share by Cohort Year (Full Census)",
      cardCnsHighImpactDesc: "Exact % of all peer-reviewed papers (>15 refs) reaching 50+ OpenAlex citations — zero sampling",
      cardCnsHigh100Title: "100+ Cited Breakout Share by Cohort Year (Full Census)",
      cardCnsHigh100Desc: "Exact % of all peer-reviewed papers (>15 refs) reaching 100+ OpenAlex citations — zero sampling",
      segCns50: "50+ Cited %",
      segCns100: "100+ Cited %",
      cardCnsCollabTitle: "Multi-Country Collaboration Rate (%)",
      cardCnsCollabDesc: "Exact full-census share of peer-reviewed papers co-authored across 2+ countries",
      cardCnsVolTitle: "Annual Peer-Reviewed Volume (2020–2026)",
      cardCnsVolDesc: "Exact full-census count of peer-reviewed articles & reviews (>15 references) per year",
      segCnsCollab: "Multi-Country %",
      segCnsVolume: "Annual Volume",
      cardCnsScorecardTitle: "Flagship vs. Cell / Nature / Science Exact Census Scorecard",
      cardCnsScorecardDesc: "100% full-census OpenAlex peer-reviewed counts (>15 references) — zero sampling and zero estimated Impact Factors",
      thCnsVolYr: "Papers / Yr",
      thCnsTotalPr: "Total Papers",
      thCnsHigh50: (span) => `50+ Cited (${span})`,
      thCnsHigh100: (span) => `100+ Cited (${span})`,
      thCnsCollab: "Multi-Country %",
      thCnsOa: "OA %",
      thCnsHindex: "h-index",

      tipCnsVol: "Exact average annual peer-reviewed articles & reviews (>15 references) in the selected year range.",
      tipCnsHigh50: "Exact full-census % of all mature peer-reviewed papers in the selected range with ≥50 OpenAlex citations (excludes brand-new current-year papers).",
      tipCnsHigh100: "Exact full-census % of all mature peer-reviewed papers in the selected range with ≥100 OpenAlex citations.",
      tipCnsCollab: "Exact full-census % of peer-reviewed papers with authors from 2 or more countries.",
      tipCnsOa: "Exact full-census % of peer-reviewed papers freely accessible as Open Access.",
      tipCnsHindex: "Exact OpenAlex source h-index (h papers cited at least h times; note CNS journals have 50–150+ years of history vs. The Innovation's 2020 launch).",

      // CNS Frontiers (EN)
      kpiFrTotal: "CNS Hot Frontiers",
      kpiFrTotalSub: "Top peer-reviewed CNS topics (2024–2026)",
      kpiFrWhitespace: "White-Space Targets",
      kpiFrWhitespaceTag: "Commissioning",
      kpiFrWhitespaceSub: "High-volume CNS frontiers with 0–2 XINN papers",
      kpiFrFastest: "Fastest-Rising Topic",
      kpiFrFastestSub: "Largest 3-year volume surge in CNS (2024–26 vs 21–23)",
      kpiFrCovered: "XINN Active Coverage",
      kpiFrCoveredSub: "Share of top CNS frontiers where Flagship publishes",
      cardCnsTopicsTitle: "Top 15 CNS Research Frontiers (2024–2026)",
      cardCnsTopicsDesc: "Where Cell, Nature, and Science are publishing the most peer-reviewed papers right now",
      cardCnsRadarTitle: "Commissioning White-Space Radar",
      cardCnsRadarDesc: "CNS volume vs. 3-year growth % · Amber = high-demand frontiers with 0–2 Innovation papers",
      cardCnsTopicsTableTitle: "Research Frontiers & Commissioning Opportunities",
      cardCnsTopicsTableDesc: "Compare CNS 2024–2026 volume and momentum against The Innovation Flagship coverage",
      thTopic: "Research Topic",
      thCnsRecent: "CNS (2024–26)",
      thCnsGrowth: "Growth vs 21–23",
      thXinnCov: "The Innovation",
      thSignal: "Editorial Signal",
      sigHighOpportunity: "High Opportunity",
      sigOpportunity: "Opportunity",
      sigStrongPresence: "Strong Presence",
      sigActive: "Active",
      axisCnsRecent: "CNS Papers (2024–26)",
      axisGrowthPct: "3-Yr Growth %",
      legendWhiteSpace: "0–2 XINN Papers (White Space)",
      legendCovered: "3+ XINN Papers (Covered)",

      // CNS Top Papers (EN)
      cnsSearchPlaceholder: "Search CNS title, research topic, institution, or DOI...",
      thDate: "Date",
      thCnsPaperTitle: "Title, Frontier Topic & Institutions",
      cnsShowing: (shown, total) => `Showing ${shown} of ${total} top-cited recent CNS peer-reviewed papers (2024–2026)`,
      emptyCnsPapers: "No CNS papers match your search or filters.",
      collapseSidebar: "Collapse sidebar",
      notifHygieneTitle: "Workbook Hygiene alerts — click to inspect",
      insightsHeading: "Editorial Insights",
      insightsSubheading: "Live highlights curated from your active filter scope",
      insTopSisterTag: "TOP SISTER JOURNAL",
      insTopSisterTitle: (name) => name,
      insTopSisterDesc: (cnt, avg, pct) => `${cnt} papers (${avg}/issue) · ${pct} WeChat coverage`,
      insMomentumTag: "PORTFOLIO MOMENTUM",
      insMomentumTitle: (pct) => `Sisters Drive ${pct} of Output`,
      insMomentumDesc: (sis, flag) => `${sis} sister-journal papers vs. ${flag} in flagship The Innovation`,
      insTopVcTag: "LARGEST COLLECTION",
      insTopVcTitle: (name) => name,
      insTopVcDesc: (cnt, flag, sis) => `${cnt} papers (${flag} flagship · ${sis} sister journals)`,
      insAttentionTag: "EDITORIAL QUEUE",
      insAttentionTitle: (pend, missing) => `${pend} Pending WeChat`,
      insAttentionDesc: (missing) => `${missing} published papers currently have no WeChat date recorded`,
      insActionInspect: "Explore →",

      // Settings Drawer (EN)
      settingsBtnTip: "Settings (Theme & Language)",
      settingsTitle: "Settings",
      settingsSub: "Appearance, language, and workspace preferences",
      settingsAppearance: "Appearance",
      settingsAppearanceDesc: "Switch between White & Blue Light mode and Black & Blue Dark mode (all charts adapt automatically)",
      themeLight: "☀ Light",
      themeDark: "☾ Dark",
      themeSystem: "Auto",
      settingsLanguage: "Language & Translation",
      settingsLanguageDesc: "Curated editorial glossary + cached deterministic NMT for dynamic CNS topics & titles",
      settingsI18nLoading: "Checking translation cache...",
      settingsI18nStatus: (prov, cached) => `Engine: ${prov} · ${cached} dynamic strings cached in SQLite`,
      settingsLayout: "Workspace Layout",
      settingsLayoutDesc: "Keep the navigation panel collapsed to maximize chart width",
      settingsCompactSidebar: "Compact left sidebar",
    },

    zh: {
      brandSub: "期刊数据分析平台",
      navModules: "功能模块",
      pillarInnovation: "发文与刊群",
      pillarInnovationSub: "The Innovation 全系列 15 本期刊内部发文与学科对标",
      pillarCitations: "影响力与引文",
      pillarCitationsSub: "基于 OpenAlex 的本刊群确切引文统计、高被引表现与国际合著分析（无估算指标）",
      pillarPromotion: "宣传推广",
      pillarPromotionSub: "微信公众号推送覆盖率与待推送编辑队列",

      // Live Sync & Refresh Bar (ZH)
      btnRefreshLive: "刷新实时数据",
      btnRefreshingLive: "正在同步数据...",
      syncStatusChecking: "正在检查引文缓存...",
      syncStatusSynced: (dt, pct) => `引文同步于 ${dt} · 匹配率 ${pct}%`,
      syncStatusNever: "尚未同步实时引文",
      syncStatusRunning: (done, total) => `正在同步 OpenAlex... ${done} / ${total} 篇`,
      syncStatusFailed: "上次同步失败 — 点击重试",
      syncProgressText: (done, total, matched) =>
        `正在从 OpenAlex 拉取实时引文数据（${done} / ${total} 篇 DOI · 已匹配 ${matched} 篇）...`,
      tipRefreshLive:
        "从 OpenAlex 接口实时拉取全部 DOI 的最新被引频次、年度引用轨迹及作者国家/机构信息，并重新计算全站分析指标。",

      subtabOverview: "总览",
      subtabJournals: "期刊对比",
      subtabCollections: "虚拟专辑与主题",
      subtabCatalog: "文献目录",
      subtabCitOverview: "引文总览与评分表",
      subtabCitDrivers: "引用驱动因素",
      subtabCitPapers: "高被引论文榜",
      subtabCitGeography: "国际影响力",
      subtabWechat: "微信推送分析",

      filterFrom: "起始",
      filterTo: "截止",
      filterScope: "期刊范围",
      filterPlanned: "含计划刊期",
      filterPlannedTitle: "包含即将出版的计划刊期（如 Dec-2026 planned）",
      filterReset: "重置",
      btnUploadExcel: "↑ 上传 Excel",
      btnExcelMenu: "Excel ▾",
      menuExportExcel: "↓ 导出最新 Excel 总表 (.xlsx)",
      menuExportExcelSub: "一键生成规范化 16 表结构总表",
      menuUploadExcel: "↑ 上传 Excel 总表 (.xlsx)",
      menuUploadExcelSub: "导入或恢复历史总表备份",
      btnAddPaper: "+ 录入文献",
      thActions: "操作",
      thQuickAction: "快捷操作",
      btnEdit: "编辑",
      btnQuickPromote: "✓ 标记已推",
      btnQuickPending: "设待推",
      btnQuickSave: "保存",
      editorTitleAdd: "录入新文献",
      editorTitleEdit: "编辑文献信息",
      editorSubAdd: "粘贴 DOI 自动补全标题与刊期信息，或批量录入整期新文章。",
      editorSubEdit: "直接更新标题、虚拟专辑或微信推送状态，实时同步全站指标与导出总表。",
      editorTabSingle: "单篇录入",
      editorTabBatch: "整期批量录入",
      edDoiLabel: "DOI 或 DOI 链接（粘贴后可一键补全）",
      edDoiPlaceholder: "例如 10.1016/j.xinn.2026.100800 或 https://doi.org/...",
      btnAutoFillDoi: "⚡ DOI 自动补全",
      btnAutoFilling: "正在查询...",
      edVolume: "卷 (Volume)",
      edIssue: "期 (Issue)",
      edPlannedLabel: "计划刊期 (Planned)",
      edTitleEn: "英文标题 *",
      edTitleEnPlaceholder: "输入完整英文文章标题",
      edTitleZh: "中文标题",
      edTitleZhPlaceholder: "选填中文标题或微信推送标题",
      edDisciplines: "学科分类",
      edDisciplinesPlaceholder: "例如 生命科学 | 医学",
      edSource: "引用出处（选填）",
      edSourcePlaceholder: "例如 The Innovation 7(1): 100800",
      edCollections: "归属虚拟专辑 (I–XV)",
      edWechatStatus: "微信推送状态",
      edWechatDate: "微信推送日期",
      btnDeletePaper: "删除文献",
      btnSavePaper: "保存文献",
      btnSaving: "保存中...",
      btnSaveBatch: "批量保存到目录",
      btnSaveBatchCount: (n) => `保存 ${n} 篇新文献`,
      batchDoiLabel: "粘贴本期所有 DOI（每行一条或直接粘贴链接）",
      batchDoiPlaceholder: "10.1016/j.xinn.2026.100801\n10.1016/j.xinn.2026.100802",
      btnBatchFetch: "⚡ 批量拉取 DOI 元数据",
      batchFetching: "正在拉取元数据...",
      batchSummary: (total, found, dups) => `解析 ${total} 条 DOI · 自动补全 ${found} 条 · 已存在 ${dups} 条`,
      autofillFoundOa: (cites) => `✓ 已通过 OpenAlex 自动补全（实时被引 ${cites} 次）`,
      autofillFoundCr: "✓ 已通过 Crossref 自动补全",
      autofillNotFound: "暂未检索到在线元数据 — 可继续手动填写保存。",
      autofillDuplicate: (code, id) => `⚠ 该 DOI 已存在于 ${code}（编号 #${id}）。`,
      confirmDeletePaper: (title) => `确定删除文献「${title}」吗？此操作不可撤销。`,
      batchSavedMsg: (created, skipped) => `已成功录入 ${created} 篇新文献${skipped ? `（跳过 ${skipped} 篇重复）` : ""}。`,
      tagDuplicate: "已存在",
      tagManual: "手动填写",
      scopeAll: () => "全部",
      scopeFlagship: "仅主刊 (XINN)",
      scopeSister: (n) => `仅子刊 (${n} 本)`,
      scopeIndividualGroup: "单本期刊",

      sidebarLoading: "正在加载数据...",
      sidebarNoWorkbook: "尚未导入总表",
      sidebarUploadHint: "点击右上角上传 Excel 开始",
      sidebarPubs: (n) => `${n} 篇文献`,
      sidebarMeta: (j, c) => `${j} 本期刊 · ${c} 个虚拟专辑`,
      sidebarCollecting: (d) => `数据截止：${d}`,

      // Overview KPIs & Charts
      kpiTotalPubs: "总发文量",
      kpiIssuesSub: (iss, avg, planned) =>
        `共 ${iss} 期 · 刊均 ${avg} 篇/期${planned ? ` · 含 ${planned} 篇计划刊期` : ""}`,
      kpiActiveJournals: "在办期刊数",
      kpiFlagshipSisterSub: (f, s) => `主刊占比 ${f} · 子刊占比 ${s}`,
      kpiOriginalResearch: "原创研究占比",
      kpiOriginalResearchTag: "Article · Report · Letter",
      kpiResearchSub: (cnt, rev, op) => `${cnt} 篇 · 综述 ${rev} · 评论观点 ${op}`,
      kpiWechatCoverage: "微信推送覆盖率",
      kpiMedLag: (d) => `中位 ${d} 天`,
      kpiWechatSub: (prom, pend) => `已推 ${prom} 篇 · 待推 ${pend} 篇`,
      kpiInterdisciplinary: "跨学科交叉度",
      kpiVcsTag: (n) => `${n} 个专辑`,
      kpiInterdiscSub: (cnt) => `${cnt} 篇文献归属 2 个及以上虚拟专辑`,

      cardGrowthTitle: "刊群增长趋势：主刊 vs. 子刊",
      cardGrowthDesc: "年度发文量构成及刊群同比增长率变化",
      cardExpansionTitle: "刊群扩容历程",
      cardExpansionDesc: "2020–2026 年在办期刊数量与年度出版期数",
      axisPapers: "篇数",
      axisYoy: "同比 %",
      axisIssues: "期数",
      axisJournals: "期刊数",
      seriesFlagship: "主刊 (The Innovation)",
      seriesSisters: "子刊群 (14 本)",
      seriesYoy: "同比增长率 %",
      seriesIssues: "出版期数",
      seriesActiveJournals: "在办期刊数",
      savePng: "保存图片",

      // Journals tab
      cardScorecardTitle: "15 本期刊综合对标评分表",
      cardScorecardDesc: "点击表头可排序；点击任意期刊行可在右侧抽屉预览该刊文献（不离开当前页）",
      drawerOpenCatalog: "在目录中打开 ↗",
      drawerSearchPlaceholder: "筛选本刊文献标题、中文标题或 DOI...",
      drawerMeta: (yr, iss, avg) => `创刊 ${yr || "—"} · 共 ${iss} 期 · 期均 ${avg} 篇`,
      optAllJournals: "全部期刊（当前范围）",
      thJournal: "期刊名称",
      thLaunched: "创刊年份",
      thPapers: "总篇数",
      thIssues: "期数",
      thAvgIssue: "期均篇数",
      thResearchPct: "原创研究%",
      thReviewPct: "综述%",
      thOpinionPct: "评论观点%",
      thWechatPct: "微信推送%",
      thMultiVcPct: "跨学科%",
      thYoyPct: "同比%",
      rowClickInspect: (name) => `点击查看 ${name} 的全部文献`,

      cardLeftRankingTitle: "期刊指标排行",
      cardLeftRankingDesc: "横向对比 15 本期刊核心指标",
      cardLeftTrajTitle: "各刊年度发文轨迹",
      cardLeftTrajDesc: "对比子刊与主刊的多年发文增长曲线",
      segRanking: "指标排行",
      segTrajectories: "年度轨迹",
      chkPlusFlagship: "含主刊",
      metricTotalPubs: "总发文量",
      metricAvgIssue: "期均篇数",
      metricResearchPct: "原创研究占比 (%)",
      metricReviewPct: "综述与指南占比 (%)",
      metricOpinionPct: "评论观点占比 (%)",
      metricWechatPct: "微信推送覆盖率 (%)",
      metricMultiVcPct: "跨虚拟专辑占比 (%)",
      axisPapersPerYear: "篇 / 年",
      flagshipStar: "The Innovation (主刊) ★",

      cardRightMixTitle: "各刊栏目内容结构",
      cardRightMixDesc: "原创研究 (Article/Report/Letter)、综述、评论观点与新闻专栏占比",
      cardRightCatsTitle: "主要栏目分布 (Top 12)",
      cardRightCatsDesc: "当前筛选范围内各标准化文章类型篇数",
      segMixPct: "结构占比%",
      segMixCount: "原始篇数",
      segCategories: "细分栏目",

      // Collections tab
      cardVcBarsTitle: "虚拟专辑 (I–XV)：主刊 vs. 子刊分布",
      cardVcBarsDesc: "15 个官方虚拟专辑的去重收录篇数",
      cardVcHeatmapTitle: "期刊 × 虚拟专辑 交叉热力图",
      cardVcHeatmapDesc: "直观展示各子刊学科聚焦度与主刊跨学科覆盖广度",
      legendFlagship: "主刊",
      legendSister: "子刊",
      papersUnit: "篇",

      // WeChat tab
      wcKpiCoverageSub: "已记录微信推送的文献占总发文量比例",
      wcKpiPromotedTitle: "已推送篇数",
      wcKpiPromotedSub: "Excel 总表中已记录推送日期的文献",
      wcKpiPendingOnlyTitle: "待推送队列",
      wcKpiPendingOnlySub: "标记为待推送 / 等待推送 / 定稿待推的稿件",
      wcKpiMissingTitle: "尚未推送 / 未记录",
      wcKpiMissingSub: "Excel 微信列为空白或 NA 的文献",
      cardWcJournalTitle: "各期刊微信推送覆盖率",
      cardWcJournalDesc: "横向对比 15 本期刊已推送文献占比 (%)",
      cardWcCatTitle: "各栏目微信推送覆盖率",
      cardWcCatDesc: "不同文章类型的微信公众号推广比例",
      cardWcQueueTitle: "待跟进推送队列（待推送 & 近期未推）",
      cardWcQueueDesc: "标记为待推送/等待推送/定稿待推，或近期已出版但未填推送日期的稿件",
      segPendingQueue: "待推送队列",
      segRecentUnpromoted: "近期未推",
      axisRatePct: "覆盖率 %",
      axisMedLagD: "中位时差 (天)",
      seriesCoveragePct: "推送覆盖率 %",
      seriesMedLag: "中位时差 (天)",
      tooltipCoverage: "推送覆盖率",
      thVolIssue: "卷 / 期",
      thIssueDate: "刊期日期",
      thCategory: "栏目",
      thTitleBilingual: "英文标题 / 中文标题",
      thStatus: "推送状态",
      emptyQueue: "当前筛选条件下该队列暂无稿件。",

      // Catalog & Hygiene
      segExplorer: "文献检索",
      segHygiene: "总表质检",
      searchPlaceholder: "搜索英文标题、中文标题、DOI、引用信息或学科...",
      optAllCategories: "全部栏目",
      optAllVcs: "全部虚拟专辑",
      optAllWechat: "全部微信状态",
      optPromoted: "已推送",
      optPending: "待推送",
      optNotPromoted: "未推送 / 缺失",
      btnExportCsv: "↓ 导出 CSV",
      explorerShowing: (shown, total) => `当前显示 ${shown} 条，共匹配 ${total} 篇文献`,
      pageInfo: (p, tp) => `第 ${p} / ${tp} 页`,
      btnPrev: "← 上一页",
      btnNext: "下一页 →",
      thIssue: "刊期",
      thCollections: "虚拟专辑",
      thWechat: "微信推送",
      emptyPublications: "未找到符合当前搜索与筛选条件的文献。",
      badgePlanned: "计划刊期",
      statusPromoted: "已推送",
      statusPending: "待推送",
      statusNotPromoted: "未推送",

      dqKpiTotal: "自动检出异常总数",
      dqKpiAutoTag: "已自动规范化",
      dqKpiTotalSub: "导入 16 张工作表时自动识别并修正的格式问题",
      dqKpiErrors: "严重错误",
      dqKpiErrorsTag: "优先修复",
      dqKpiErrorsSub: "缺失或无法解析的 DOI",
      dqKpiWarnings: "格式警告",
      dqKpiWarningsTag: "建议核对",
      dqKpiWarningsSub: "日期拼写错误、异常 DOI、异常微信单元格",
      dqKpiInfo: "拼写统一",
      dqKpiInfoTag: "已规范",
      dqKpiInfoSub: "栏目名称大小写及拼写变体统一",
      cardDqTitle: "Excel 总表数据质量体检",
      cardDqDesc: "已自动定位到具体工作表和行号，方便编辑回总表修正",
      optAllSeverities: "全部级别",
      optErrors: "错误 (Error)",
      optWarnings: "警告 (Warning)",
      optInfo: "提示 / 拼写统一",
      thSeverity: "级别",
      thType: "问题类型",
      thExcelLoc: "Excel 位置",
      thField: "字段",
      thRawValue: "原始值",
      thNormalized: "规范化结果",
      thNote: "说明",
      emptyQuality: "该级别下暂无异常记录。",
      rowLabel: (r) => `第 ${r} 行`,

      // Upload modal
      modalTitle: "上传最新版 Excel 总表",
      modalSub: "拖入最新的 .xlsx 总目录工作簿，仪表盘数据将立即自动更新。",
      dropzoneTitle: "点击选择 Excel (.xlsx) 文件，或直接拖拽到此处",
      dropzoneSub: "支持标准 16 表结构（Virtual Collection + 15 本期刊分表）",
      btnCancel: "取消",
      btnImport: "导入并刷新仪表盘",
      btnImporting: "正在解析并导入...",
      selectedFile: (name, mb) => `已选择：${name} (${mb} MB)`,
      onlyXlsxErr: "仅支持上传 .xlsx 格式的 Excel 工作簿。",
      importOk: (pubs, journals, cols, dq) =>
        `导入成功：共 ${pubs} 篇文献、${journals} 本期刊、${cols} 个虚拟专辑（检出 ${dq} 处格式提示）。`,

      // Hover tooltips (简体中文)
      tipTotalPubs: "当前年份与期刊筛选范围内，各期刊工作表去重后的总发文量；同比（YoY）对比所选范围中最近两年。",
      tipActiveJournals: "当前筛选条件下至少有 1 篇发文的期刊数量（1 本主刊 XINN + 最多 14 本子刊）。",
      tipOriginalResearch: "原创研究文献（Article + Report + Letter）占总发文量的比例。",
      tipWechatCoverage: "Excel 总表 WeChat 列已填写微信推送日期的文献占比（不含空白、NA 及待推送稿件）。",
      tipInterdisciplinary: "同时被收录进 2 个及以上虚拟专辑（I–XV）的去重文献占比，反映刊群跨学科交叉程度。",
      tipDrawerPapers: "当前年份与计划刊期筛选下，该期刊的总发文篇数。",
      tipDrawerResearch: "该刊原创研究占比：（Article + Report + Letter）÷ 该刊总篇数。",
      tipDrawerReview: "该刊综述与指南占比：（Review、Guideline、Roadmap 等综述类）÷ 该刊总篇数。",
      tipDrawerWechat: "该刊微信推送覆盖率：Excel 中已记录微信推送日期的篇数 ÷ 该刊总篇数（其余为空白、NA 或待推送）。",
      tipThAvgIssue: "每期平均发文量（总篇数 ÷ 出版期数）。",
      tipThResearch: "原创研究占比（Article + Report + Letter）。",
      tipThReview: "综述与指南类文章占比（Review、Guideline、Roadmap 等）。",
      tipThOpinion: "评论与观点类文章占比（Commentary、Perspective、Editorial、Out-of-the-Box 等）。",
      tipThWechat: "Excel 中已填写微信推送日期的文献占比。",
      tipThMedLag: "微信推送日期减去刊期封面日期的中位天数；负值表示在刊期正式出版前即已在线预推。",
      tipThMultiVc: "该刊归属 2 个及以上虚拟专辑的跨学科文献占比。",
      tipThYoy: "当前筛选年份范围内最近两年的发文量同比增长率。",
      tipWcMedLag: "微信推送日减去刊期封面日的中位天数（负值 = 提前预推；仅填年月的条目不计入天数差）。",
      tipWcWithin7: "在有精确推送日期的稿件中，于刊期前预推或出版 7 天内完成推送的比例。",
      tipWcPending: "尚未填写推送日期的稿件：包含空白/NA 条目以及标记为“待推送/等待推送/定稿待推”的稿件。",
      tipDqTotal: "导入 Excel 时自动识别并规范化的格式异常总数（不修改您的原始 Excel 文件）。",
      tipDqErrors: "需优先回总表修正的严重问题，如缺失或无法识别的 DOI。",
      tipDqWarnings: "日期拼写错误（如 Feb-27-205）、DOI 多余符号/空格，或微信列填写异常日期/标题。",
      tipDqInfo: "栏目名称大小写或拼写变体（如 Perspectives → Perspective），系统已自动统一归类。",

      // Spotify-inspired shell & Editorial Insights (简体中文)
      greetMorning: "上午好，编辑部团队。",
      greetAfternoon: "下午好，编辑部团队。",
      greetEvening: "晚上好，编辑部团队。",
      greetSubtitle: "以下是 The Innovation 刊群最新发文趋势与核心指标。",
      promoSubtitle: "各期刊、各栏目微信公众号推送覆盖率与待推送稿件队列一览。",
      citOverviewSub: "基于 OpenAlex 确切匹配文献的累计被引、年度新增引用与 15 本期刊评分表（不含估算影响因子）。",
      citDriversSub: "解析不同文章栏目、虚拟专辑及微信推送对论文被引频次的带动效果。",
      citPapersSub: "全刊群高被引论文排行榜，支持按标题、机构、栏目与国际合作检索。",
      citGeoSub: "国际合著率、主要海外合作国家/地区及高产投稿机构分布。",

      // Citations & Impact (ZH)
      citEmptyTitle: "尚未同步实时引文数据",
      citEmptyDesc: "一键通过 OpenAlex 接口拉取全部 DOI 的最新被引频次、年度引用轨迹及作者机构/国家信息。",
      btnSyncNow: "↻ 立即同步引文数据",
      kpiTotalCites: "累计总被引",
      kpiIndexedTag: (pct) => `${pct}%`,
      kpiTotalCitesSub: (matched, total) => `OpenAlex 已精确匹配 ${matched} / ${total} 篇`,
      kpiYtdCitesLabel: (yr) => `${yr} 年度新增被引`,
      kpiYtdCitesSub: (prevYr, prevVal) => `对比 ${prevYr} 全年 ${prevVal} 次`,
      kpiAvgCites: "篇均被引",
      kpiUncitedChip: (pct) => `零引 ${pct}%`,
      kpiAvgCitesSub: (med, citedPct) => `中位数 ${med} · 满1年文献 ${citedPct}% 已获引`,
      kpiHighlyCited: "高被引 (50+)",
      kpiHighlyCited100Tag: (n) => `${n} 篇百引`,
      kpiHighlyCitedSub: "OpenAlex 确切被引 ≥50 次的论文数",
      kpiIntlReach: "国际合作占比",
      kpiNonCnTag: "海外合作",
      kpiIntlReachSub: (intl, aff) => `${intl} / ${aff} 篇含中国大陆以外合作机构`,

      cardAnnualCitesTitle: "年度新增 OpenAlex 被引：主刊 vs. 子刊",
      cardAnnualCitesDesc: "当前筛选范围内匹配文献在各自然年获得的精确引用总数",
      cardCitJournalTitle: "各期刊确切被引对比",
      cardCitJournalDesc: "基于 OpenAlex 确切引用计数 — 可切换当年新增与累计总被引",
      segCitYtd: "2026 新增",
      segCitTotal: "累计总被引",
      cardCitScorecardTitle: "15 本期刊确切引文评分表",
      cardCitScorecardDesc: "全部为 OpenAlex 确切计数（点击表头排序；点击期刊行可在侧栏预览文献）",
      thIndexedPapers: "已匹配",
      thTotalCites: "总被引",
      thYtdCitesCol: (yr) => `${yr} 新增`,
      thAvgCites: "篇均被引",
      thMedianCites: "中位数",
      thHigh50: "50+高引",
      thUncitedPct: "零被引 (>1年)",
      thIntlReachPct: "国际占比%",
      badgeNewJournal: (yr) => `${yr} 新刊`,
      seriesAnnualCites: "年度新增被引",
      axisCitations: "被引频次",
      ytdSuffix: " 至今",

      cardDriverCatTitle: "各文章栏目被引表现",
      cardDriverCatDesc: "对比不同文章类型的学术影响力（仅展示匹配 ≥ 5 篇的栏目）",
      cardDriverVcTitle: "各虚拟专辑 (I–XV) 被引表现",
      cardDriverVcDesc: "识别高影响力交叉学科方向，辅助选题与组稿规划",
      cardDriverWcTitle: "微信推送 vs. 论文被引对比（同年份队列）",
      cardDriverWcDesc: (yr) => `按发表年份分组对比（2020–${yr}），避免早期高龄文献拉高均值`,
      segAverage: "均值",
      segMedian: "中位数",
      seriesWcPromoted: "已微信推送",
      seriesWcNotPromoted: "未微信推送",
      wcLiftSummary: (pMed, nMed) => `总体中位被引：已推送 ${pMed} 次 vs. 未推送 ${nMed} 次`,
      wcAvgSummary: (pAvg, nAvg) => `总体篇均被引：已推送 ${pAvg} 次 vs. 未推送 ${nAvg} 次`,

      citSearchPlaceholder: "搜索英文标题、中文标题、DOI 或作者机构...",
      chkIntlOnly: "仅看国际合著论文",
      thTitleInst: "英文标题、中文标题与主要机构",
      thCountries: "国家/地区",
      thYtdCites: (yr) => `${yr} 新增引用`,
      citShowing: (shown, total) => `当前显示 ${shown} 篇，共 ${total} 篇已匹配文献（按实时被引降序）`,
      emptyTopCited: "当前筛选或搜索条件下暂无匹配的已收录文献。",

      kpiGeoIntl: "国际合著率",
      kpiGeoIntlSub: (intl, aff) => `${intl} / ${aff} 篇含机构归属文献`,
      kpiGeoMulti: "跨国/跨地区合著",
      kpiGeoMultiSub: "由 2 个及以上国家/地区作者共同发表的文献",
      kpiGeoCountries: "覆盖国家/地区数",
      kpiGeoCountriesSub: "已匹配文献覆盖的全球地理广度",
      kpiGeoInsts: "参与科研机构数",
      kpiGeoInstsSub: "发表论文的去重高校及科研院所总数",
      cardGeoJournalTitle: "各期刊国际合著率对比",
      cardGeoJournalDesc: "含中国大陆以外机构作者的文献占比（SCIE / Scopus 收录评估核心指标）",
      cardGeoCountriesTitle: "主要发文国家与地区排行",
      cardGeoCountriesDesc: "The Innovation 刊群全球主要合作科研区域分布",
      segGlobalPartners: "海外合作地区",
      segAllRegions: "全部国家/地区",
      cardGeoInstTitle: "Top 15 高产发文机构",
      cardGeoInstDesc: "按发表篇数排序的核心高校与科研院所（悬停可查看篇均被引）",

      // Citation Tooltips (ZH)
      tipCitTotal:
        "当前筛选范围内所有 OpenAlex 匹配文献的精确被引总数，每篇均可在高被引论文榜中逐篇核验。",
      tipCitYtd:
        "本自然年迄今为止，当前筛选范围内文献在 OpenAlex 中新增的精确被引次数，并与去年全年直接对照。",
      tipCitAvg:
        "匹配文献的精确篇均与中位被引；零被引率仅统计满 1 年的成熟文献，不对今年新发文章计入零引。",
      tipCitHighly:
        "OpenAlex 精确被引频次达到 50 次及以上（标签为 100 次及以上）的论文篇数。",
      tipCitIntl:
        "含作者机构信息的匹配文献中，至少包含 1 个中国大陆以外合作机构的精确占比（SCIE / Scopus 收录核心指标）。",
      tipThIndexed: "该刊在 OpenAlex 中成功匹配的文献数 / 当前筛选范围内的总文献数。",
      tipThYtdCites: "该刊在本自然年迄今新增的精确 OpenAlex 被引次数。",
      tipThAvgCites: "该刊已匹配文献的精确算术平均被引次数。",
      tipThMedianCites: "该刊已匹配文献的精确中位被引次数，不受单篇超高被引论文拉高影响。",
      tipThUncited: "出版满 1 年以上的成熟文献中目前被引为 0 的精确比例；今年新创刊标记为新刊。",
      tipThIntlReach: "含机构信息的文献中，包含至少 1 个中国大陆以外合作机构的精确比例。",
      quickSearchPlaceholder: "快速检索英文/中文标题或 DOI...（回车跳转）",
      navSectionMain: "THE INNOVATION 刊群",
      navSectionCns: "CNS 行业对标",
      navSectionPromo: "宣传推广",
      pillarCnsH2h: "核心指标对标",
      pillarCnsFrontiers: "前沿热点雷达",
      pillarCnsPapers: "CNS 高被引雷达",
      cnsH2hSub: "100% 全量 OpenAlex 同行评审论文统计（参考文献 >15 篇），无抽样误差、无估算影响因子。",
      cnsFrontiersSub: "基于全量 OpenAlex 主题计数，对比 2024–2026 CNS 热点与 The Innovation 主刊覆盖度。",
      cnsPapersSub: "2024–2026 年 Cell / Nature / Science 精确高被引同行评审论文榜，支持逐篇 DOI 核验。",

      cnsSyncChecking: "正在检查 CNS 缓存...",
      cnsSyncSynced: (dt, topics, papers) => `CNS 同步于 ${dt} · ${topics} 热点 · ${papers} 篇代表作`,
      cnsSyncNever: "尚未同步 CNS 对标数据",
      cnsSyncRunning: (step) => step || "正在同步 CNS 对标数据...",
      cnsSyncFailed: "CNS 同步失败 — 点击重试",
      btnRefreshCns: "刷新 CNS 数据",
      btnRefreshingCns: "正在同步 CNS...",
      tipRefreshCns: "独立通过 OpenAlex 聚合接口拉取 Cell / Nature / Science 与主刊同口径对标指标、前沿主题及高被引代表作（约 10 秒），不影响内部文献库与 Excel 导出。",
      cnsEmptyTitle: "尚未同步 CNS 对标数据",
      cnsEmptyDesc: "一键通过 OpenAlex 拉取 Cell / Nature / Science 同口径同行评审指标与前沿热点（约 10 秒），与内部文献目录完全隔离。",
      btnSyncCnsNow: "↻ 立即同步 CNS 对标",

      cnsFilterJournal: "对标期刊",
      cnsFilterField: "学科领域",
      cnsOptAllCns: "全部 CNS",
      cnsOptAllFields: "全部领域",
      cnsOptAllYears: "全部年份",
      cnsChkWhitespace: "仅看约稿空白热点",

      // CNS Head-to-Head Exact Census KPIs & charts (ZH)
      kpiCnsCited50: (span) => `50+高引占比 (${span})`,
      kpiCnsChip: (val) => `CNS ${val}%`,
      kpiCnsCited50Sub: (cnt, tot) => `主刊成熟同行评审论文 ${cnt} / ${tot} 篇`,
      kpiCnsCited100: (span) => `100+高引占比 (${span})`,
      kpiCnsCited100Sub: (cnt, tot) => `主刊被引 ≥100 次论文 ${cnt} / ${tot} 篇`,
      kpiCnsCollab: "跨国合著率",
      kpiCnsCollabChip: (cns) => `CNS ${cns}%`,
      kpiCnsCollabSub: "含 2 个及以上国家作者的确切全量占比",
      kpiCnsOa: "开放获取比例 (OA)",
      kpiCnsOaChip: (cns) => `CNS ${cns}%`,
      kpiCnsOaSub: "同行评审论文免费开放获取确切占比",

      cardCnsHighImpactTitle: "各年份 50+ 高被引论文占比（全量）",
      cardCnsHighImpactDesc: "所有同行评审论文（参考文献 >15 篇）达到 ≥50 次 OpenAlex 被引的确切比例，无抽样",
      cardCnsHigh100Title: "各年份 100+ 突破论文占比（全量）",
      cardCnsHigh100Desc: "所有同行评审论文（参考文献 >15 篇）达到 ≥100 次 OpenAlex 被引的确切比例，无抽样",
      segCns50: "50+ 高引%",
      segCns100: "100+ 高引%",
      cardCnsCollabTitle: "跨国合著率走势 (%)",
      cardCnsCollabDesc: "2 个及以上国家作者合著的确切全量占比（中美英期刊中性国际化指标）",
      cardCnsVolTitle: "年度同行评审发文规模 (2020–2026)",
      cardCnsVolDesc: "各刊年度同行评审研究论文与综述确切全量篇数（参考文献 >15 篇）",
      segCnsCollab: "跨国合著%",
      segCnsVolume: "年度发文量",
      cardCnsScorecardTitle: "主刊 vs. Cell / Nature / Science 全量对标评分表",
      cardCnsScorecardDesc: "100% 全量 OpenAlex 同行评审论文计数 — 零抽样、零估算影响因子",
      thCnsVolYr: "年均篇数",
      thCnsTotalPr: "区间总篇数",
      thCnsHigh50: (span) => `50+高引 (${span})`,
      thCnsHigh100: (span) => `100+高引 (${span})`,
      thCnsCollab: "跨国合著%",
      thCnsOa: "开放获取%",
      thCnsHindex: "OpenAlex h指数",

      tipCnsVol: "所选年份范围内该刊年均发表的同行评审研究/综述确切篇数（参考文献 >15 篇）。",
      tipCnsHigh50: "所选成熟年份全量同行评审论文中，OpenAlex 精确被引 ≥50 次的占比（不含今年刚发表的新文章）。",
      tipCnsHigh100: "所选成熟年份全量同行评审论文中，OpenAlex 精确被引 ≥100 次的占比。",
      tipCnsCollab: "全量同行评审论文中包含 2 个及以上国家作者机构的确切比例。",
      tipCnsOa: "全量同行评审论文中属于开放获取 (Open Access) 的确切比例。",
      tipCnsHindex: "OpenAlex 期刊确切 h 指数（注意 CNS 创刊历史达 50–150 年以上，而 The Innovation 创刊于 2020 年）。",

      // CNS Frontiers (ZH)
      kpiFrTotal: "CNS 前沿热点",
      kpiFrTotalSub: "2024–2026 CNS 最活跃同行评审研究主题",
      kpiFrWhitespace: "高潜力约稿空白",
      kpiFrWhitespaceTag: "约稿雷达",
      kpiFrWhitespaceSub: "CNS 密集发文但主刊仅 0–2 篇的前沿方向",
      kpiFrFastest: "增速最快前沿",
      kpiFrFastestSub: "较 2021–2023 发文增幅最大的 CNS 热点",
      kpiFrCovered: "主刊已布局热点",
      kpiFrCoveredSub: "主刊已切入发文的 CNS 头部主题数量",
      cardCnsTopicsTitle: "Top 15 CNS 前沿热点主题 (2024–2026)",
      cardCnsTopicsDesc: "Cell、Nature、Science 近期发文最集中的核心研究方向",
      cardCnsRadarTitle: "约稿空白机会雷达图",
      cardCnsRadarDesc: "横轴为 CNS 发文量，纵轴为 3 年增速 · 琥珀色气泡表示本刊覆盖薄弱（0–2 篇）的高需求方向",
      cardCnsTopicsTableTitle: "前沿研究主题与约稿机会清单",
      cardCnsTopicsTableDesc: "对比 CNS 近 3 年发文量与增速 vs. The Innovation 主刊布局情况",
      thTopic: "前沿研究主题",
      thCnsRecent: "CNS (2024–26)",
      thCnsGrowth: "较 21–23 增速",
      thXinnCov: "The Innovation",
      thSignal: "约稿信号",
      sigHighOpportunity: "重点约稿机会",
      sigOpportunity: "潜在机会",
      sigStrongPresence: "优势已布局",
      sigActive: "已跟进",
      axisCnsRecent: "CNS 发文篇数 (2024–26)",
      axisGrowthPct: "3 年增速 %",
      legendWhiteSpace: "主刊 0–2 篇（约稿空白）",
      legendCovered: "主刊 3+ 篇（已布局）",

      // CNS Top Papers (ZH)
      cnsSearchPlaceholder: "搜索 CNS 论文标题、前沿主题、研究机构或 DOI...",
      thDate: "发表日期",
      thCnsPaperTitle: "论文标题、前沿主题与主要机构",
      cnsShowing: (shown, total) => `当前显示 ${shown} 篇，共 ${total} 篇 2024–2026 CNS 高被引同行评审论文`,
      emptyCnsPapers: "当前筛选或搜索条件下暂无匹配的 CNS 论文。",
      collapseSidebar: "收起/展开侧边栏",
      notifHygieneTitle: "总表质检提醒 — 点击查看详情",
      insightsHeading: "编辑部洞察",
      insightsSubheading: "基于当前筛选范围自动提炼的关键亮点",
      insTopSisterTag: "高产子刊",
      insTopSisterTitle: (name) => name,
      insTopSisterDesc: (cnt, avg, pct) => `发文 ${cnt} 篇（期均 ${avg} 篇）· 微信推送 ${pct}`,
      insMomentumTag: "子刊群增长引擎",
      insMomentumTitle: (pct) => `子刊贡献 ${pct} 总发文量`,
      insMomentumDesc: (sis, flag) => `14 本子刊共 ${sis} 篇，主刊 The Innovation 共 ${flag} 篇`,
      insTopVcTag: "最大虚拟专辑",
      insTopVcTitle: (name) => name,
      insTopVcDesc: (cnt, flag, sis) => `共收录 ${cnt} 篇（主刊 ${flag} 篇 · 子刊 ${sis} 篇）`,
      insAttentionTag: "微信待办队列",
      insAttentionTitle: (pend) => `${pend} 篇待推送稿件`,
      insAttentionDesc: (missing) => `另有 ${missing} 篇已出版文献尚未填写微信推送日期`,
      insActionInspect: "立即查看 →",

      // Settings Drawer (ZH)
      settingsBtnTip: "设置（深浅主题与语言）",
      settingsTitle: "系统设置",
      settingsSub: "外观主题、语言翻译与界面布局偏好",
      settingsAppearance: "外观主题",
      settingsAppearanceDesc: "在白蓝浅色与黑蓝深色模式间切换（全部图表自动适配配色）",
      themeLight: "☀ 浅色",
      themeDark: "☾ 深色",
      themeSystem: "跟随系统",
      settingsLanguage: "语言与动态翻译",
      settingsLanguageDesc: "学术出版标准词表 + SQLite 持久缓存的确定性神经机器翻译",
      settingsI18nLoading: "正在检查翻译缓存...",
      settingsI18nStatus: (prov, cached) => `翻译引擎：${prov} · SQLite 已缓存 ${cached} 条动态译文`,
      settingsLayout: "界面布局",
      settingsLayoutDesc: "收起左侧导航栏，为图表与数据表留出更大展示空间",
      settingsCompactSidebar: "收起左侧导航栏",
    },
  };

  const MACRO_ZH = {
    "Original Research": "原创研究",
    "Review & Synthesis": "综述与指南",
    "Opinion & Commentary": "评论与观点",
    "News & Features": "新闻与专栏",
    Other: "其他",
  };

  const VC_ZH_FALLBACK = {
    "Air Pollution": "大气污染",
    "Cancer/Oncology": "肿瘤/癌症",
    "COVID-19": "新冠疫情",
    "Environment Changes": "环境变化",
    Nutrition: "营养学",
  };

  const SEVERITY_ZH = {
    error: "错误",
    warning: "警告",
    info: "提示",
  };

  const saved = window.localStorage.getItem("innovation_lang");
  let currentLang = saved === "zh" ? "zh" : "en";
  const dynamicCache = new Map();

  function _cacheKey(lang, text) {
    return `${lang}::${text}`;
  }

  window.I18N = {
    get lang() {
      return currentLang;
    },
    setLang(lang) {
      currentLang = lang === "zh" ? "zh" : "en";
      window.localStorage.setItem("innovation_lang", currentLang);
      document.documentElement.lang = currentLang === "zh" ? "zh-CN" : "en";
    },
    t(key, ...args) {
      const hasNative = DICT[currentLang] && Object.prototype.hasOwnProperty.call(DICT[currentLang], key);
      const val = hasNative ? DICT[currentLang][key] : DICT.en[key] ?? key;
      if (typeof val === "function") return val(...args);
      if (!hasNative && currentLang !== "en" && typeof val === "string") {
        return dynamicCache.get(_cacheKey(currentLang, val)) || val;
      }
      return val;
    },
    dyn(text) {
      if (!text || currentLang === "en") return text || "";
      return dynamicCache.get(_cacheKey(currentLang, text)) || text;
    },
    async translateTexts(texts, targetLang = currentLang) {
      const lang = targetLang === "zh" ? "zh" : "en";
      if (lang === "en") return {};
      const missing = [];
      const seen = new Set();
      for (const raw of texts || []) {
        if (typeof raw !== "string") continue;
        const s = raw.trim();
        if (!s || seen.has(s)) continue;
        seen.add(s);
        if (!dynamicCache.has(_cacheKey(lang, s))) {
          missing.push(s);
        }
      }
      if (!missing.length) return {};

      const resolved = {};
      for (let i = 0; i < missing.length; i += 120) {
        const chunk = missing.slice(i, i + 120);
        try {
          const resp = await fetch("/api/i18n/translate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ texts: chunk, source_lang: "en", target_lang: lang }),
          });
          if (!resp.ok) continue;
          const data = await resp.json();
          const map = data.translations || {};
          for (const [src, dst] of Object.entries(map)) {
            if (dst) {
              dynamicCache.set(_cacheKey(lang, src), dst);
              resolved[src] = dst;
            }
          }
        } catch (_err) {
          // Graceful fallback: keep original strings if backend/network unavailable
        }
      }
      return resolved;
    },
    macro(name) {
      return currentLang === "zh" ? MACRO_ZH[name] || name : name;
    },
    vcName(vc) {
      if (currentLang === "zh") {
        return vc.name_zh || this.dyn(vc.name_en) || VC_ZH_FALLBACK[vc.name_en] || vc.name_en;
      }
      return vc.name_en;
    },
    vcLabel(vc) {
      return `${vc.code} ${this.vcName(vc)}`;
    },
    vcLabelFromEnString(label) {
      // Converts "I Life Science" -> "I 生命科学" using cached API translations + glossary fallback
      if (currentLang !== "zh") return label;
      const spaceIdx = label.indexOf(" ");
      if (spaceIdx === -1) return label;
      const code = label.slice(0, spaceIdx);
      const en = label.slice(spaceIdx + 1);
      const map = {
        "Life Science": "生命科学",
        Geoscience: "地球科学",
        "Materials + Chemistry": "化学+材料",
        Medicine: "医学",
        Energy: "能源科学",
        ScienceX: "交叉科学",
        "Math + Physics": "数理",
        Informatics: "信息科学",
        Astronomy: "天文学",
        Management: "管理学",
        ...VC_ZH_FALLBACK,
      };
      return `${code} ${dynamicCache.get(_cacheKey("zh", en)) || map[en] || en}`;
    },
    severity(sev) {
      return currentLang === "zh" ? SEVERITY_ZH[sev] || sev : String(sev).toUpperCase();
    },
    applyStatic() {
      const langAtStart = currentLang;
      document.documentElement.lang = currentLang === "zh" ? "zh-CN" : "en";
      document.title =
        currentLang === "zh"
          ? "The Innovation — 期刊数据分析平台"
          : "The Innovation — Editorial Analytics Dashboard";

      const missingUi = [];
      const collectIfMissing = (key, applyFn) => {
        if (
          currentLang !== "en" &&
          (!DICT[currentLang] || !Object.prototype.hasOwnProperty.call(DICT[currentLang], key)) &&
          typeof DICT.en[key] === "string"
        ) {
          missingUi.push({ text: DICT.en[key], applyFn });
        }
      };

      document.querySelectorAll("[data-i18n]").forEach((el) => {
        const key = el.dataset.i18n;
        el.textContent = this.t(key);
        collectIfMissing(key, (tr) => {
          el.textContent = tr;
        });
      });
      document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
        const key = el.dataset.i18nPlaceholder;
        el.placeholder = this.t(key);
        collectIfMissing(key, (tr) => {
          el.placeholder = tr;
        });
      });
      document.querySelectorAll("[data-i18n-title]").forEach((el) => {
        const key = el.dataset.i18nTitle;
        el.title = this.t(key);
        collectIfMissing(key, (tr) => {
          el.title = tr;
        });
      });
      document.querySelectorAll("[data-tip-i18n]").forEach((el) => {
        const key = el.dataset.tipI18n;
        el.dataset.tip = this.t(key);
        collectIfMissing(key, (tr) => {
          el.dataset.tip = tr;
        });
      });

      // Automatically translate & cache any UI string missing from the curated dictionary
      if (missingUi.length && langAtStart !== "en") {
        this.translateTexts(missingUi.map((m) => m.text), langAtStart).then(() => {
          if (currentLang !== langAtStart) return;
          missingUi.forEach((m) => {
            const tr = dynamicCache.get(_cacheKey(langAtStart, m.text));
            if (tr) m.applyFn(tr);
          });
        });
      }
    },
  };
})();
