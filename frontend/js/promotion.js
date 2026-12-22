/* The Innovation — Promotional Effectiveness module. Talks to /api/promotion; mounted by app.js as the
   "promo-effect" and "promo-platforms" views of the Promotional Effectiveness pillar (WeChat stays in app.js).
   Reach beyond WeChat comes only from Altmetric. This module also drives the header's promotion refresh widget. */

(() => {
  "use strict";

  const API = "/api/promotion";
  const WINDOW_LABEL_KEYS = { "3m": "promoWin3m", "6m": "promoWin6m", "1y": "promoWin1y" };

  window.I18N.extend({
    en: {
      subtabPromoEffect: "Effectiveness",
      subtabPromoPlatforms: "Radar & Platforms",
      subtabPromoWechat: "WeChat",
      promoEffectSub: "Do papers promoted on WeChat get cited more than similar papers that weren't?",
      promoPlatformsSub: "Daily live mentions, breaking science headline matches, and all-time platform reach beyond WeChat",
      promoWin3m: "3 months",
      promoWin6m: "6 months",
      promoWin1y: "1 year",

      // Header refresh widget
      promoSyncChecking: "Checking promotion data...",
      promoBtnSync: "Refresh Promotion Data",
      promoBtnSyncing: "Refreshing...",
      promoSyncDone: (dt) => `Promotion data refreshed ${dt}`,
      promoSyncFailedAt: (dt) => `Latest promotion refresh failed ${dt} — click to retry`,
      promoSyncPartialAt: (dt) => `Promotion partially refreshed ${dt} — auto-retry scheduled`,
      promoSyncInterruptedAt: (dt) => `Last promotion refresh interrupted (${dt})`,
      promoNextSync: (dt) => ` · Next auto-sync ${dt}`,
      promoSyncDueSoon: " · Auto-sync due soon",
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
      promoSrcCovered: (n, m) => `${n} of ${m} papers`,
      promoSrcMentioned: (n, m) => `${n} of ${m} papers mentioned`,

      promoWindowMeta: (n, win, through) => `${n} papers have been online for the full ${win}, with citations counted up to ${through}.`,
      promoLeftOut: (parts) => ` Left out: ${parts}.`,
      promoLeftSep: " · ",
      promoLeftLater: (n, win) => `${n} posted on WeChat after the ${win}`,
      promoLeftBlank: (n) => `${n} with a blank WeChat cell`,
      promoLeftPending: (n) => `${n} pending`,
      promoLeftProblems: (n) => `${n} with dates to check (listed below)`,
      promoLeftSmall: (n) => `${n} in groups too small to rank`,

      promoKpiEffect: "Citation Gap",
      promoKpiEffectSub: (win) => `Promoted papers' average citation rank minus not-promoted papers', first ${win} online`,
      promoKpiEffectCi: (lo, hi) => `95% range ${lo} to ${hi}`,
      promoKpiEffectNoData: "Not enough papers to compare",
      promoKpiPts: " pts",
      promoKpiPromoted: "Promoted on WeChat",
      promoKpiNotPromoted: "Not Promoted",
      promoKpiPromotedSub: (n, med) => `Average citation rank · ${n} papers · median ${med} ${med === "1" ? "citation" : "citations"}`,
      promoKpiNotPromotedSub: (n, med) => `Average citation rank · ${n} papers marked NA, / or 无 · median ${med} ${med === "1" ? "citation" : "citations"}`,

      promoCardJournalTitle: "Citation Rank by Journal: Promoted vs Not Promoted",
      promoCardJournalDesc: "Average citation rank (0–100) within each paper's own journal, article group and year. 50 = typical.",
      promoCardTimingTitle: "Does Posting Sooner Help?",
      promoCardTimingDesc: "Promoted papers' average citation rank, by days from going online to the WeChat post. Hover a bar for its 95% range.",
      promoCardYearTitle: "Citation Gap by Online Year",
      promoCardYearDesc: "Average citation rank of promoted and not-promoted papers, by the year they went online",
      promoSeriesPromoted: "Promoted",
      promoSeriesNotPromoted: "Not promoted",
      promoAxisRank: "Avg. citation rank",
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

      promoProblemsTitle: "Papers Left Out: Dates to Check",
      promoProblemsDesc:
        "These papers are left out of every number above until their dates are checked. A paper posted well before its recorded online date either has a wrong WeChat date in the Excel, or was online earlier than public records show (for example as a pre-proof when a press embargo lifted). Check the Excel first.",
      promoProblemsCount: (n, k, win) => `${n} papers in all · ${k} of them online for the full ${win} (the count in the line above)`,
      promoProblemsEmpty: "No date problems in this selection.",
      thPromoPaper: "Paper",
      thPromoWechatCell: "WeChat cell in Excel",
      thPromoOnline: "Online date",
      thPromoProblem: "Problem",
      promoProblem_posted_before_online: (d) => `Posted on WeChat ${d} days before its recorded online date`,
      promoProblem_wechat_future: "WeChat date is in the future",
      promoProblem_wechat_month_only: "WeChat date has a month but no day",
      promoProblem_wechat_unreadable: "WeChat cell isn't a date",
      promoOnlineSrc_openalex: "OpenAlex",
      promoOnlineSrc_crossref: "Crossref DOI registration",
      promoOnlineSrc_issue: "issue date",
      promoOnlineSrc_none: "unknown",

      promoMethodTitle: "How these numbers work",
      promoMethod1:
        "Each period (3 months, 6 months, 1 year) starts on the day the paper went online, so promoted and unpromoted papers run on the same clock. The online date comes from OpenAlex; where OpenAlex only knows the year (almost all sister-journal papers), from the paper's Crossref DOI registration. If that date is later than the paper's issue date, the issue date is used, because a paper is online by the time its issue is out.",
      promoMethod2: (through) =>
        `A paper counts for a period only once the period has fully passed. Citations are counted up to ${through}, two weeks ago, because OpenAlex is still adding the newest ones.`,
      promoMethod3:
        "Citation rank (0–100) is the share of similar papers (same journal, article group and online year) that the paper out-cited, with ties counted as half. 50 = typical. Groups smaller than 8 papers are pooled with other small journals; papers still in a group under 8 aren't ranked.",
      promoMethod4:
        "Promoted = a WeChat date in the Excel no later than the end of the period. Not promoted = NA, \"/\" or 无 in the Excel. A blank cell means nothing was recorded yet, so blank papers are left out, as are pending papers and papers posted after the period ended.",
      promoMethod5:
        "A WeChat post up to 14 days before the recorded online date counts as posting at the same time, because online dates can be a few days off. A bigger gap means the WeChat date is wrong or the paper was online earlier than public records show; either way its periods can't be trusted, so it is left out until checked (see the list above).",
      promoMethod6:
        "Editors choose what to promote, so the gap shows an association, not proof that WeChat caused the extra citations. The 95% range shows how sure the gap is: if it includes 0, the data can't tell the two groups apart.",

      // Platforms tab
      promoPlatformsEmptyKey: "Connect Altmetric to see where papers were shared beyond WeChat: add ALTMETRIC_API_KEY and ALTMETRIC_API_SECRET to .env, restart the server, then click Refresh Promotion Data.",
      promoPlatformsEmptySync: "Altmetric is connected but hasn't checked any papers yet. Click Refresh Promotion Data.",
      promoCardReachTitle: "Where the Papers Were Shared",
      promoCardReachDesc: (n) =>
        `Papers mentioned at least once on each platform. WeChat comes from the Excel; everything else from Altmetric (${n} papers checked). Altmetric counts every post, including posts from the journal's own accounts.`,
      promoAxisPapers: "Papers",
      promoTipReach: (papers, mentions) => `${papers} papers · ${mentions} mentions`,
      promoTopTitle: "Most-Discussed Papers",
      promoTopDesc: "Ranked by Altmetric Attention Score",
      thPromoWechat: "WeChat",
      thPromoAltmetric: "Attention Score",
      thPromoMendeley: "Mendeley Readers",
      thPromoPlatforms: "Platforms",
      tipPromoMendeley: "People who saved the paper in the Mendeley reference manager (via Altmetric), the closest open measure of readership.",
      promoTopEmpty: "No Altmetric mentions yet. Connect Altmetric and refresh the promotion data.",
      promoTopEmptyFilter: "No Altmetric mentions in this filter selection.",
      promoWcPromoted: "Promoted",
      promoWcNot: "Not promoted",
      promoWcPending: "Pending",
      promoWcUnrecorded: "Unrecorded",

      // Live Radar (merged into Radar & Platforms)
      radarKpiMentions: "Live Mentions",
      radarKpiMentionsOther: (n, win) => `${n} in ${win}`,
      radarKpiNews: "News / Blogs / Policy",
      radarKpiNewsSub: "Mentions by news outlets, blogs and policy documents",
      radarKpiUnpromoted: "Buzzing · Not on WeChat",
      radarKpiUnpromotedSub: "Mentioned papers not yet promoted on WeChat",
      radarKpiHeadlines: "News Matches Today",
      radarKpiHeadlinesSub: (raw) => `From ${raw} recent science media headlines`,
      radarMentionsTitle: "Live Mentions Feed",
      radarMentionsDesc: "Timestamped News, X, Blog, Policy & Patent mentions of your papers from Altmetric Explorer",
      radarWin24h: "24h",
      radarWin7d: "7d",
      radarWin30d: "30d",
      radarCatAll: "All",
      radarCatNews: "News",
      radarCatX: "X",
      radarCatSocial: "Blogs & Social",
      radarCatPolicy: "Policy & Patents",
      radarBtnRefresh: "Refresh Radar",
      radarBtnRefreshing: "Refreshing...",
      radarThSource: "Source & Time",
      radarThMention: "Mention",
      radarThPaper: "Your Paper",
      radarMentionsEmpty: "No live mentions in this window/category yet.",
      radarOpenPostX: "View post on X ↗",
      radarOpenMention: "View mention ↗",
      radarHeadlinesTitle: "Breaking Science Headlines vs Your Catalog",
      radarHeadlinesDesc: "Recent stories from Nature, Science News, ScienceDaily, Phys.org, MedicalXpress & MIT Tech Review matched to existing Innovation papers",
      radarAllSources: "All Sources",
      radarMatchedPrefix: "Matched:",
      radarHeadlinesEmpty: "No strong headline matches found yet. Click Refresh Radar to pull the latest feeds.",
      radarCitesShort: (n) => `${n} cites`,
    },
    zh: {
      subtabPromoEffect: "推广成效",
      subtabPromoPlatforms: "实时雷达与平台",
      subtabPromoWechat: "微信推送",
      promoEffectSub: "微信推送过的论文是否比同类未推送论文获得更多引用？",
      promoPlatformsSub: "每日最新外部提及、国际科学新闻热点匹配与全量平台传播分布",
      promoWin3m: "3 个月",
      promoWin6m: "6 个月",
      promoWin1y: "1 年",

      promoSyncChecking: "正在检查推广数据...",
      promoBtnSync: "刷新推广数据",
      promoBtnSyncing: "正在刷新...",
      promoSyncDone: (dt) => `推广数据刷新于 ${dt}`,
      promoSyncFailedAt: (dt) => `最近一次推广数据刷新失败（${dt}）— 点击重试`,
      promoSyncPartialAt: (dt) => `推广数据部分刷新（${dt}）— 将自动重试`,
      promoSyncInterruptedAt: (dt) => `上次推广数据刷新中断（${dt}）`,
      promoNextSync: (dt) => ` · 下次自动同步 ${dt}`,
      promoSyncDueSoon: " · 即将自动同步",
      promoNeverSynced: "推广数据尚未刷新",
      promoSyncRunning: (detail, done, total) => (total ? `${detail}（${done} / ${total}）` : detail),
      promoSyncTip:
        "更新上线日期与带日期的引用（OpenAlex）、DOI 注册日期（Crossref）以及微信以外的提及（Altmetric，需在 .env 中配置 ALTMETRIC_API_KEY 和 ALTMETRIC_API_SECRET）。通常需要几分钟。",

      promoSrcOpenalex: "OpenAlex 引用",
      promoSrcCrossref: "Crossref 日期",
      promoSrcAltmetric: "Altmetric",
      promoSrcNotConnected: "未连接",
      promoSrcNotSynced: "尚未刷新",
      promoSrcCovered: (n, m) => `${m} 篇中 ${n} 篇`,
      promoSrcMentioned: (n, m) => `${m} 篇中 ${n} 篇有提及`,

      promoWindowMeta: (n, win, through) => `${n} 篇论文已满 ${win}观察期，引用统计截至 ${through}。`,
      promoLeftOut: (parts) => `未计入比较：${parts}。`,
      promoLeftSep: "；",
      promoLeftLater: (n, win) => `${n} 篇在 ${win}后才推送`,
      promoLeftBlank: (n) => `${n} 篇微信列为空白`,
      promoLeftPending: (n) => `${n} 篇待推送`,
      promoLeftProblems: (n) => `${n} 篇日期待核对（见下表）`,
      promoLeftSmall: (n) => `${n} 篇所在组太小，无法排名`,

      promoKpiEffect: "引用排名差距",
      promoKpiEffectSub: (win) => `上线后 ${win}内，推送论文与未推送论文的平均引用排名之差`,
      promoKpiEffectCi: (lo, hi) => `95% 区间 ${lo} 至 ${hi}`,
      promoKpiEffectNoData: "论文数量不足，无法比较",
      promoKpiPts: " 分",
      promoKpiPromoted: "已在微信推送",
      promoKpiNotPromoted: "未推送",
      promoKpiPromotedSub: (n, med) => `平均引用排名 · ${n} 篇 · 引用中位数 ${med}`,
      promoKpiNotPromotedSub: (n, med) => `平均引用排名 · ${n} 篇标为 NA、/ 或 无 · 引用中位数 ${med}`,

      promoCardJournalTitle: "各期刊引用排名：推送 vs 未推送",
      promoCardJournalDesc: "在同一期刊、同一文章大类、同一年份内的平均引用排名（0–100），50 为中等水平。",
      promoCardTimingTitle: "推送越早越好吗？",
      promoCardTimingDesc: "按“上线至微信推送”的天数分组，推送论文的平均引用排名。悬停可查看 95% 区间。",
      promoCardYearTitle: "按上线年份看引用排名差距",
      promoCardYearDesc: "按上线年份分组，推送与未推送论文的平均引用排名",
      promoSeriesPromoted: "已推送",
      promoSeriesNotPromoted: "未推送",
      promoAxisRank: "平均引用排名",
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

      promoProblemsTitle: "未计入的论文：日期待核对",
      promoProblemsDesc:
        "以下论文在日期核对前不计入上方任何数字。若论文在记录的上线日期之前很久就已推送，要么 Excel 中的微信日期有误，要么论文实际上线早于公开记录（例如新闻禁发解除时以预印版先行上线）。请先核对 Excel。",
      promoProblemsCount: (n, k, win) => `共 ${n} 篇 · 其中 ${k} 篇已满 ${win}观察期（即上方说明中的数字）`,
      promoProblemsEmpty: "当前筛选下没有日期问题。",
      thPromoPaper: "论文",
      thPromoWechatCell: "Excel 微信列",
      thPromoOnline: "上线日期",
      thPromoProblem: "问题",
      promoProblem_posted_before_online: (d) => `比记录的上线日期早 ${d} 天推送`,
      promoProblem_wechat_future: "微信日期晚于今天",
      promoProblem_wechat_month_only: "微信日期只有年月，没有具体日",
      promoProblem_wechat_unreadable: "微信列不是日期",
      promoOnlineSrc_openalex: "OpenAlex",
      promoOnlineSrc_crossref: "Crossref DOI 注册",
      promoOnlineSrc_issue: "期次日期",
      promoOnlineSrc_none: "未知",

      promoMethodTitle: "指标说明",
      promoMethod1:
        "每个观察期（3 个月、6 个月、1 年）都从论文上线当天开始计算，因此推送与未推送论文使用同一时间起点。上线日期取自 OpenAlex；若 OpenAlex 只有年份（几乎所有子刊论文），则采用 Crossref 的 DOI 注册日期。若该日期晚于论文的期次日期，则改用期次日期，因为期次出版时论文必然已经上线。",
      promoMethod2: (through) => `只有观察期完全结束的论文才计入。引用统计截至 ${through}（两周前），因为 OpenAlex 仍在补录最新引用。`,
      promoMethod3:
        "引用排名（0–100）：在同一期刊、同一文章大类、同一上线年份的论文中，该论文引用数超过的论文所占比例（并列按一半计），50 为中等水平。不足 8 篇的组会与其他小型期刊合并；合并后仍不足 8 篇的论文不参与排名。",
      promoMethod4:
        "已推送：Excel 中的微信日期不晚于观察期结束。未推送：Excel 中标为 NA、“/”或“无”。空白表示尚未记录，因此不计入比较；待推送论文以及观察期结束后才推送的论文也不计入。",
      promoMethod5:
        "因上线日期可能有几天误差，在记录的上线日期前 14 天内推送视为同时推送。差距更大说明微信日期有误，或论文实际上线早于公开记录；无论哪种情况，其观察期都不可靠，因此在核对前不计入比较（见上方列表）。",
      promoMethod6:
        "推送论文由编辑挑选，因此差距反映的是相关性，而非微信推送导致引用增加的证据。95% 区间表示差距的确定程度：若区间包含 0，则数据无法区分两组论文。",

      promoPlatformsEmptyKey: "连接 Altmetric 后即可查看论文在微信以外的传播情况：在 .env 中添加 ALTMETRIC_API_KEY 和 ALTMETRIC_API_SECRET，重启服务器，然后点击“刷新推广数据”。",
      promoPlatformsEmptySync: "Altmetric 已连接，但尚未查询任何论文。请点击“刷新推广数据”。",
      promoCardReachTitle: "论文在哪些平台被分享",
      promoCardReachDesc: (n) =>
        `在各平台至少被提及一次的论文数。微信来自 Excel，其余全部来自 Altmetric（已查询 ${n} 篇）。Altmetric 统计所有发帖，包括期刊自身账号的发帖。`,
      promoAxisPapers: "论文数",
      promoTipReach: (papers, mentions) => `${papers} 篇 · ${mentions} 次提及`,
      promoTopTitle: "讨论最多的论文",
      promoTopDesc: "按 Altmetric 关注度得分排序",
      thPromoWechat: "微信",
      thPromoAltmetric: "关注度得分",
      thPromoMendeley: "Mendeley 读者",
      thPromoPlatforms: "平台",
      tipPromoMendeley: "在 Mendeley 文献管理器中收藏该论文的人数（来自 Altmetric），是最接近阅读量的公开指标。",
      promoTopEmpty: "暂无 Altmetric 提及。请连接 Altmetric 并刷新推广数据。",
      promoTopEmptyFilter: "当前筛选条件下暂无 Altmetric 提及。",
      promoWcPromoted: "已推送",
      promoWcNot: "未推送",
      promoWcPending: "待推送",
      promoWcUnrecorded: "未记录",

      radarKpiMentions: "实时提及",
      radarKpiMentionsOther: (n, win) => `${win} ${n} 次`,
      radarKpiNews: "新闻 / 博客 / 政策",
      radarKpiNewsSub: "新闻媒体、博客与政策文件的提及",
      radarKpiUnpromoted: "正在热议 · 未推微信",
      radarKpiUnpromotedSub: "有外部提及但尚未推送微信的论文",
      radarKpiHeadlines: "今日热点匹配",
      radarKpiHeadlinesSub: (raw) => `从 ${raw} 条最新国际科学新闻中筛选`,
      radarMentionsTitle: "最新外部提及动态",
      radarMentionsDesc: "来自 Altmetric Explorer 的实时新闻、X、博客、政策及专利提及记录",
      radarWin24h: "24小时",
      radarWin7d: "7天",
      radarWin30d: "30天",
      radarCatAll: "全部",
      radarCatNews: "新闻",
      radarCatX: "X",
      radarCatSocial: "博客/社交",
      radarCatPolicy: "政策/专利",
      radarBtnRefresh: "刷新雷达",
      radarBtnRefreshing: "刷新中...",
      radarThSource: "来源与时间",
      radarThMention: "提及内容",
      radarThPaper: "对应本刊论文",
      radarMentionsEmpty: "当前时间窗或分类下暂无实时提及。",
      radarOpenPostX: "在 X 查看原帖 ↗",
      radarOpenMention: "查看来源 ↗",
      radarHeadlinesTitle: "国际科学热点新闻 vs 本刊可借势论文",
      radarHeadlinesDesc: "自动匹配 Nature、Science News、ScienceDaily、Phys.org、MedicalXpress 与 MIT Tech Review 最新报道与本刊已发论文",
      radarAllSources: "全部来源",
      radarMatchedPrefix: "匹配词：",
      radarHeadlinesEmpty: "暂无强匹配热点新闻，可点击“刷新雷达”拉取最新 RSS。",
      radarCitesShort: (n) => `${n} 被引`,
    },
  });

  const st = {
    window: "6m",
    pollTimer: null,
    status: null,
    effect: null,
    platforms: null,
    radar: null,
    radarDays: 7,
    radarCategory: "all",
    radarSource: "all",
    radarPage: 1,
    radarPageSize: 10,
    radarReqSeq: 0,
    topPage: 1,
    topPageSize: 20,
    bound: false,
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
      const failed = run.status === "failed";
      const partial = run.status === "partial";
      const interrupted = run.status === "interrupted";
      const warn = failed || partial || interrupted;
      const stale = K().isSyncStale(run.finished_at);
      dot.className = warn || stale ? "live-dot stale" : "live-dot";
      text.title = run.error_message || "";
      let nextEta = "";
      if (status.auto_sync?.enabled) {
        nextEta = status.auto_sync.next_run_at
          ? t("promoNextSync", formatUtc(status.auto_sync.next_run_at))
          : status.auto_sync.due_soon
            ? t("promoSyncDueSoon")
            : "";
      }
      const lead = failed
        ? t("promoSyncFailedAt", formatUtc(run.finished_at))
        : partial
          ? t("promoSyncPartialAt", formatUtc(run.finished_at))
          : interrupted
            ? t("promoSyncInterruptedAt", formatUtc(run.finished_at))
            : t("promoSyncDone", formatUtc(run.finished_at));
      text.textContent = `${lead}${stale && !warn ? ` · ${t("syncOutOfDate")}` : ""}${nextEta}`;
    } else {
      text.title = "";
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
        c.papers_with_citing_dates ? t("promoSrcCovered", fmt(c.papers_with_citing_dates), fmt(c.catalog_papers)) : t("promoSrcNotSynced")
      ),
      sourceChip(
        "crossref",
        t("promoSrcCrossref"),
        stateOf("crossref", c.crossref_papers > 0),
        c.crossref_papers ? t("promoSrcCovered", fmt(c.crossref_papers), fmt(c.catalog_papers)) : t("promoSrcNotSynced")
      ),
      sourceChip(
        "altmetric",
        t("promoSrcAltmetric"),
        stateOf("altmetric", c.altmetric_checked > 0),
        !cfg.altmetric
          ? t("promoSrcNotConnected")
          : c.altmetric_checked
            ? t("promoSrcMentioned", fmt(c.altmetric_mentioned), fmt(c.catalog_papers))
            : t("promoSrcNotSynced")
      ),
    ].join("");
    // Only problems get a note here; the header widget already says when data was last refreshed
    const issues = running
      ? []
      : Object.values(stages)
          .filter((s) => s.status === "failed" || s.status === "paused" || s.status === "partial")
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
        K().markDirty(["promo-platforms"]);
        if (K().isActiveView("promo-platforms")) K().rerender();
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

  // Groups too small for a reliable comparison are drawn faint, and their tooltip says so
  const dim = (row, color) => ({ color, opacity: row.enough_data ? 1 : 0.4 });
  const smallNote = () => `<br/><span style="color:#D97706">${esc(t("promoTipSmall"))}</span>`;

  function compareTooltip(row) {
    const lines = [t("promoTipN", row.promoted_n, row.not_promoted_n)];
    if (row.diff_pts !== null) lines.push(t("promoTipDiff", signed(row.diff_pts)));
    if (row.ci_low !== null) lines.push(t("promoTipCi", signed(row.ci_low), signed(row.ci_high)));
    return lines.join("<br/>") + (row.enough_data ? "" : smallNote());
  }

  const legend = { bottom: 0, itemWidth: 14, itemHeight: 10, textStyle: { fontSize: 11.5, color: "#475874" } };
  const splitLine = { lineStyle: { color: "#EEF3FA" } };

  // ------------------------------------------------------------------ Effectiveness view
  async function loadEffect() {
    const ep = K().buildFilterParams();
    ep.set("window", st.window);
    const [eff] = await Promise.all([K().apiGet(`${API}/effectiveness`, ep), loadStatus()]);
    st.effect = eff;
    $$("#promo-window-toggle .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.window === st.window));
    renderWindowMeta(eff);
    renderEffectKpis(eff);
    renderJournalChart(eff);
    renderTimingChart(eff);
    renderYearChart(eff);
    renderProblemTable(eff);
    renderMethod(eff);
  }

  function renderWindowMeta(eff) {
    const cov = eff.coverage;
    const fmt = K().fmtNum;
    const win = t(WINDOW_LABEL_KEYS[eff.window]);
    const parts = [
      cov.promoted_later ? t("promoLeftLater", fmt(cov.promoted_later), win) : null,
      cov.blank_wechat ? t("promoLeftBlank", fmt(cov.blank_wechat)) : null,
      cov.pending ? t("promoLeftPending", fmt(cov.pending)) : null,
      cov.date_problems ? t("promoLeftProblems", fmt(cov.date_problems)) : null,
      cov.too_small_to_rank ? t("promoLeftSmall", fmt(cov.too_small_to_rank)) : null,
    ].filter(Boolean);
    $("#promo-window-meta").textContent =
      t("promoWindowMeta", fmt(cov.finished), win, eff.data_through) + (parts.length ? t("promoLeftOut", parts.join(t("promoLeftSep"))) : "");
  }

  function renderEffectKpis(eff) {
    const o = eff.overall;
    const win = t(WINDOW_LABEL_KEYS[eff.window]);
    const chip =
      o.enough_data && o.ci_low !== null
        ? `<span class="kpi-chip ${o.ci_low > 0 ? "chip-blue" : o.ci_high < 0 ? "chip-amber" : "chip-sky"}">${esc(t("promoKpiEffectCi", signed(o.ci_low), signed(o.ci_high)))}</span>`
        : `<span class="kpi-chip chip-amber">${esc(t("promoKpiEffectNoData"))}</span>`;
    $("#promo-effect-kpis").innerHTML = `
      <div class="kpi-card kpi-card-featured" data-tip="${esc(t("promoMethod6"))}">
        <div class="kpi-label"><span>${esc(t("promoKpiEffect"))}<i class="info-dot">i</i></span>${chip}</div>
        <div class="kpi-value">${o.diff_pts === null ? "—" : `${signed(o.diff_pts)}<small>${esc(t("promoKpiPts"))}</small>`}</div>
        <div class="kpi-sub">${esc(t("promoKpiEffectSub", win))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("promoKpiPromoted"))}</span></div>
        <div class="kpi-value">${num(o.promoted_mean_pct)}</div>
        <div class="kpi-sub">${esc(t("promoKpiPromotedSub", K().fmtNum(o.promoted_n), med(o.promoted_cites?.median_cites)))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("promoKpiNotPromoted"))}</span></div>
        <div class="kpi-value">${num(o.not_promoted_mean_pct)}</div>
        <div class="kpi-sub">${esc(t("promoKpiNotPromotedSub", K().fmtNum(o.not_promoted_n), med(o.not_promoted_cites?.median_cites)))}</div>
      </div>`;
  }

  function renderJournalChart(eff) {
    const rows = (eff.by_journal || []).filter((r) => r.promoted_n + r.not_promoted_n > 0).reverse();
    const P = K().PALETTE;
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
    const color = K().PALETTE.electric;
    K()
      .getChart("chart-promo-timing")
      .setOption(
        {
          tooltip: {
            trigger: "axis",
            axisPointer: { type: "shadow" },
            formatter: (items) => {
              const r = rows[items[0].dataIndex];
              if (!r) return "";
              const ci = r.ci_low !== null ? `<br/>${esc(t("promoTipCi", num(r.ci_low), num(r.ci_high)))}` : "";
              return `<strong>${esc(t(`promoBucket_${r.bucket}`))}</strong><br/>${esc(t("promoAxisRank"))}: <b>${num(r.mean_pct)}</b>${ci}<br/>${esc(t("promoTipBucket", r.n, med(r.median_cites)))}${r.enough_data ? "" : smallNote()}`;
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
              itemStyle: { color, borderRadius: [6, 6, 0, 0] },
              label: {
                show: true,
                position: "insideTop",
                fontSize: 11,
                fontWeight: 700,
                color: "#FFFFFF",
                formatter: (p) => (rows[p.dataIndex]?.n ? `n=${rows[p.dataIndex].n}` : ""),
              },
              data: rows.map((r) => ({ value: r.mean_pct, itemStyle: { ...dim(r, color), borderRadius: [6, 6, 0, 0] } })),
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
            {
              name: t("promoSeriesPromoted"),
              type: "bar",
              barMaxWidth: 22,
              itemStyle: { color: P.primary },
              data: rows.map((r) => ({ value: r.promoted_mean_pct, itemStyle: dim(r, P.primary) })),
            },
            {
              name: t("promoSeriesNotPromoted"),
              type: "bar",
              barMaxWidth: 22,
              itemStyle: { color: P.amber },
              data: rows.map((r) => ({ value: r.not_promoted_mean_pct, itemStyle: dim(r, P.amber) })),
              markLine: typicalLine("yAxis"),
            },
          ],
        },
        true
      );
  }

  function problemText(r) {
    if (r.problem === "posted_before_online") return t("promoProblem_posted_before_online", K().fmtNum(Math.abs(r.lag_days)));
    return t(`promoProblem_${r.problem}`);
  }

  function renderProblemTable(eff) {
    const rows = eff.date_problems || [];
    $("#promo-problems-count").textContent = t(
      "promoProblemsCount",
      K().fmtNum(rows.length),
      K().fmtNum(eff.coverage?.date_problems || 0),
      t(WINDOW_LABEL_KEYS[eff.window])
    );
    $("#table-promo-problems tbody").innerHTML = rows.length
      ? rows
          .map(
            (r) => `
          <tr>
            <td>${paperCell({ ...r, online_date: null })}</td>
            <td class="promo-cell-raw">${esc(r.wechat_raw || "—")}</td>
            <td class="promo-cell-tight">${esc(r.online_date || "—")}<div class="promo-paper-meta">${esc(t(`promoOnlineSrc_${r.online_date_source}`))}</div></td>
            <td class="promo-cell-problem">${esc(problemText(r))}</td>
          </tr>`
          )
          .join("")
      : `<tr><td colspan="4" class="promo-empty-row">${esc(t("promoProblemsEmpty"))}</td></tr>`;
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

  // ------------------------------------------------------------------ Radar & Platforms view
  function _radarTypeLabel(postType) {
    const map = {
      msm: "News",
      tweet: "X",
      blog: "Blog",
      bluesky: "Bluesky",
      rdt: "Reddit",
      fbwall: "Facebook",
      linkedin: "LinkedIn",
      weibo: "Weibo",
      policy: "Policy",
      guideline: "Guideline",
      patent: "Patent",
      wikipedia: "Wikipedia",
      video: "Video",
      podcast: "Podcast",
    };
    return map[postType] || (postType ? postType.toUpperCase() : "Other");
  }

  function _wcStatusBadge(status) {
    if (status === "promoted") return `<span class="tag tag-promoted">${esc(t("promoWcPromoted"))}</span>`;
    if (status === "pending") return `<span class="tag tag-pending">${esc(t("promoWcPending"))}</span>`;
    return `<span class="tag tag-not_promoted">${esc(t("promoWcNot"))}</span>`;
  }

  async function loadRadarOnly() {
    const seq = ++st.radarReqSeq;
    const tbody = $("#table-promo-mentions tbody");
    if (tbody) tbody.classList.add("is-loading");
    const p = K().buildFilterParams();
    p.set("days", String(st.radarDays));
    p.set("category", st.radarCategory);
    p.set("source", st.radarSource);
    p.set("page", String(st.radarPage));
    p.set("page_size", String(st.radarPageSize));
    try {
      const radar = await K().apiGet(`${API}/radar`, p);
      if (seq !== st.radarReqSeq) return;
      st.radar = radar;
      renderRadarKpis(radar);
      renderRadarMentions(radar);
      renderRadarHeadlines(radar);
    } finally {
      if (seq === st.radarReqSeq && tbody) tbody.classList.remove("is-loading");
    }
  }

  async function loadPlatforms() {
    const p = K().buildFilterParams();
    const rp = K().buildFilterParams();
    rp.set("days", String(st.radarDays));
    rp.set("category", st.radarCategory);
    rp.set("source", st.radarSource);
    rp.set("page", String(st.radarPage));
    rp.set("page_size", String(st.radarPageSize));

    const [data, radar] = await Promise.all([
      K().apiGet(`${API}/platforms`, p),
      K().apiGet(`${API}/radar`, rp),
      loadStatus(),
    ]);
    st.platforms = data;
    st.radar = radar;

    const banner = $("#promo-platforms-empty");
    const active = data.sources_active?.altmetric;
    banner.hidden = !!active;
    if (!active) banner.textContent = st.status?.configured?.altmetric ? t("promoPlatformsEmptySync") : t("promoPlatformsEmptyKey");

    renderRadarKpis(radar);
    renderRadarMentions(radar);
    renderRadarHeadlines(radar);

    $("#promo-reach-desc").textContent = t("promoCardReachDesc", K().fmtNum(data.altmetric_checked || 0));
    renderReachChart(data);
    st.topPage = 1;
    renderTopTable(data);
  }

  function renderRadarKpis(radar) {
    const el = $("#promo-radar-kpis");
    if (!el) return;
    const k = radar?.kpis || {};
    const rawH = radar?.headlines?.raw_count || 0;
    // The first three cards follow the Mentioned: 24h / 7d / 30d buttons in the top filter bar
    const winKeys = { 1: "radarWin24h", 7: "radarWin7d", 30: "radarWin30d" };
    const days = k.window_days || st.radarDays;
    const byDays = { 1: k.mentions_24h, 7: k.mentions_7d, 30: k.mentions_30d };
    const otherWins = [1, 7, 30]
      .filter((d) => d !== days)
      .map((d) => t("radarKpiMentionsOther", K().fmtNum(byDays[d] || 0), t(winKeys[d])))
      .join(" · ");
    el.innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">${esc(t("radarKpiMentions"))}</div>
        <div class="kpi-value">${K().fmtNum(k.mentions_window || 0)}</div>
        <div class="kpi-sub">${esc(otherWins)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">${esc(t("radarKpiNews"))}</div>
        <div class="kpi-value" style="color:var(--amber);">${K().fmtNum(k.news_policy_window || 0)}</div>
        <div class="kpi-sub">${esc(t("radarKpiNewsSub"))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">${esc(t("radarKpiUnpromoted"))}</div>
        <div class="kpi-value" style="color:var(--blue-primary);">${K().fmtNum(k.buzzing_unpromoted_window || 0)}</div>
        <div class="kpi-sub">${esc(t("radarKpiUnpromotedSub"))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">${esc(t("radarKpiHeadlines"))}</div>
        <div class="kpi-value">${K().fmtNum(k.matched_headlines_count || 0)}</div>
        <div class="kpi-sub">${esc(t("radarKpiHeadlinesSub", K().fmtNum(rawH)))}</div>
      </div>
    `;
  }

  function renderRadarMentions(radar) {
    const tbody = $("#table-promo-mentions tbody");
    const infoEl = $("#radar-mentions-page-info");
    const prevBtn = $("#radar-mentions-prev");
    const nextBtn = $("#radar-mentions-next");
    if (!tbody) return;

    const m = radar?.mentions || { total: 0, page: 1, total_pages: 1, items: [] };
    st.radarPage = m.page || 1;
    if (infoEl) infoEl.textContent = `${t("pageInfo", m.page || 1, m.total_pages || 1)} · ${K().fmtNum(m.total || 0)}`;
    if (prevBtn) prevBtn.disabled = (m.page || 1) <= 1;
    if (nextBtn) nextBtn.disabled = (m.page || 1) >= (m.total_pages || 1);

    if (!m.items || !m.items.length) {
      tbody.innerHTML = `<tr><td colspan="4" class="promo-empty-row">${esc(t("radarMentionsEmpty"))}</td></tr>`;
      return;
    }

    tbody.innerHTML = m.items
      .map((r) => {
        const typeLbl = _radarTypeLabel(r.post_type);
        const rawText = r.title || r.summary || (r.post_type === "tweet" ? t("radarOpenPostX") : t("radarOpenMention"));
        const mentionHtml = r.url
          ? `<a class="radar-mention-link" href="${esc(r.url)}" target="_blank" rel="noopener">${esc(rawText)}</a>`
          : `<span class="radar-mention-link">${esc(rawText)}</span>`;
        const metaParts = [];
        if (r.author_name) metaParts.push(`<span>${esc(r.author_name)}</span>`);
        if (r.sentiment) metaParts.push(`<span class="radar-sentiment-pill">${esc(r.sentiment)}</span>`);
        const doiUrl = r.doi ? `https://doi.org/${r.doi}` : null;
        const paperTitleHtml = doiUrl
          ? `<a href="${esc(doiUrl)}" target="_blank" rel="noopener">${esc(r.paper_title || r.doi)}</a>`
          : esc(r.paper_title || "—");
        return `
          <tr>
            <td>
              <span class="radar-mention-pill cat-${esc(r.category || "other")}">${esc(typeLbl)}</span>
              <div class="radar-time-sub">${esc(formatUtc(r.posted_on))}</div>
            </td>
            <td>
              ${mentionHtml}
              ${metaParts.length ? `<div class="radar-mention-meta">${metaParts.join("")}</div>` : ""}
            </td>
            <td>
              <div class="radar-paper-ref">
                <span class="journal-badge ${r.is_flagship ? "flagship" : ""}" style="font-size:10px;padding:1px 6px;">${esc(r.journal_code || "—")}</span>
                <div>${paperTitleHtml}</div>
              </div>
            </td>
            <td>${_wcStatusBadge(r.wechat_status)}</td>
          </tr>
        `;
      })
      .join("");
  }

  function renderRadarHeadlines(radar) {
    const listEl = $("#promo-headlines-list");
    const selEl = $("#promo-headlines-source");
    if (!listEl) return;

    const hData = radar?.headlines || { available_sources: [], items: [] };
    if (selEl) {
      const cur = st.radarSource || "all";
      const opts = [
        `<option value="all">${esc(t("radarAllSources"))} (${K().fmtNum(hData.total_all || 0)})</option>`,
        ...(hData.available_sources || []).map(
          (s) => `<option value="${esc(s.key)}">${esc(s.name)} (${K().fmtNum(s.count)})</option>`
        ),
      ];
      selEl.innerHTML = opts.join("");
      selEl.value = (hData.available_sources || []).some((s) => s.key === cur) ? cur : "all";
    }

    const items = hData.items || [];
    if (!items.length) {
      listEl.innerHTML = `<div class="promo-empty-row" style="padding:24px;text-align:center;">${esc(t("radarHeadlinesEmpty"))}</div>`;
      return;
    }

    listEl.innerHTML = `<div class="radar-headlines-grid">${items
      .map((h) => {
        const chips = (h.matched_terms || [])
          .map((term) => `<span class="radar-match-chip">${esc(term)}</span>`)
          .join("");
        const papersHtml = (h.papers || [])
          .map((p) => {
            const yr = p.issue_date ? String(p.issue_date).slice(0, 4) : "—";
            const doiUrl = p.doi ? `https://doi.org/${p.doi}` : null;
            return `
              <div class="radar-paper-match-row">
                <div class="radar-paper-match-left">
                  <span class="journal-badge ${p.is_flagship ? "flagship" : ""}" style="font-size:10px;padding:1px 6px;">${esc(p.journal_code)}</span>
                  ${doiUrl ? `<a href="${esc(doiUrl)}" target="_blank" rel="noopener">${esc(p.title)}</a>` : `<span>${esc(p.title)}</span>`}
                </div>
                <div class="radar-paper-match-right">
                  <span>${esc(yr)}</span>
                  <span>·</span>
                  <span>${esc(t("radarCitesShort", K().fmtNum(p.cited_by_count || 0)))}</span>
                  ${_wcStatusBadge(p.wechat_status)}
                </div>
              </div>
            `;
          })
          .join("");
        return `
          <div class="radar-headline-card">
            <div class="radar-headline-top">
              <a class="radar-headline-title" href="${esc(h.url)}" target="_blank" rel="noopener">${esc(h.title)}</a>
            </div>
            <div class="radar-headline-meta">
              <span class="radar-source-badge">${esc(h.source_name)}</span>
              <span>${esc(formatUtc(h.published_at))}</span>
              ${chips ? `<span>·</span><span>${esc(t("radarMatchedPrefix"))}</span>${chips}` : ""}
            </div>
            <div class="radar-paper-matches">${papersHtml}</div>
          </div>
        `;
      })
      .join("")}</div>`;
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
              return r ? `<strong>${esc(r.platform)}</strong><br/>${esc(t("promoTipReach", K().fmtNum(r.papers), K().fmtNum(r.mentions)))}` : "";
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

  function renderTopTable(data) {
    const rows = data?.top_papers || [];
    const wcLabel = { promoted: "promoWcPromoted", not_promoted: "promoWcNot", pending: "promoWcPending" };
    const prevBtn = $("#promo-top-prev");
    const nextBtn = $("#promo-top-next");
    const infoEl = $("#promo-top-page-info");

    if (!rows.length) {
      if (infoEl) infoEl.textContent = t("pageInfo", 1, 1);
      if (prevBtn) prevBtn.disabled = true;
      if (nextBtn) nextBtn.disabled = true;
      $("#table-promo-top tbody").innerHTML = `<tr><td colspan="5" class="promo-empty-row">${esc(data?.sources_active?.altmetric ? t("promoTopEmptyFilter") : t("promoTopEmpty"))}</td></tr>`;
      return;
    }

    const total = rows.length;
    const totalPages = Math.max(1, Math.ceil(total / st.topPageSize));
    const curPage = Math.max(1, Math.min(st.topPage || 1, totalPages));
    st.topPage = curPage;
    if (infoEl) infoEl.textContent = `${t("pageInfo", curPage, totalPages)} · ${K().fmtNum(total)}`;
    if (prevBtn) prevBtn.disabled = curPage <= 1;
    if (nextBtn) nextBtn.disabled = curPage >= totalPages;

    const start = (curPage - 1) * st.topPageSize;
    const pageRows = rows.slice(start, start + st.topPageSize);

    $("#table-promo-top tbody").innerHTML = pageRows
      .map(
        (r) => {
          const badgeHtml = r.wechat_blank
            ? `<span class="tag">${esc(t("promoWcUnrecorded"))}</span>`
            : `<span class="tag tag-${esc(r.wechat_status)}">${esc(t(wcLabel[r.wechat_status] || "promoWcNot"))}</span>`;
          return `
          <tr>
            <td>${paperCell(r)}</td>
            <td>${badgeHtml}</td>
            <td class="num">${r.altmetric_url ? `<a href="${esc(r.altmetric_url)}" target="_blank" rel="noopener"><b>${num(r.altmetric_score, 0)}</b></a>` : `<b>${num(r.altmetric_score, 0)}</b>`}</td>
            <td class="num">${r.mendeley ? K().fmtNum(r.mendeley) : "—"}</td>
            <td>${platformChips(r.platforms)}</td>
          </tr>`;
        }
      )
      .join("");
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
    const topPrev = $("#promo-top-prev");
    const topNext = $("#promo-top-next");
    if (topPrev) {
      topPrev.addEventListener("click", () => {
        if (st.topPage > 1) {
          st.topPage -= 1;
          if (st.platforms) renderTopTable(st.platforms);
        }
      });
    }
    if (topNext) {
      topNext.addEventListener("click", () => {
        st.topPage += 1;
        if (st.platforms) renderTopTable(st.platforms);
      });
    }
    $$("#promo-mentions-days .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const d = Number(btn.dataset.days) || 7;
        if (st.radarDays === d) return;
        st.radarDays = d;
        st.radarPage = 1;
        $$("#promo-mentions-days .seg-btn").forEach((b) => b.classList.toggle("active", Number(b.dataset.days) === d));
        loadRadarOnly();
      });
    });
    $$("#promo-mentions-cat .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const c = btn.dataset.cat || "all";
        if (st.radarCategory === c) return;
        st.radarCategory = c;
        st.radarPage = 1;
        $$("#promo-mentions-cat .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.cat === c));
        loadRadarOnly();
      });
    });
    const mPrev = $("#radar-mentions-prev");
    const mNext = $("#radar-mentions-next");
    if (mPrev) {
      mPrev.addEventListener("click", () => {
        if (st.radarPage > 1) {
          st.radarPage -= 1;
          loadRadarOnly();
        }
      });
    }
    if (mNext) {
      mNext.addEventListener("click", () => {
        st.radarPage += 1;
        loadRadarOnly();
      });
    }
    const hSrc = $("#promo-headlines-source");
    if (hSrc) {
      hSrc.addEventListener("change", (e) => {
        st.radarSource = e.target.value || "all";
        loadRadarOnly();
      });
    }
    const refreshRadarBtn = $("#btn-refresh-radar");
    if (refreshRadarBtn) {
      refreshRadarBtn.addEventListener("click", async () => {
        refreshRadarBtn.disabled = true;
        const orig = refreshRadarBtn.textContent;
        refreshRadarBtn.textContent = t("radarBtnRefreshing");
        try {
          const res = await fetch(`${API}/radar/refresh`, { method: "POST" });
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          st.radarPage = 1;
          await loadRadarOnly();
        } catch (err) {
          console.error("Radar refresh failed:", err);
        } finally {
          refreshRadarBtn.textContent = t("radarBtnRefresh") || orig;
          refreshRadarBtn.disabled = false;
        }
      });
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const refresh = $("#btn-refresh-promo");
    if (refresh) refresh.addEventListener("click", triggerSync);
  });

  window.Promotion = {
    loadStatus,
    async load(view) {
      bindOnce();
      if (view === "promo-platforms") await loadPlatforms();
    },
  };
})();
