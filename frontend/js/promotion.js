/* The Innovation — Promotional Effectiveness module. Talks to /api/promotion; mounted by app.js as the
   "promo-effect" and "promo-platforms" views of the Promotional Effectiveness pillar (WeChat stays in app.js).
   Reach beyond WeChat comes only from Altmetric. This module also drives the header's promotion refresh widget. */

(() => {
  "use strict";

  const API = "/api/promotion";
  const WEIGHTS_KEY = "innovation_promo_weights_v1";
  const COMPONENTS = ["timeliness", "spread", "attention", "impact"];
  const DEFAULT_WEIGHTS = { timeliness: 25, spread: 25, attention: 25, impact: 25 };
  const WINDOW_LABEL_KEYS = { "3m": "promoWin3m", "6m": "promoWin6m", "1y": "promoWin1y" };

  window.I18N.extend({
    en: {
      subtabPromoEffect: "Effectiveness",
      subtabPromoPlatforms: "Platforms",
      subtabPromoWechat: "WeChat",
      promoEffectSub: "Do promoted papers get cited more than similar unpromoted ones, and which promotions worked best?",
      promoPlatformsSub: "Where the journal family's papers were shared and discussed beyond WeChat, from Altmetric",
      promoWin3m: "3 months",
      promoWin6m: "6 months",
      promoWin1y: "1 year",

      // Header refresh widget
      promoSyncChecking: "Checking promotion data...",
      promoBtnSync: "Refresh Promotion Data",
      promoBtnSyncing: "Refreshing...",
      promoSyncDone: (dt) => `Promotion data refreshed ${dt}`,
      promoNeverSynced: "Promotion data not refreshed yet",
      promoSyncRunning: (detail, done, total) => (total ? `${detail} (${done} / ${total})` : detail),
      promoSyncTip:
        "Updates online dates and dated citations (OpenAlex), DOI registration dates (Crossref) and mentions beyond WeChat (Altmetric, once ALTMETRIC_API_KEY and ALTMETRIC_API_SECRET are in .env). Usually takes a few minutes.",

      // Source status strip
      promoSrcOpenalex: "OpenAlex citations",
      promoSrcCrossref: "Crossref dates",
      promoSrcAltmetric: "Altmetric",
      promoSrcNotConnected: "not connected",
      promoSrcNotSynced: "not refreshed yet",
      promoSrcPapers: (n) => `${n} papers`,
      promoSrcDates: (n) => `${n} dates`,
      promoSrcTracked: (n, m) => `${n} of ${m} have mentions`,

      promoWindowMeta: (n, win, through, later) =>
        `${n} papers have been online for the full ${win}. Citations counted up to ${through}.${later ? ` ${later} papers posted on WeChat after the ${win} are left out.` : ""}`,
      promoKpiEffect: "Promotion Effect",
      promoKpiEffectSub: (win) => `Promoted papers' average citation rank minus unpromoted papers', first ${win} online`,
      promoKpiEffectCi: (lo, hi) => `95% range ${lo} to ${hi}`,
      promoKpiEffectNoData: "Not enough papers to compare",
      promoKpiPts: " pts",
      promoKpiPromoted: "Promoted Papers",
      promoKpiNotPromoted: "Not Promoted",
      promoKpiRankSub: (n, med) => `Average citation rank · ${n} papers · median ${med} citations`,
      promoKpiScore: "Average Effectiveness Score",
      promoKpiScoreSub: (n, m) => `${n} of ${m} promoted papers scored`,
      promoChipAttentionAltmetric: "Attention: Altmetric",
      promoChipAttentionNone: "Altmetric not connected",

      promoCardJournalTitle: "Citation Rank by Journal: Promoted vs Not Promoted",
      promoCardJournalDesc: "Average citation rank (0–100) within each paper's own journal, article group and year. 50 = typical.",
      promoCardTimingTitle: "Does Posting Sooner Help?",
      promoCardTimingDesc: "Promoted papers' average citation rank by days from going online to the WeChat post",
      promoCardYearTitle: "Promotion Effect by Online Year",
      promoCardYearDesc: "Average citation rank of promoted and unpromoted papers, by the year they went online",
      promoCardScoreTitle: "Promotional Effectiveness Score by Journal",
      promoCardScoreDesc: "Average score of promoted papers (0–100)",
      promoSeriesPromoted: "Promoted",
      promoSeriesNotPromoted: "Not promoted",
      promoSeriesScore: "Average score",
      promoAxisRank: "Avg. citation rank",
      promoAxisScore: "Avg. score",
      promoTypical: "Typical (50)",
      promoTipN: (a, b) => `Promoted: ${a} papers · Not promoted: ${b} papers`,
      promoTipDiff: (d) => `Difference: ${d} pts`,
      promoTipCi: (lo, hi) => `95% range: ${lo} to ${hi}`,
      promoTipSmall: "Too few papers for a reliable comparison",
      promoBucket_le7: "≤ 7 days",
      promoBucket_d8_30: "8–30 days",
      promoBucket_d31_90: "31–90 days",
      promoBucket_gt90: "> 90 days",
      promoTipBucket: (n, med) => `${n} papers · median ${med} citations`,
      promoNoData: "No data for this selection yet",

      promoTableTitle: "Promotional Effectiveness Score by Paper",
      promoTableDesc: "Every promoted paper, scored on timeliness, spread, attention and citation impact (weights in Settings)",
      promoTableCount: (n) => `${n} promoted papers`,
      promoSearchPlaceholder: "Search title, 中文标题 or DOI...",
      thPromoPaper: "Paper",
      thPromoPosted: "WeChat Post",
      thPromoScore: "Score",
      thPromoTimeliness: "Timeliness",
      thPromoSpread: "Spread",
      thPromoAttention: "Attention",
      thPromoImpact: "Citation Impact",
      thPromoPlatforms: "Platforms",
      tipPromoScore:
        "Weighted average of the four parts, each 0–100 and ranked within the paper's journal, article group and year. Parts with no data for a paper are left out and the rest share their weight, as long as the rest carry more than half of it. Spread and attention count once Altmetric is connected.",
      promoScorePartial: "Partial score: some parts have no data yet",
      promoScoreNone: "Not scored yet: too few parts have data (usually no citation window has finished yet)",
      tipPromoTimeliness: "How soon after going online the paper was posted on WeChat, compared with similar papers. Sooner scores higher.",
      tipPromoSpread: "How many platforms beyond WeChat mentioned the paper (from Altmetric), then how many mentions. No mentions = 0.",
      tipPromoAttention: "Altmetric Attention Score, ranked against similar papers. No attention = 0.",
      tipPromoImpact: "Citation rank in the longest finished window (1 year, else 6 months, else 3 months) against similar papers.",
      promoLagDays: (d) => (d < 0 ? `${Math.abs(d)} d before online` : `${d} d after online`),
      promoImpactWindow: (w) => `${w} window`,
      promoMissingImpact: "Too recent: no citation window has finished yet",
      promoMissingAltmetric: "Not checked on Altmetric yet",
      promoPageInfo: (p, n) => `Page ${p} of ${n}`,

      promoMethodTitle: "How these numbers work",
      promoMethod1:
        "Every window starts on the date the paper went online, so promoted and unpromoted papers run on the same clock. The date comes from OpenAlex, or from the paper's Crossref DOI registration where OpenAlex only knows the year (almost all sister-journal papers). For flagship papers the two dates agree within a week 97% of the time.",
      promoMethod2: (through) =>
        `A paper counts for a window only once the window has fully passed. Citations are counted up to ${through}, two weeks ago, because OpenAlex is still adding the newest ones.`,
      promoMethod3:
        "Citation rank (0–100) compares each paper only with papers from the same journal, article group and online year. Small groups are pooled with other small journals.",
      promoMethod4:
        "\"Promoted\" for a window means posted on WeChat before the window ended. Editors choose what to promote, so the effect is an association, not proof of cause.",
      promoMethod5: "The 95% range shows how uncertain the difference is. If it includes 0, the data can't tell promoted and unpromoted papers apart.",
      promoMethod6:
        "Reach beyond WeChat comes only from Altmetric, which tracks news, blogs, policy documents, X, Bluesky, Facebook, Reddit, Wikipedia and more, and weights them into one Attention Score.",

      // Platforms tab
      promoPlatformsEmptyKey: "Connect Altmetric to see where papers were shared beyond WeChat: add ALTMETRIC_API_KEY and ALTMETRIC_API_SECRET to .env, restart the server, then click Refresh Promotion Data.",
      promoPlatformsEmptySync: "Altmetric is connected but hasn't checked any papers yet. Click Refresh Promotion Data.",
      promoKpiBeyond: "Mentioned Beyond WeChat",
      promoKpiBeyondSub: (n, m) => `${n} of ${m} papers checked on Altmetric have at least one mention`,
      promoKpiAttention: "Median Attention Score",
      promoKpiAttentionSub: (top) => `Among papers with mentions · highest ${top}`,
      promoKpiSocial: "Social Media Posts",
      promoKpiSocialSub: (x) => `X, Bluesky, Facebook, Reddit and more · ${x} on X`,
      promoKpiNews: "News & Policy",
      promoKpiNewsSub: (news, policy) => `${news} news, blog and podcast stories · ${policy} policy documents and guidelines`,
      promoCardReachTitle: "Where the Papers Were Shared",
      promoCardReachDesc: "Papers mentioned at least once on each platform. WeChat comes from the Excel; everything else from Altmetric.",
      promoCardReachYearTitle: "Mentioned Beyond WeChat, by Online Year",
      promoCardReachYearDesc: "Share of papers with at least one Altmetric mention. Platforms rise and fall over time, so compare within a year.",
      promoAxisPapers: "Papers",
      promoAxisShare: "% with mentions",
      promoTipShare: (pct, n) => `${pct}% of ${n} papers`,
      promoCardCompareTitle: "WeChat-Promoted vs Not Promoted: Reach Elsewhere",
      promoCardCompareDesc: "All-time Altmetric figures. Editors choose what to promote, so read this as association, not proof of cause.",
      thPromoGroup: "Group",
      thPromoPapersChecked: "Papers Checked",
      thPromoOtherPct: "Mentioned Beyond WeChat",
      thPromoMeanPlatforms: "Platforms per Paper",
      thPromoMeanAttention: "Avg. Attention Score",
      thPromoAttentionRank: "Attention Rank",
      tipPromoAttentionRank:
        "Average rank (0–100) of the Altmetric Attention Score among papers from the same journal, article group and online year. 50 = typical.",
      promoCompareNote: (d, lo, hi) => `Attention rank, promoted minus not promoted: ${d} points (95% range ${lo} to ${hi}).`,
      promoCompareNoteSmall: "Too few papers checked for a reliable comparison yet.",
      promoTopTitle: "Most-Discussed Papers",
      promoTopDesc: "Ranked by Altmetric Attention Score",
      thPromoWechat: "WeChat",
      thPromoAltmetric: "Attention Score",
      thPromoMendeley: "Mendeley Readers",
      tipPromoMendeley: "People who saved the paper in the Mendeley reference manager (via Altmetric), the closest open measure of readership.",
      promoTopEmpty: "No Altmetric mentions yet. Connect Altmetric and refresh the promotion data.",
      promoWcPromoted: "Promoted",
      promoWcNot: "Not promoted",
      promoWcPending: "Pending",

      settingsPromoWeights: "Promotional Effectiveness Score",
      settingsPromoWeightsDesc: "How much each part counts toward a paper's score. Weights are relative, so they don't need to add up to 100.",
      settingsPromoWeightsReset: "Reset to equal weights",
    },
    zh: {
      subtabPromoEffect: "推广成效",
      subtabPromoPlatforms: "传播平台",
      subtabPromoWechat: "微信推送",
      promoEffectSub: "推送过的论文是否比同类未推送论文获得更多引用？哪些推送效果最好？",
      promoPlatformsSub: "期刊系列论文在微信以外的平台上被分享和讨论的情况（数据来自 Altmetric）",
      promoWin3m: "3 个月",
      promoWin6m: "6 个月",
      promoWin1y: "1 年",

      promoSyncChecking: "正在检查推广数据...",
      promoBtnSync: "刷新推广数据",
      promoBtnSyncing: "正在刷新...",
      promoSyncDone: (dt) => `推广数据刷新于 ${dt}`,
      promoNeverSynced: "推广数据尚未刷新",
      promoSyncRunning: (detail, done, total) => (total ? `${detail}（${done} / ${total}）` : detail),
      promoSyncTip:
        "更新上线日期与带日期的引用（OpenAlex）、DOI 注册日期（Crossref）以及微信以外的提及（Altmetric，需在 .env 中配置 ALTMETRIC_API_KEY 和 ALTMETRIC_API_SECRET）。通常需要几分钟。",

      promoSrcOpenalex: "OpenAlex 引用",
      promoSrcCrossref: "Crossref 日期",
      promoSrcAltmetric: "Altmetric",
      promoSrcNotConnected: "未连接",
      promoSrcNotSynced: "尚未刷新",
      promoSrcPapers: (n) => `${n} 篇`,
      promoSrcDates: (n) => `${n} 个日期`,
      promoSrcTracked: (n, m) => `${m} 篇中 ${n} 篇有提及`,

      promoWindowMeta: (n, win, through, later) =>
        `${n} 篇论文已满 ${win}观察期，引用统计截至 ${through}。${later ? `另有 ${later} 篇在观察期结束后才推送，不计入比较。` : ""}`,
      promoKpiEffect: "推送效果",
      promoKpiEffectSub: (win) => `上线后 ${win}内，推送论文与未推送论文的平均引用排名之差`,
      promoKpiEffectCi: (lo, hi) => `95% 区间 ${lo} 至 ${hi}`,
      promoKpiEffectNoData: "论文数量不足，无法比较",
      promoKpiPts: " 分",
      promoKpiPromoted: "已推送论文",
      promoKpiNotPromoted: "未推送论文",
      promoKpiRankSub: (n, med) => `平均引用排名 · ${n} 篇 · 引用中位数 ${med}`,
      promoKpiScore: "平均推广成效分",
      promoKpiScoreSub: (n, m) => `${m} 篇推送论文中 ${n} 篇已评分`,
      promoChipAttentionAltmetric: "关注度：Altmetric",
      promoChipAttentionNone: "Altmetric 未连接",

      promoCardJournalTitle: "各期刊引用排名：推送 vs 未推送",
      promoCardJournalDesc: "在同一期刊、同一文章大类、同一年份内的平均引用排名（0–100），50 为中等水平。",
      promoCardTimingTitle: "推送越早越好吗？",
      promoCardTimingDesc: "按“上线至微信推送”的天数分组，推送论文的平均引用排名",
      promoCardYearTitle: "按上线年份看推送效果",
      promoCardYearDesc: "按上线年份分组，推送与未推送论文的平均引用排名",
      promoCardScoreTitle: "各期刊推广成效分",
      promoCardScoreDesc: "推送论文的平均得分（0–100）",
      promoSeriesPromoted: "已推送",
      promoSeriesNotPromoted: "未推送",
      promoSeriesScore: "平均得分",
      promoAxisRank: "平均引用排名",
      promoAxisScore: "平均得分",
      promoTypical: "中等水平（50）",
      promoTipN: (a, b) => `已推送：${a} 篇 · 未推送：${b} 篇`,
      promoTipDiff: (d) => `差值：${d} 分`,
      promoTipCi: (lo, hi) => `95% 区间：${lo} 至 ${hi}`,
      promoTipSmall: "论文数量太少，比较结果不可靠",
      promoBucket_le7: "≤ 7 天",
      promoBucket_d8_30: "8–30 天",
      promoBucket_d31_90: "31–90 天",
      promoBucket_gt90: "> 90 天",
      promoTipBucket: (n, med) => `${n} 篇 · 引用中位数 ${med}`,
      promoNoData: "当前筛选暂无数据",

      promoTableTitle: "单篇论文推广成效分",
      promoTableDesc: "所有推送论文按及时性、传播面、关注度和引用影响评分（权重可在设置中调整）",
      promoTableCount: (n) => `${n} 篇推送论文`,
      promoSearchPlaceholder: "搜索标题、中文标题或 DOI...",
      thPromoPaper: "论文",
      thPromoPosted: "微信推送",
      thPromoScore: "得分",
      thPromoTimeliness: "及时性",
      thPromoSpread: "传播面",
      thPromoAttention: "关注度",
      thPromoImpact: "引用影响",
      thPromoPlatforms: "平台",
      tipPromoScore:
        "四个分项的加权平均，每项 0–100，并在同期刊、同文章大类、同年份论文中排名。某篇论文无数据的分项不计入，其权重由其余分项分摊，但其余分项的权重须超过一半。连接 Altmetric 后才计入传播面和关注度。",
      promoScorePartial: "部分得分：部分分项暂无数据",
      promoScoreNone: "暂未评分：有数据的分项太少（通常是尚无已结束的引用观察期）",
      tipPromoTimeliness: "论文上线后多快在微信推送，与同类论文相比。越早得分越高。",
      tipPromoSpread: "微信以外有多少个平台提及该论文（来自 Altmetric），其次看提及次数。无提及为 0。",
      tipPromoAttention: "Altmetric 关注度得分，与同类论文相比排名。无关注为 0。",
      tipPromoImpact: "在已结束的最长观察期（1 年，否则 6 个月，否则 3 个月）内的引用排名，与同类论文相比。",
      promoLagDays: (d) => (d < 0 ? `上线前 ${Math.abs(d)} 天` : `上线后 ${d} 天`),
      promoImpactWindow: (w) => `${w}观察期`,
      promoMissingImpact: "太新：尚无已结束的引用观察期",
      promoMissingAltmetric: "尚未在 Altmetric 查询",
      promoPageInfo: (p, n) => `第 ${p} / ${n} 页`,

      promoMethodTitle: "指标说明",
      promoMethod1:
        "每个观察期都从论文上线日期开始计算，因此推送与未推送论文使用同一时间起点。上线日期取自 OpenAlex；若 OpenAlex 只有年份（几乎所有子刊论文），则采用 Crossref 的 DOI 注册日期。对于主刊论文，两者在一周内一致的比例为 97%。",
      promoMethod2: (through) => `只有观察期完全结束的论文才计入。引用统计截至 ${through}（两周前），因为 OpenAlex 仍在补录最新引用。`,
      promoMethod3: "引用排名（0–100）只与同一期刊、同一文章大类、同一上线年份的论文比较；样本较少的组会与其他小型期刊合并比较。",
      promoMethod4: "某观察期内的“已推送”指在该观察期结束前完成微信推送。推送论文由编辑挑选，因此结果反映的是相关性，而非因果关系。",
      promoMethod5: "95% 区间表示差值的不确定程度。若区间包含 0，则数据无法区分推送与未推送论文。",
      promoMethod6: "微信以外的传播数据全部来自 Altmetric，涵盖新闻、博客、政策文件、X、Bluesky、Facebook、Reddit、维基百科等，并汇总为一个关注度得分。",

      promoPlatformsEmptyKey: "连接 Altmetric 后即可查看论文在微信以外的传播情况：在 .env 中添加 ALTMETRIC_API_KEY 和 ALTMETRIC_API_SECRET，重启服务器，然后点击“刷新推广数据”。",
      promoPlatformsEmptySync: "Altmetric 已连接，但尚未查询任何论文。请点击“刷新推广数据”。",
      promoKpiBeyond: "微信以外有提及",
      promoKpiBeyondSub: (n, m) => `已在 Altmetric 查询的 ${m} 篇中，${n} 篇至少有一次提及`,
      promoKpiAttention: "关注度得分中位数",
      promoKpiAttentionSub: (top) => `有提及的论文 · 最高 ${top}`,
      promoKpiSocial: "社交媒体帖子",
      promoKpiSocialSub: (x) => `X、Bluesky、Facebook、Reddit 等 · X 上 ${x} 条`,
      promoKpiNews: "新闻与政策",
      promoKpiNewsSub: (news, policy) => `新闻、博客和播客 ${news} 篇 · 政策文件和指南 ${policy} 份`,
      promoCardReachTitle: "论文在哪些平台被分享",
      promoCardReachDesc: "在各平台至少被提及一次的论文数。微信来自 Excel，其余全部来自 Altmetric。",
      promoCardReachYearTitle: "按上线年份看微信以外的提及",
      promoCardReachYearDesc: "至少有一次 Altmetric 提及的论文占比。各平台的使用程度随时间变化，请在同一年份内比较。",
      promoAxisPapers: "论文数",
      promoAxisShare: "有提及占比 %",
      promoTipShare: (pct, n) => `${n} 篇中 ${pct}%`,
      promoCardCompareTitle: "微信推送 vs 未推送：在其他平台的传播",
      promoCardCompareDesc: "全部时间的 Altmetric 数据。推送论文由编辑挑选，请将其视为相关性，而非因果证明。",
      thPromoGroup: "分组",
      thPromoPapersChecked: "已查询论文",
      thPromoOtherPct: "微信以外有提及",
      thPromoMeanPlatforms: "篇均平台数",
      thPromoMeanAttention: "平均关注度得分",
      thPromoAttentionRank: "关注度排名",
      tipPromoAttentionRank: "Altmetric 关注度得分在同期刊、同文章大类、同上线年份论文中的平均排名（0–100），50 为中等水平。",
      promoCompareNote: (d, lo, hi) => `关注度排名（推送减未推送）：${d} 分（95% 区间 ${lo} 至 ${hi}）。`,
      promoCompareNoteSmall: "已查询的论文太少，暂无法可靠比较。",
      promoTopTitle: "讨论最多的论文",
      promoTopDesc: "按 Altmetric 关注度得分排序",
      thPromoWechat: "微信",
      thPromoAltmetric: "关注度得分",
      thPromoMendeley: "Mendeley 读者",
      tipPromoMendeley: "在 Mendeley 文献管理器中收藏该论文的人数（来自 Altmetric），是最接近阅读量的公开指标。",
      promoTopEmpty: "暂无 Altmetric 提及。请连接 Altmetric 并刷新推广数据。",
      promoWcPromoted: "已推送",
      promoWcNot: "未推送",
      promoWcPending: "待推送",

      settingsPromoWeights: "推广成效分",
      settingsPromoWeightsDesc: "各分项在论文得分中的权重。权重为相对值，无需加总为 100。",
      settingsPromoWeightsReset: "恢复等权重",
    },
  });

  const st = {
    window: "6m",
    sort: "score",
    dir: "desc",
    q: "",
    page: 1,
    pageSize: 20,
    pollTimer: null,
    status: null,
    effect: null,
    scores: null,
    platforms: null,
    bound: false,
    searchTimer: null,
  };

  const K = () => window.DashboardKit;
  const t = (key, ...args) => window.I18N.t(key, ...args);
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (v) => K().esc(v);
  const num = (v, digits = 1) => (v === null || v === undefined ? "—" : Number(v).toFixed(digits));
  const med = (v) => (v === null || v === undefined ? "—" : Number.isInteger(Number(v)) ? String(v) : Number(v).toFixed(1));
  const signed = (v) => (v === null || v === undefined ? "—" : `${v > 0 ? "+" : ""}${Number(v).toFixed(1)}`);
  const isZh = () => window.I18N.lang === "zh";

  // ------------------------------------------------------------------ weights (Settings drawer)
  function loadWeights() {
    try {
      const saved = JSON.parse(window.localStorage.getItem(WEIGHTS_KEY) || "null");
      if (saved && COMPONENTS.every((c) => Number.isFinite(Number(saved[c])))) {
        return Object.fromEntries(COMPONENTS.map((c) => [c, Math.max(0, Math.min(100, Number(saved[c])))]));
      }
    } catch (_err) {
      /* fall through to defaults */
    }
    return { ...DEFAULT_WEIGHTS };
  }

  function saveWeights(w) {
    window.localStorage.setItem(WEIGHTS_KEY, JSON.stringify(w));
  }

  function fillWeightInputs() {
    const w = loadWeights();
    $$("#promo-weights input[data-weight]").forEach((inp) => {
      inp.value = w[inp.dataset.weight];
    });
  }

  function onWeightsChanged() {
    K().markDirty(["promo-effect"]);
    if (K().isActiveView("promo-effect")) K().rerender();
  }

  // ------------------------------------------------------------------ refresh: header widget + per-source strip
  function formatUtc(raw) {
    const d = new Date(String(raw).replace(" ", "T") + "Z");
    if (Number.isNaN(d.getTime())) return raw;
    return d.toLocaleString(isZh() ? "zh-CN" : "en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  }

  function renderHeaderWidget(status) {
    const dot = $("#promo-sync-dot");
    const text = $("#promo-sync-status-text");
    const btn = $("#btn-refresh-promo");
    const lbl = $("#btn-refresh-promo-label");
    if (!dot || !status) return;
    const run = status.latest_run || {};
    if (status.is_running) {
      const cur = (run.stages || {})[run.stage] || {};
      dot.className = "live-dot syncing";
      text.textContent = t("promoSyncRunning", cur.detail || "…", K().fmtNum(run.processed || 0), K().fmtNum(run.total || 0));
      btn.disabled = true;
      btn.classList.add("is-syncing");
      lbl.textContent = t("promoBtnSyncing");
      return;
    }
    btn.disabled = false;
    btn.classList.remove("is-syncing");
    lbl.textContent = t("promoBtnSync");
    if (run.finished_at) {
      dot.className = "live-dot";
      text.textContent = t("promoSyncDone", formatUtc(run.finished_at));
    } else {
      dot.className = "live-dot idle";
      text.textContent = t("promoNeverSynced");
    }
  }

  function sourceChip(key, label, state, detail) {
    return `<span class="promo-src promo-src-${state}" data-src="${key}"><i></i>${esc(label)}<em>${esc(detail)}</em></span>`;
  }

  function renderSourceStrip(status) {
    const c = status.counts || {};
    const cfg = status.configured || {};
    const stages = status.latest_run?.stages || {};
    const running = status.is_running;
    const stateOf = (key, hasData) => {
      const s = stages[key]?.status;
      if (running && s === "running") return "running";
      if (key in cfg && !cfg[key]) return "off";
      if (s === "failed" || s === "paused") return "warn";
      return hasData ? "ok" : "idle";
    };
    const fmt = K().fmtNum;
    const chips = [
      sourceChip(
        "openalex",
        t("promoSrcOpenalex"),
        stateOf("openalex", c.papers_with_citing_dates > 0),
        c.papers_with_citing_dates ? t("promoSrcPapers", fmt(c.papers_with_citing_dates)) : t("promoSrcNotSynced")
      ),
      sourceChip(
        "crossref",
        t("promoSrcCrossref"),
        stateOf("crossref", c.crossref_dates > 0),
        c.crossref_dates ? t("promoSrcDates", fmt(c.crossref_dates)) : t("promoSrcNotSynced")
      ),
      sourceChip(
        "altmetric",
        t("promoSrcAltmetric"),
        stateOf("altmetric", c.altmetric_checked > 0),
        !cfg.altmetric
          ? t("promoSrcNotConnected")
          : c.altmetric_checked
            ? t("promoSrcTracked", fmt(c.altmetric_tracked), fmt(c.altmetric_checked))
            : t("promoSrcNotSynced")
      ),
    ].join("");
    // Only problems get a note here; the header widget already says when data was last refreshed
    const issues = running
      ? []
      : Object.values(stages)
          .filter((s) => s.status === "failed" || s.status === "paused")
          .map((s) => s.detail);
    $$("[data-promo-sync]").forEach((el) => {
      el.innerHTML = `
        <div class="promo-src-list">${chips}</div>
        ${issues.length ? `<span class="promo-sync-note" title="${esc(issues.join(" · "))}">${esc(issues.join(" · "))}</span>` : ""}`;
    });
  }

  async function loadStatus() {
    try {
      st.status = await K().apiGet(`${API}/status`);
    } catch (err) {
      console.error(err);
      return null;
    }
    renderHeaderWidget(st.status);
    renderSourceStrip(st.status);
    if (st.status.is_running) startPolling();
    return st.status;
  }

  function startPolling() {
    if (st.pollTimer) return;
    st.pollTimer = setInterval(async () => {
      const s = await loadStatus();
      if (s && !s.is_running) {
        clearInterval(st.pollTimer);
        st.pollTimer = null;
        K().markDirty(["promo-effect", "promo-platforms"]);
        if (K().isActiveView("promo-effect") || K().isActiveView("promo-platforms")) K().rerender();
      }
    }, 3000);
  }

  async function triggerSync() {
    try {
      const resp = await fetch(`${API}/sync`, { method: "POST" });
      if (!resp.ok) throw new Error(await resp.text());
      await loadStatus();
      startPolling();
    } catch (err) {
      console.error(err);
    }
  }

  // ------------------------------------------------------------------ shared rendering bits
  function paperCell(r) {
    const zh = r.chinese_title && isZh() ? `<div class="pub-zh">${esc(r.chinese_title)}</div>` : "";
    const title = r.doi_url ? `<a href="${esc(r.doi_url)}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title);
    return `
      <div class="promo-paper">
        <span class="journal-badge ${r.journal_code === "XINN" ? "flagship" : ""}">${esc(r.journal_code)}</span>
        <div>
          <div class="pub-title">${title}</div>
          ${zh}
          <div class="promo-paper-meta">${esc(r.category || "")}${r.online_date ? ` · ${esc(r.online_date)}` : ""}</div>
        </div>
      </div>`;
  }

  function platformChips(platforms) {
    const entries = Object.entries(platforms || {});
    if (!entries.length) return `<span class="promo-muted">—</span>`;
    const shown = entries.slice(0, 4).map(([k, v]) => `<span class="promo-chip">${esc(k)} <b>${K().fmtNum(v)}</b></span>`);
    const more =
      entries.length > 4
        ? `<span class="promo-chip promo-chip-more" title="${esc(entries.slice(4).map(([k, v]) => `${k} ${v}`).join(", "))}">+${entries.length - 4}</span>`
        : "";
    return `<div class="promo-chips">${shown.join("")}${more}</div>`;
  }

  function scorePill(v, partial) {
    if (v === null || v === undefined) return `<span class="promo-muted" title="${esc(t("promoScoreNone"))}">—</span>`;
    const band = v >= 70 ? "high" : v >= 40 ? "mid" : "low";
    const mark = partial ? `<sup>*</sup>` : "";
    return `<span class="promo-score promo-score-${band}" ${partial ? `title="${esc(t("promoScorePartial"))}"` : ""}>${Number(v).toFixed(0)}${mark}</span>`;
  }

  function compCell(v, missingTip) {
    if (v === null || v === undefined) return `<span class="promo-muted" title="${esc(missingTip)}">—</span>`;
    return `<div class="mini-bar-cell"><span>${Number(v).toFixed(0)}</span><span class="mini-bar-track"><span class="mini-bar-fill" style="width:${Math.max(0, Math.min(100, v))}%;background:#2563EB"></span></span></div>`;
  }

  function typicalLine(axis) {
    return {
      silent: true,
      symbol: "none",
      lineStyle: { type: "dashed", color: "#94A3B8" },
      label: { formatter: t("promoTypical"), position: "insideEndTop", color: "#6C7D99", fontSize: 10.5 },
      data: [{ [axis]: 50 }],
    };
  }

  function noDataGraphic(empty) {
    return empty
      ? [{ type: "text", left: "center", top: "middle", style: { text: t("promoNoData"), fill: "#94A3B8", fontSize: 13 } }]
      : [];
  }

  function compareTooltip(row) {
    const lines = [t("promoTipN", row.promoted_n, row.not_promoted_n)];
    if (row.diff_pts !== null) lines.push(t("promoTipDiff", signed(row.diff_pts)));
    if (row.ci_low !== null) lines.push(t("promoTipCi", signed(row.ci_low), signed(row.ci_high)));
    if (!row.enough_data) lines.push(`<span style="color:#D97706">${esc(t("promoTipSmall"))}</span>`);
    return lines.join("<br/>");
  }

  const legend = { bottom: 0, itemWidth: 14, itemHeight: 10, textStyle: { fontSize: 11.5, color: "#475874" } };
  const splitLine = { lineStyle: { color: "#EEF3FA" } };

  // ------------------------------------------------------------------ Effectiveness view
  function scoreParams() {
    const p = K().buildFilterParams();
    const w = loadWeights();
    COMPONENTS.forEach((c) => p.set(`w_${c}`, String(w[c])));
    p.set("sort", st.sort);
    p.set("direction", st.dir);
    p.set("page", String(st.page));
    p.set("page_size", String(st.pageSize));
    if (st.q) p.set("q", st.q);
    return p;
  }

  async function loadEffect() {
    const ep = K().buildFilterParams();
    ep.set("window", st.window);
    const [eff, scores] = await Promise.all([
      K().apiGet(`${API}/effectiveness`, ep),
      K().apiGet(`${API}/scores`, scoreParams()),
      loadStatus(),
    ]);
    st.effect = eff;
    st.scores = scores;
    $$("#promo-window-toggle .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.window === st.window));
    const cov = eff.coverage;
    $("#promo-window-meta").textContent = t(
      "promoWindowMeta",
      K().fmtNum(cov.eligible),
      t(WINDOW_LABEL_KEYS[eff.window]),
      eff.data_through,
      cov.promoted_later
    );
    renderEffectKpis(eff, scores);
    renderJournalChart(eff);
    renderTimingChart(eff);
    renderYearChart(eff);
    renderScoreJournalChart(scores);
    renderScoreTable(scores);
    renderMethod(eff);
  }

  async function reloadScoresOnly() {
    st.scores = await K().apiGet(`${API}/scores`, scoreParams());
    renderScoreTable(st.scores);
  }

  function renderEffectKpis(eff, scores) {
    const o = eff.overall;
    const win = t(WINDOW_LABEL_KEYS[eff.window]);
    const chip =
      o.enough_data && o.ci_low !== null
        ? `<span class="kpi-chip ${o.ci_low > 0 ? "chip-blue" : o.ci_high < 0 ? "chip-amber" : "chip-sky"}">${esc(t("promoKpiEffectCi", signed(o.ci_low), signed(o.ci_high)))}</span>`
        : `<span class="kpi-chip chip-amber">${esc(t("promoKpiEffectNoData"))}</span>`;
    const attChip = scores.attention_source === "altmetric" ? t("promoChipAttentionAltmetric") : t("promoChipAttentionNone");
    const s = scores.summary || {};
    $("#promo-effect-kpis").innerHTML = `
      <div class="kpi-card kpi-card-featured" data-tip="${esc(t("promoMethod5"))}">
        <div class="kpi-label"><span>${esc(t("promoKpiEffect"))}<i class="info-dot">i</i></span>${chip}</div>
        <div class="kpi-value">${o.diff_pts === null ? "—" : `${signed(o.diff_pts)}<small>${esc(t("promoKpiPts"))}</small>`}</div>
        <div class="kpi-sub">${esc(t("promoKpiEffectSub", win))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("promoKpiPromoted"))}</span></div>
        <div class="kpi-value">${num(o.promoted_mean_pct)}</div>
        <div class="kpi-sub">${esc(t("promoKpiRankSub", K().fmtNum(o.promoted_n), med(o.promoted_cites?.median_cites)))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("promoKpiNotPromoted"))}</span></div>
        <div class="kpi-value">${num(o.not_promoted_mean_pct)}</div>
        <div class="kpi-sub">${esc(t("promoKpiRankSub", K().fmtNum(o.not_promoted_n), med(o.not_promoted_cites?.median_cites)))}</div>
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipPromoScore"))}">
        <div class="kpi-label"><span>${esc(t("promoKpiScore"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-navy">${esc(attChip)}</span></div>
        <div class="kpi-value">${num(s.mean_score)}</div>
        <div class="kpi-sub">${esc(t("promoKpiScoreSub", K().fmtNum(s.scored_papers || 0), K().fmtNum(s.promoted_papers || 0)))}</div>
      </div>`;
  }

  function renderJournalChart(eff) {
    const rows = (eff.by_journal || []).filter((r) => r.promoted_n + r.not_promoted_n > 0).reverse();
    const P = K().PALETTE;
    const dim = (r, color) => ({ color, opacity: r.enough_data ? 1 : 0.4 });
    K()
      .getChart("chart-promo-journal")
      .setOption(
        {
          tooltip: {
            trigger: "axis",
            axisPointer: { type: "shadow" },
            formatter: (items) => {
              const r = rows[items[0].dataIndex];
              return r
                ? `<strong>${esc(r.journal_name)}</strong><br/>${items.map((i) => `${i.marker}${esc(i.seriesName)}: <b>${num(i.value)}</b>`).join("<br/>")}<br/>${compareTooltip(r)}`
                : "";
            },
          },
          legend,
          toolbox: K().toolboxSave(`promotion_rank_by_journal_${eff.window}`),
          graphic: noDataGraphic(!rows.length),
          grid: { top: 18, left: 118, right: 30, bottom: 64 },
          xAxis: { type: "value", min: 0, max: 100, ...K().xAxisTitle(t("promoAxisRank"), 26), splitLine },
          yAxis: { type: "category", data: rows.map((r) => r.journal_code), axisLabel: { fontSize: 11.5, color: "#1A2332" } },
          series: [
            {
              name: t("promoSeriesPromoted"),
              type: "bar",
              barMaxWidth: 12,
              itemStyle: { color: P.primary },
              data: rows.map((r) => ({ value: r.promoted_mean_pct, itemStyle: dim(r, P.primary) })),
              markLine: typicalLine("xAxis"),
            },
            {
              name: t("promoSeriesNotPromoted"),
              type: "bar",
              barMaxWidth: 12,
              itemStyle: { color: P.amber },
              data: rows.map((r) => ({ value: r.not_promoted_mean_pct, itemStyle: dim(r, P.amber) })),
            },
          ],
        },
        true
      );
  }

  function renderTimingChart(eff) {
    const rows = eff.timing || [];
    K()
      .getChart("chart-promo-timing")
      .setOption(
        {
          tooltip: {
            trigger: "axis",
            axisPointer: { type: "shadow" },
            formatter: (items) => {
              const r = rows[items[0].dataIndex];
              return r
                ? `<strong>${esc(t(`promoBucket_${r.bucket}`))}</strong><br/>${esc(t("promoAxisRank"))}: <b>${num(r.mean_pct)}</b><br/>${esc(t("promoTipBucket", r.n, med(r.median_cites)))}`
                : "";
            },
          },
          toolbox: K().toolboxSave(`promotion_timing_${eff.window}`),
          graphic: noDataGraphic(!rows.some((r) => r.n > 0)),
          grid: { top: 30, left: 52, right: 20, bottom: 52 },
          xAxis: { type: "category", data: rows.map((r) => t(`promoBucket_${r.bucket}`)), axisLabel: { fontSize: 11.5, color: "#475874" } },
          yAxis: { type: "value", min: 0, max: 100, name: t("promoAxisRank"), nameTextStyle: { color: "#6C7D99" }, splitLine },
          series: [
            {
              type: "bar",
              barMaxWidth: 46,
              itemStyle: { color: K().PALETTE.electric, borderRadius: [6, 6, 0, 0] },
              label: {
                show: true,
                position: "top",
                fontSize: 11,
                color: "#475874",
                formatter: (p) => (rows[p.dataIndex]?.n ? `n=${rows[p.dataIndex].n}` : ""),
              },
              data: rows.map((r) => r.mean_pct),
              markLine: typicalLine("yAxis"),
            },
          ],
        },
        true
      );
  }

  function renderYearChart(eff) {
    const rows = eff.by_year || [];
    const P = K().PALETTE;
    K()
      .getChart("chart-promo-year")
      .setOption(
        {
          tooltip: {
            trigger: "axis",
            axisPointer: { type: "shadow" },
            formatter: (items) => {
              const r = rows[items[0].dataIndex];
              return r
                ? `<strong>${r.year}</strong><br/>${items.map((i) => `${i.marker}${esc(i.seriesName)}: <b>${num(i.value)}</b>`).join("<br/>")}<br/>${compareTooltip(r)}`
                : "";
            },
          },
          legend,
          toolbox: K().toolboxSave(`promotion_by_year_${eff.window}`),
          graphic: noDataGraphic(!rows.length),
          grid: { top: 30, left: 52, right: 20, bottom: 64 },
          xAxis: { type: "category", data: rows.map((r) => String(r.year)), axisLabel: { fontSize: 11.5, color: "#475874" } },
          yAxis: { type: "value", min: 0, max: 100, name: t("promoAxisRank"), nameTextStyle: { color: "#6C7D99" }, splitLine },
          series: [
            { name: t("promoSeriesPromoted"), type: "bar", barMaxWidth: 22, itemStyle: { color: P.primary }, data: rows.map((r) => r.promoted_mean_pct) },
            {
              name: t("promoSeriesNotPromoted"),
              type: "bar",
              barMaxWidth: 22,
              itemStyle: { color: P.amber },
              data: rows.map((r) => r.not_promoted_mean_pct),
              markLine: typicalLine("yAxis"),
            },
          ],
        },
        true
      );
  }

  function renderScoreJournalChart(scores) {
    const rows = [...((scores.summary || {}).by_journal || [])].reverse();
    K()
      .getChart("chart-promo-score-journal")
      .setOption(
        {
          tooltip: {
            trigger: "axis",
            axisPointer: { type: "shadow" },
            formatter: (items) => {
              const r = rows[items[0].dataIndex];
              return r ? `<strong>${esc(r.journal_name)}</strong><br/>${esc(t("promoSeriesScore"))}: <b>${num(r.mean_score)}</b><br/>n = ${r.n}` : "";
            },
          },
          toolbox: K().toolboxSave("promotion_score_by_journal"),
          graphic: noDataGraphic(!rows.length),
          grid: { top: 18, left: 118, right: 46, bottom: 46 },
          xAxis: { type: "value", min: 0, max: 100, ...K().xAxisTitle(t("promoAxisScore"), 26), splitLine },
          yAxis: { type: "category", data: rows.map((r) => r.journal_code), axisLabel: { fontSize: 11.5, color: "#1A2332" } },
          series: [
            {
              type: "bar",
              barMaxWidth: 16,
              itemStyle: { color: K().PALETTE.teal, borderRadius: [0, 6, 6, 0] },
              label: { show: true, position: "right", fontSize: 11, fontWeight: 700, color: "#0B2253", formatter: (p) => num(p.value) },
              data: rows.map((r) => r.mean_score),
            },
          ],
        },
        true
      );
  }

  function renderScoreTable(scores) {
    const rows = scores.rows || [];
    const connected = scores.attention_source === "altmetric";
    $("#promo-table-count").textContent = t("promoTableCount", K().fmtNum(scores.total || 0));
    $$("#table-promo-scores th[data-sort]").forEach((th) => {
      th.classList.toggle("sorted", th.dataset.sort === st.sort);
      th.dataset.dir = th.dataset.sort === st.sort ? st.dir : "";
    });
    $("#table-promo-scores tbody").innerHTML = rows.length
      ? rows
          .map((r) => {
            const c = r.components || {};
            const altTip = connected ? t("promoMissingAltmetric") : t("promoChipAttentionNone");
            return `
              <tr>
                <td>${paperCell(r)}</td>
                <td style="white-space:nowrap">${esc(r.wechat_date || "—")}<div class="promo-paper-meta">${r.lag_days === null ? "" : esc(t("promoLagDays", r.lag_days))}</div></td>
                <td class="num">${scorePill(r.score, r.score_partial)}</td>
                <td class="num">${compCell(c.timeliness, "")}</td>
                <td class="num">${compCell(c.spread, altTip)}</td>
                <td class="num">${compCell(c.attention, altTip)}</td>
                <td class="num">${compCell(c.impact, t("promoMissingImpact"))}${r.impact_window ? `<div class="promo-paper-meta">${esc(t("promoImpactWindow", t(WINDOW_LABEL_KEYS[r.impact_window])))}</div>` : ""}</td>
                <td>${platformChips(r.platforms)}</td>
              </tr>`;
          })
          .join("")
      : `<tr><td colspan="8" class="promo-empty-row">${esc(t("promoNoData"))}</td></tr>`;
    const pages = Math.max(1, Math.ceil((scores.total || 0) / st.pageSize));
    $("#promo-table-page").textContent = t("promoPageInfo", st.page, pages);
    $("#promo-table-prev").disabled = st.page <= 1;
    $("#promo-table-next").disabled = st.page >= pages;
  }

  function renderMethod(eff) {
    $("#promo-method-list").innerHTML = [
      t("promoMethod1"),
      t("promoMethod2", eff.data_through),
      t("promoMethod3"),
      t("promoMethod4"),
      t("promoMethod5"),
      t("promoMethod6"),
    ]
      .map((line) => `<li>${esc(line)}</li>`)
      .join("");
  }

  // ------------------------------------------------------------------ Platforms view (Altmetric)
  async function loadPlatforms() {
    const [data] = await Promise.all([K().apiGet(`${API}/platforms`, K().buildFilterParams()), loadStatus()]);
    st.platforms = data;
    const banner = $("#promo-platforms-empty");
    const active = data.sources_active?.altmetric;
    banner.hidden = !!active;
    if (!active) banner.textContent = st.status?.configured?.altmetric ? t("promoPlatformsEmptySync") : t("promoPlatformsEmptyKey");
    renderPlatformKpis(data);
    renderReachChart(data);
    renderReachYearChart(data);
    renderCompareTable(data);
    renderTopTable(data);
  }

  function renderPlatformKpis(data) {
    const k = data.kpis;
    const fmt = K().fmtNum;
    const on = !!data.sources_active?.altmetric;
    const val = (v) => (on && v !== null && v !== undefined ? v : "—");
    $("#promo-platform-kpis").innerHTML = `
      <div class="kpi-card kpi-card-featured">
        <div class="kpi-label"><span>${esc(t("promoKpiBeyond"))}</span></div>
        <div class="kpi-value">${on && k.with_other_platform_pct !== null ? K().fmtPct(k.with_other_platform_pct) : "—"}</div>
        <div class="kpi-sub">${on ? esc(t("promoKpiBeyondSub", fmt(k.with_other_platform), fmt(k.altmetric_checked))) : esc(t("promoChipAttentionNone"))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("promoKpiAttention"))}</span></div>
        <div class="kpi-value">${val(k.altmetric_median_score === null ? null : num(k.altmetric_median_score))}</div>
        <div class="kpi-sub">${on && k.altmetric_top_score !== null ? esc(t("promoKpiAttentionSub", num(k.altmetric_top_score, 0))) : ""}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("promoKpiSocial"))}</span></div>
        <div class="kpi-value">${val(on ? fmt(k.social_mentions) : null)}</div>
        <div class="kpi-sub">${on ? esc(t("promoKpiSocialSub", fmt(k.x_mentions))) : ""}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("promoKpiNews"))}</span></div>
        <div class="kpi-value">${val(on ? fmt(k.news_mentions + k.policy_mentions) : null)}</div>
        <div class="kpi-sub">${on ? esc(t("promoKpiNewsSub", fmt(k.news_mentions), fmt(k.policy_mentions))) : ""}</div>
      </div>`;
  }

  function renderReachChart(data) {
    const rows = [...(data.platform_reach || [])].reverse();
    const P = K().PALETTE;
    K()
      .getChart("chart-promo-reach")
      .setOption(
        {
          tooltip: {
            trigger: "axis",
            axisPointer: { type: "shadow" },
            formatter: (items) => {
              const r = rows[items[0].dataIndex];
              return r ? `<strong>${esc(r.platform)}</strong><br/>${esc(t("promoAxisPapers"))}: <b>${K().fmtNum(r.papers)}</b>` : "";
            },
          },
          toolbox: K().toolboxSave("promotion_platform_reach"),
          graphic: noDataGraphic(!rows.length),
          grid: { top: 18, left: 104, right: 56, bottom: 46 },
          xAxis: { type: "value", ...K().xAxisTitle(t("promoAxisPapers"), 26), splitLine },
          yAxis: { type: "category", data: rows.map((r) => r.platform), axisLabel: { fontSize: 11.5, color: "#1A2332" } },
          series: [
            {
              type: "bar",
              barMaxWidth: 18,
              label: { show: true, position: "right", fontSize: 11, fontWeight: 700, color: "#0B2253", formatter: (p) => K().fmtNum(p.value) },
              data: rows.map((r) => ({
                value: r.papers,
                itemStyle: { color: r.platform === "WeChat" ? P.teal : P.electric, borderRadius: [0, 6, 6, 0] },
              })),
            },
          ],
        },
        true
      );
  }

  function renderReachYearChart(data) {
    const rows = data.by_year || [];
    const P = K().PALETTE;
    K()
      .getChart("chart-promo-reach-year")
      .setOption(
        {
          tooltip: {
            trigger: "axis",
            axisPointer: { type: "shadow" },
            formatter: (items) => {
              const r = rows[items[0].dataIndex];
              if (!r) return "";
              return `<strong>${r.year}</strong><br/>${esc(t("promoSeriesPromoted"))}: <b>${esc(t("promoTipShare", num(r.promoted_pct), r.promoted_n))}</b><br/>${esc(t("promoSeriesNotPromoted"))}: <b>${esc(t("promoTipShare", num(r.not_promoted_pct), r.not_promoted_n))}</b>`;
            },
          },
          legend,
          toolbox: K().toolboxSave("promotion_reach_by_year"),
          graphic: noDataGraphic(!rows.length),
          grid: { top: 30, left: 52, right: 20, bottom: 64 },
          xAxis: { type: "category", data: rows.map((r) => String(r.year)), axisLabel: { fontSize: 11.5, color: "#475874" } },
          yAxis: { type: "value", min: 0, max: 100, name: t("promoAxisShare"), nameTextStyle: { color: "#6C7D99" }, splitLine },
          series: [
            { name: t("promoSeriesPromoted"), type: "bar", barMaxWidth: 22, itemStyle: { color: P.primary }, data: rows.map((r) => r.promoted_pct) },
            { name: t("promoSeriesNotPromoted"), type: "bar", barMaxWidth: 22, itemStyle: { color: P.amber }, data: rows.map((r) => r.not_promoted_pct) },
          ],
        },
        true
      );
  }

  function renderCompareTable(data) {
    const pv = data.promoted_vs_not || {};
    const row = (label, g) => `
      <tr>
        <td><strong>${esc(label)}</strong></td>
        <td class="num">${K().fmtNum(g.n || 0)}</td>
        <td class="num">${g.with_other_platform_pct === null || g.with_other_platform_pct === undefined ? "—" : K().fmtPct(g.with_other_platform_pct)}</td>
        <td class="num">${num(g.mean_platforms, 2)}</td>
        <td class="num">${num(g.mean_attention)}</td>
        <td class="num">${num(g.attention_rank)}</td>
      </tr>`;
    $("#table-promo-compare tbody").innerHTML = row(t("promoSeriesPromoted"), pv.promoted || {}) + row(t("promoSeriesNotPromoted"), pv.not_promoted || {});
    const c = data.attention_compare || {};
    const note = $("#promo-compare-note");
    if (!data.sources_active?.altmetric) note.textContent = "";
    else if (c.enough_data && c.ci_low !== null) note.textContent = t("promoCompareNote", signed(c.diff_pts), signed(c.ci_low), signed(c.ci_high));
    else note.textContent = t("promoCompareNoteSmall");
  }

  function renderTopTable(data) {
    const rows = data.top_papers || [];
    const wcLabel = { promoted: "promoWcPromoted", not_promoted: "promoWcNot", pending: "promoWcPending" };
    $("#table-promo-top tbody").innerHTML = rows.length
      ? rows
          .map(
            (r) => `
          <tr>
            <td>${paperCell(r)}</td>
            <td><span class="tag tag-${esc(r.wechat_status)}">${esc(t(wcLabel[r.wechat_status] || "promoWcNot"))}</span></td>
            <td class="num">${r.altmetric_url ? `<a href="${esc(r.altmetric_url)}" target="_blank" rel="noopener"><b>${num(r.altmetric_score, 0)}</b></a>` : `<b>${num(r.altmetric_score, 0)}</b>`}</td>
            <td class="num">${r.mendeley ? K().fmtNum(r.mendeley) : "—"}</td>
            <td>${platformChips(r.platforms)}</td>
          </tr>`
          )
          .join("")
      : `<tr><td colspan="5" class="promo-empty-row">${esc(t("promoTopEmpty"))}</td></tr>`;
  }

  // ------------------------------------------------------------------ binding
  function bindOnce() {
    if (st.bound) return;
    st.bound = true;

    $$("#promo-window-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (st.window === btn.dataset.window) return;
        st.window = btn.dataset.window;
        K().markDirty(["promo-effect"]);
        K().rerender();
      });
    });

    $$("#table-promo-scores th[data-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const key = th.dataset.sort;
        if (st.sort === key) st.dir = st.dir === "desc" ? "asc" : "desc";
        else {
          st.sort = key;
          st.dir = "desc";
        }
        st.page = 1;
        reloadScoresOnly();
      });
    });

    $("#promo-table-search").addEventListener("input", (ev) => {
      clearTimeout(st.searchTimer);
      st.searchTimer = setTimeout(() => {
        st.q = ev.target.value.trim();
        st.page = 1;
        reloadScoresOnly();
      }, 280);
    });
    $("#promo-table-prev").addEventListener("click", () => {
      if (st.page > 1) {
        st.page -= 1;
        reloadScoresOnly();
      }
    });
    $("#promo-table-next").addEventListener("click", () => {
      st.page += 1;
      reloadScoresOnly();
    });
  }

  function bindPage() {
    fillWeightInputs();
    $$("#promo-weights input[data-weight]").forEach((inp) => {
      inp.addEventListener("change", () => {
        const w = loadWeights();
        const v = Number(inp.value);
        w[inp.dataset.weight] = Number.isFinite(v) ? Math.max(0, Math.min(100, v)) : DEFAULT_WEIGHTS[inp.dataset.weight];
        saveWeights(w);
        fillWeightInputs();
        onWeightsChanged();
      });
    });
    const reset = $("#promo-weights-reset");
    if (reset) {
      reset.addEventListener("click", () => {
        saveWeights({ ...DEFAULT_WEIGHTS });
        fillWeightInputs();
        onWeightsChanged();
      });
    }
    const refresh = $("#btn-refresh-promo");
    if (refresh) refresh.addEventListener("click", triggerSync);
  }

  document.addEventListener("DOMContentLoaded", bindPage);

  window.Promotion = {
    loadStatus,
    async load(view) {
      bindOnce();
      if (view === "promo-platforms") await loadPlatforms();
      else await loadEffect();
    },
  };
})();
