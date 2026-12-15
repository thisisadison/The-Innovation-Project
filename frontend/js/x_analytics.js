/* X (Twitter) Analytics sub-tab under Promotion. Talks to /api/x-analytics;
   uses DashboardKit & I18N exported by app.js & i18n.js. */

(() => {
  "use strict";

  const API = "/api/x-analytics";

  window.I18N.extend({
    en: {
      subtabPromoX: "X (Twitter)",
      promoXSub: "Account reach, posting cadence efficiency, and post-level traffic from uploaded X Analytics CSV / Excel exports",
      xWin7d: "7D",
      xWin14d: "14D",
      xWin30d: "30D",
      xWin90d: "90D",
      xWinAll: "All",
      btnClear: "Clear",
      xModeManualBadge: "Manual CSV Snapshot",
      xBtnUpload: "↑ Upload X CSV / Excel",
      xBtnUploading: "Uploading...",
      xEmptyTitle: "No X (Twitter) Analytics files uploaded yet",
      xEmptyDesc:
        "Export Content (post-level) and Overview (daily totals) from x.com/i/account_analytics, then upload one or both files here. Overlapping uploads update safely with zero duplicates.",
      xCheckpointNone: "No data uploaded yet — waiting for Content or Overview export",
      xCheckpointAsOf: (asOf, spanStart) => `Data as of ${asOf} · Span: ${spanStart} → ${asOf}`,
      xCheckpointDetail: (cTxt, oTxt) => [cTxt, oTxt].filter(Boolean).join(" · "),
      xContentMeta: (n, dt) => `Content: ${n} posts (uploaded ${dt})`,
      xOverviewMeta: (n, dt) => `Overview: ${n} days (uploaded ${dt})`,
      xUploadOk: (parts) => `Uploaded successfully: ${parts.join(" · ")}`,

      xKpiImpr: "Total Impressions",
      xKpiImprSub: (med, n) =>
        med !== null && med !== undefined ? `Median ${med} views/post (${n} posts in window)` : `${n} days in window`,
      xKpiEng: "Engagements & Reposts",
      xKpiEngSub: (rate, rep, bm) => `${rate}% eng. rate · ${rep} reposts · ${bm} bookmarks`,
      xKpiUrl: "Outbound URL Clicks",
      xKpiUrlSub: (ctr, posts) => `${ctr}% click-through rate across ${posts} Content posts`,
      xKpiFollows: "Net Follower Growth",
      xKpiFollowsSub: (nf, uf) =>
        nf !== null && nf !== undefined ? `+${nf} new follows · −${uf} unfollows` : "Upload Overview CSV for daily unfollows",

      xCardTimelineTitle: "Daily Account Reach, Posting Volume & Follower Growth",
      xCardTimelineDesc: "Exact daily totals from X Analytics Overview export — exposes reach drops, viral spikes, and posting bursts",
      xSegReachPosts: "Reach & Posts",
      xSegFollowers: "Follower Growth",
      xCardCadenceTitle: "Posting Cadence Efficiency",
      xCardCadenceDesc: "Median daily impressions vs. median impressions per post grouped by daily post volume",
      xCardWeekdayTitle: "Day-of-Week Performance (Mon–Sun)",
      xCardWeekdayDesc: "Median daily impressions and engagement rate % by day of week",
      xSeriesDailyImpr: "Daily Impressions",
      xSeriesPostsCreated: "Posts Published",
      xSeriesNetFollows: "Net Follows",
      xSeriesNewFollows: "New Follows",
      xSeriesUnfollows: "Unfollows",
      xSeriesMedDailyImpr: "Median Daily Views",
      xSeriesMedPerPost: "Median Views / Post",
      xSeriesMedEngRate: "Median Eng. Rate %",
      xAxisDay: "Date",
      xAxisDailyPosts: "Posts / Day",
      xAxisImpressions: "Impressions",
      xAxisEngRate: "Eng. Rate %",
      xAxisFollows: "Followers / Day",
      xCadenceBucketFmt: (b, d) => (b === "0" ? `0 posts (${d}d)` : `${b} posts/d (${d}d)`),
      xNoOverviewMsg: "Upload an X Analytics Overview CSV for daily & weekday trends",

      xCardPostsTitle: "X Post Explorer",
      xCardPostsDesc: "Exact post-level metrics from Content export (20 per page)",
      xPostsShowing: (shown, total, s, e) => `Showing ${shown} of ${total} posts (${s} → ${e})`,
      xSearchPh: "Search post text...",
      xSortImpr: "Sort: Impressions",
      xSortEng: "Sort: Engagements",
      xSortReposts: "Sort: Reposts",
      xSortBookmarks: "Sort: Bookmarks",
      xSortUrl: "Sort: URL Clicks",
      xSortDate: "Sort: Newest",
      thDate: "Date",
      xThPost: "Post",
      xThImpressions: "Views",
      xThEngagements: "Engagements",
      xThReposts: "Reposts",
      xThBookmarks: "Bookmarks",
      xThUrlClicks: "URL Clicks",
      xOpenPost: "Open on X ↗",
      xTagTruncated: "CSV truncated",
      xTagTruncatedTip: "X's CSV cuts long post text around 280 chars; trailing hashtags/DOI may be clipped.",
      xEmptyPosts: "No X posts in this window — upload Content CSV or widen the date filter.",

      xRoadmapTitle: "What X API v2 Unlocks Next (~$10–$20 Prepaid Credit)",
      xRoadmapDesc: (truncN, totalN) =>
        truncN > 0
          ? `Notice: ${truncN} of ${totalN} Content posts in this window appear truncated by X's CSV export (~280-char cutoff). Items below are intentionally excluded until X API v2 is connected so zero incomplete rankings are shown.`
          : "Items below require full untruncated API access and are intentionally excluded from CSV mode to preserve 100% metric accuracy.",
      xRmTagTitle: "1. Complete Hashtag & Global Trend Tracking",
      xRmTagDesc:
        "X's CSV cuts long posts around 280 chars — stripping trailing #hashtags even on top-performing posts. API v2 returns full untruncated text plus 7-day global hashtag counts ($0.005/query).",
      xRmDoiTitle: "2. Full Journal & DOI-to-Citation Attribution",
      xRmDoiDesc:
        "Shortened doi.org/… links in CSV cannot safely link back to individual papers or journals. API v2 expands full URLs so X reach can be paired directly with OpenAlex citations.",
      xRmAutoTitle: "3. Zero-Touch Daily Sync & Sister Accounts",
      xRmAutoDesc:
        "Replaces manual CSV exports and automatically monitors sister handles (@Innov_Medicine, @Innov_Geosci, etc.) inside the existing SQLite schema.",
    },
    zh: {
      subtabPromoX: "X (Twitter)",
      promoXSub: "基于手动上传的 X Analytics CSV / Excel 导出数据，展示账号曝光、发帖效率与单帖引流表现",
      xWin7d: "近7天",
      xWin14d: "近14天",
      xWin30d: "近30天",
      xWin90d: "近90天",
      xWinAll: "全部",
      btnClear: "清除",
      xModeManualBadge: "手动 CSV 快照",
      xBtnUpload: "↑ 上传 X CSV / Excel",
      xBtnUploading: "上传解析中...",
      xEmptyTitle: "尚未上传 X (Twitter) 分析数据",
      xEmptyDesc:
        "请从 x.com/i/account_analytics 导出 Content（单帖明细）与 Overview（每日汇总）文件并在此上传；支持重复增量上传，自动去重更新。",
      xCheckpointNone: "暂无数据 — 请上传 X Analytics 的 Content 或 Overview 文件",
      xCheckpointAsOf: (asOf, spanStart) => `数据截至 ${asOf} · 覆盖区间：${spanStart} → ${asOf}`,
      xCheckpointDetail: (cTxt, oTxt) => [cTxt, oTxt].filter(Boolean).join(" · "),
      xContentMeta: (n, dt) => `单帖明细：${n} 条（上传于 ${dt}）`,
      xOverviewMeta: (n, dt) => `每日汇总：${n} 天（上传于 ${dt}）`,
      xUploadOk: (parts) => `上传成功：${parts.join(" · ")}`,

      xKpiImpr: "总曝光量 (Impressions)",
      xKpiImprSub: (med, n) =>
        med !== null && med !== undefined ? `单帖中位数 ${med} 次浏览（窗口内 ${n} 条帖）` : `统计窗口共 ${n} 天`,
      xKpiEng: "总互动与转发",
      xKpiEngSub: (rate, rep, bm) => `互动率 ${rate}% · ${rep} 转发 · ${bm} 收藏`,
      xKpiUrl: "外链点击数 (URL Clicks)",
      xKpiUrlSub: (ctr, posts) => `点击率 ${ctr}%（统计自 ${posts} 条单帖明细）`,
      xKpiFollows: "净增关注数",
      xKpiFollowsSub: (nf, uf) =>
        nf !== null && nf !== undefined ? `新增 +${nf} · 取关 −${uf}` : "请上传 Overview CSV 以查看每日净增关注",

      xCardTimelineTitle: "每日曝光、发帖量与关注增长趋势",
      xCardTimelineDesc: "源自 X Analytics Overview 精确每日汇总 — 直观定位曝光下滑、爆款峰值与密集发帖期",
      xSegReachPosts: "曝光与发帖量",
      xSegFollowers: "关注增长",
      xCardCadenceTitle: "每日发帖频率与单帖效率",
      xCardCadenceDesc: "按日均发帖量分组，对比总曝光中位数与篇均曝光中位数",
      xCardWeekdayTitle: "星期分布表现（周一至周日）",
      xCardWeekdayDesc: "按星期统计每日曝光中位数与互动率中位数",
      xSeriesDailyImpr: "日曝光量",
      xSeriesPostsCreated: "当日发帖数",
      xSeriesNetFollows: "净增关注",
      xSeriesNewFollows: "新增关注",
      xSeriesUnfollows: "取消关注",
      xSeriesMedDailyImpr: "日曝光中位数",
      xSeriesMedPerPost: "篇均曝光中位数",
      xSeriesMedEngRate: "互动率中位数 %",
      xAxisDay: "日期",
      xAxisDailyPosts: "单日发帖数",
      xAxisImpressions: "曝光量",
      xAxisEngRate: "互动率 %",
      xAxisFollows: "每日关注变化",
      xCadenceBucketFmt: (b, d) => (b === "0" ? `0 帖 (${d}天)` : `${b} 帖/天 (${d}天)`),
      xNoOverviewMsg: "请上传 X Analytics Overview CSV 以查看每日趋势与星期分析",

      xCardPostsTitle: "X 单帖浏览与互动明细",
      xCardPostsDesc: "源自 Content 导出文件的精确单帖指标（每页 20 条）",
      xPostsShowing: (shown, total, s, e) => `显示 ${shown} / 共 ${total} 条帖子（${s} → ${e}）`,
      xSearchPh: "搜索帖子正文...",
      xSortImpr: "排序：曝光最高",
      xSortEng: "排序：互动最多",
      xSortReposts: "排序：转发最多",
      xSortBookmarks: "排序：收藏最多",
      xSortUrl: "排序：外链点击",
      xSortDate: "排序：最新发布",
      thDate: "日期",
      xThPost: "帖子内容",
      xThImpressions: "曝光",
      xThEngagements: "互动",
      xThReposts: "转发",
      xThBookmarks: "收藏",
      xThUrlClicks: "外链点击",
      xOpenPost: "查看原帖 ↗",
      xTagTruncated: "CSV 截断",
      xTagTruncatedTip: "X 导出的 CSV 会在约 280 字符处截断长帖正文，末尾 #标签 或 DOI 可能被裁剪。",
      xEmptyPosts: "当前时间范围暂无帖子明细 — 请上传 Content CSV 或放宽日期筛选。",

      xRoadmapTitle: "接入 X API v2 后可解锁的能力（约 $10–$20 预付额度）",
      xRoadmapDesc: (truncN, totalN) =>
        truncN > 0
          ? `实测提示：当前窗口 ${totalN} 条帖子中有 ${truncN} 条被 CSV 截断（约 280 字符上限）。为保证数据绝对准确，以下需完整文本或全局接口的功能暂不基于残缺 CSV 硬算。`
          : "以下功能依赖完整未截断正文与 X 全局接口，暂不在 CSV 模式下强行推算，以确保全部指标 100% 严谨可靠。",
      xRmTagTitle: "1. 完整 #标签排名与全站热度追踪",
      xRmTagDesc:
        "X CSV 会在 280 字符处截断长帖正文，导致末尾 #标签 丢失；API v2 可获取完整正文及全球 7 天标签趋势计数（约 $0.005/次查询）。",
      xRmDoiTitle: "2. 完整期刊归因与 DOI → 引文打通",
      xRmDoiDesc:
        "CSV 中被截断的 doi.org/… 短链无法安全关联单篇论文与子刊；API v2 返回完整展开链接，可直接串联 OpenAlex 引文效果。",
      xRmAutoTitle: "3. 自动每日同步与子刊矩阵监控",
      xRmAutoDesc:
        "替代手动导出上传，并可直接纳入 @Innov_Medicine、@Innov_Geosci 等子刊矩阵账号，无缝沿用现有 SQLite 表结构。",
    },
  });

  const st = {
    window: "30d",
    dateFrom: "",
    dateTo: "",
    q: "",
    sortBy: "impressions",
    page: 1,
    pageSize: 20,
    timelineMode: "reach",
    data: null,
    bound: false,
  };

  const K = () => window.DashboardKit;
  const t = (key, ...args) => window.I18N.t(key, ...args);
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (v) => K().esc(v);
  const isZh = () => window.I18N.lang === "zh";

  function formatUtc(raw) {
    if (!raw) return "—";
    const d = new Date(String(raw).replace(" ", "T") + "Z");
    if (Number.isNaN(d.getTime())) return raw;
    return d.toLocaleString(isZh() ? "zh-CN" : "en-US", {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function noDataGraphic(show, labelKey = "xNoOverviewMsg") {
    return show
      ? [{ type: "text", left: "center", top: "middle", style: { text: t(labelKey), fill: "#94a3b8", fontSize: 13 } }]
      : [];
  }

  function renderCheckpoint(status) {
    const primary = $("#x-checkpoint-primary");
    const sub = $("#x-checkpoint-sub");
    if (!status || !status.has_any) {
      primary.textContent = t("xCheckpointNone");
      sub.textContent = "";
      return;
    }
    primary.textContent = t("xCheckpointAsOf", status.data_as_of, status.data_span_start);
    const cMeta = status.content?.count
      ? t("xContentMeta", K().fmtNum(status.content.count), formatUtc(status.content.last_imported_at))
      : null;
    const oMeta = status.overview?.count
      ? t("xOverviewMeta", K().fmtNum(status.overview.count), formatUtc(status.overview.last_imported_at))
      : null;
    sub.textContent = t("xCheckpointDetail", cMeta, oMeta);
  }

  function renderKpis(data) {
    const k = data.kpis || {};
    const nf = k.net_follows;
    const nfDisplay =
      nf === null || nf === undefined ? "—" : `${nf >= 0 ? "+" : ""}${K().fmtNum(nf)}`;
    const medPost =
      k.median_impressions_per_post !== null && k.median_impressions_per_post !== undefined
        ? K().fmtNum(k.median_impressions_per_post)
        : null;

    $("#x-kpis").innerHTML = `
      <div class="kpi-card kpi-card-featured">
        <div class="kpi-label"><span>${esc(t("xKpiImpr"))}</span><span class="kpi-chip chip-blue">${esc(data.range.start || "")} → ${esc(data.range.end || "")}</span></div>
        <div class="kpi-value">${K().fmtNum(k.total_impressions || 0)}</div>
        <div class="kpi-sub">${esc(t("xKpiImprSub", medPost, K().fmtNum(medPost !== null ? k.posts_in_window : k.overview_days || 0)))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("xKpiEng"))}</span><span class="kpi-chip">${K().fmtPct(k.engagement_rate_pct || 0)}</span></div>
        <div class="kpi-value">${K().fmtNum(k.total_engagements || 0)}</div>
        <div class="kpi-sub">${esc(t("xKpiEngSub", (k.engagement_rate_pct || 0).toFixed(2), K().fmtNum(k.total_reposts || 0), K().fmtNum(k.total_bookmarks || 0)))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("xKpiUrl"))}</span><span class="kpi-chip chip-sky">${(k.url_ctr_pct || 0).toFixed(2)}%</span></div>
        <div class="kpi-value">${K().fmtNum(k.total_url_clicks || 0)}</div>
        <div class="kpi-sub">${esc(t("xKpiUrlSub", (k.url_ctr_pct || 0).toFixed(2), K().fmtNum(k.posts_in_window || 0)))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("xKpiFollows"))}</span><span class="kpi-chip ${nf !== null && nf < 0 ? "chip-rose" : "chip-teal"}">${esc(k.totals_source === "overview" ? "Overview" : "Content")}</span></div>
        <div class="kpi-value">${esc(nfDisplay)}</div>
        <div class="kpi-sub">${esc(t("xKpiFollowsSub", k.new_follows !== null && k.new_follows !== undefined ? K().fmtNum(k.new_follows) : null, k.unfollows !== null && k.unfollows !== undefined ? K().fmtNum(k.unfollows) : null))}</div>
      </div>
    `;
  }

  function renderTimelineChart(data) {
    const rows = data.daily_series || [];
    const P = K().PALETTE;
    const isFollow = st.timelineMode === "followers";
    const splitLine = { lineStyle: { color: "#EEF3FA" } };

    if (!rows.length) {
      K()
        .getChart("chart-x-timeline")
        .setOption({ graphic: noDataGraphic(true), xAxis: { show: false }, yAxis: { show: false }, series: [] }, true);
      return;
    }

    const dates = rows.map((r) => r.date);
    const series = isFollow
      ? [
          {
            name: t("xSeriesNewFollows"),
            type: "bar",
            stack: "f",
            barMaxWidth: 16,
            itemStyle: { color: P.teal, borderRadius: [4, 4, 0, 0] },
            data: rows.map((r) => r.new_follows),
          },
          {
            name: t("xSeriesUnfollows"),
            type: "bar",
            stack: "f",
            barMaxWidth: 16,
            itemStyle: { color: "#E11D48", borderRadius: [0, 0, 4, 4] },
            data: rows.map((r) => -r.unfollows),
          },
          {
            name: t("xSeriesNetFollows"),
            type: "line",
            smooth: 0.25,
            symbolSize: 4,
            lineStyle: { width: 2.5, color: P.navy },
            itemStyle: { color: P.navy },
            data: rows.map((r) => r.net_follows),
          },
        ]
      : [
          {
            name: t("xSeriesDailyImpr"),
            type: "line",
            yAxisIndex: 0,
            smooth: 0.25,
            symbolSize: 4,
            lineStyle: { width: 2.5, color: P.navy },
            itemStyle: { color: P.navy },
            areaStyle: { color: "rgba(37, 99, 235, 0.10)" },
            data: rows.map((r) => r.impressions),
          },
          {
            name: t("xSeriesPostsCreated"),
            type: "bar",
            yAxisIndex: 1,
            barMaxWidth: 14,
            itemStyle: { color: "rgba(14, 165, 233, 0.45)", borderRadius: [3, 3, 0, 0] },
            data: rows.map((r) => r.posts_created),
          },
        ];

    const yAxis = isFollow
      ? [{ type: "value", name: t("xAxisFollows"), splitLine, axisLabel: { color: "#6C7D99" } }]
      : [
          { type: "value", name: t("xAxisImpressions"), splitLine, axisLabel: { color: "#6C7D99" } },
          {
            type: "value",
            name: t("xSeriesPostsCreated"),
            position: "right",
            splitLine: { show: false },
            axisLabel: { color: "#6C7D99" },
          },
        ];

    K()
      .getChart("chart-x-timeline")
      .setOption(
        {
          tooltip: { trigger: "axis" },
          legend: { bottom: 0, itemWidth: 14, itemHeight: 10, textStyle: { fontSize: 11.5, color: "#475874" } },
          toolbox: K().toolboxSave(`x_timeline_${st.timelineMode}`),
          graphic: [],
          grid: { top: 34, left: 60, right: isFollow ? 24 : 52, bottom: 64 },
          xAxis: {
            type: "category",
            data: dates,
            ...K().xAxisTitle(t("xAxisDay"), 26),
            axisLabel: { color: "#6C7D99", fontSize: 11 },
            axisLine: { lineStyle: { color: "#D6E2F5" } },
          },
          yAxis,
          series,
        },
        true
      );
  }

  function renderCadenceChart(data) {
    const rows = data.cadence_buckets || [];
    const P = K().PALETTE;
    const splitLine = { lineStyle: { color: "#EEF3FA" } };

    if (!rows.length) {
      K()
        .getChart("chart-x-cadence")
        .setOption({ graphic: noDataGraphic(true), xAxis: { show: false }, yAxis: { show: false }, series: [] }, true);
      return;
    }

    K()
      .getChart("chart-x-cadence")
      .setOption(
        {
          tooltip: {
            trigger: "axis",
            axisPointer: { type: "shadow" },
          },
          legend: { bottom: 0, itemWidth: 14, itemHeight: 10, textStyle: { fontSize: 11.5, color: "#475874" } },
          toolbox: K().toolboxSave("x_posting_cadence"),
          graphic: [],
          grid: { top: 32, left: 56, right: 52, bottom: 64 },
          xAxis: {
            type: "category",
            data: rows.map((r) => t("xCadenceBucketFmt", r.bucket, r.days)),
            ...K().xAxisTitle(t("xAxisDailyPosts"), 26),
            axisLabel: { color: "#1A2332", fontSize: 11 },
            axisLine: { lineStyle: { color: "#D6E2F5" } },
          },
          yAxis: [
            { type: "value", name: t("xAxisImpressions"), splitLine, axisLabel: { color: "#6C7D99" } },
            { type: "value", name: t("xSeriesMedPerPost"), position: "right", splitLine: { show: false }, axisLabel: { color: "#6C7D99" } },
          ],
          series: [
            {
              name: t("xSeriesMedDailyImpr"),
              type: "bar",
              yAxisIndex: 0,
              barMaxWidth: 28,
              itemStyle: { color: P.electric, borderRadius: [5, 5, 0, 0] },
              data: rows.map((r) => r.median_impressions ?? 0),
            },
            {
              name: t("xSeriesMedPerPost"),
              type: "line",
              yAxisIndex: 1,
              symbolSize: 8,
              lineStyle: { width: 2.5, color: P.navy },
              itemStyle: { color: P.navy },
              data: rows.map((r) => r.median_per_post ?? 0),
            },
          ],
        },
        true
      );
  }

  function renderWeekdayChart(data) {
    const rows = data.weekday_stats || [];
    const P = K().PALETTE;
    const splitLine = { lineStyle: { color: "#EEF3FA" } };

    if (!rows.length) {
      K()
        .getChart("chart-x-weekday")
        .setOption({ graphic: noDataGraphic(true), xAxis: { show: false }, yAxis: { show: false }, series: [] }, true);
      return;
    }

    K()
      .getChart("chart-x-weekday")
      .setOption(
        {
          tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
          legend: { bottom: 0, itemWidth: 14, itemHeight: 10, textStyle: { fontSize: 11.5, color: "#475874" } },
          toolbox: K().toolboxSave("x_weekday_performance"),
          graphic: [],
          grid: { top: 32, left: 56, right: 52, bottom: 56 },
          xAxis: {
            type: "category",
            data: rows.map((r) => r.label),
            axisLabel: { color: "#1A2332", fontSize: 11.5 },
            axisLine: { lineStyle: { color: "#D6E2F5" } },
          },
          yAxis: [
            { type: "value", name: t("xAxisImpressions"), splitLine, axisLabel: { color: "#6C7D99" } },
            {
              type: "value",
              name: t("xAxisEngRate"),
              position: "right",
              splitLine: { show: false },
              axisLabel: { formatter: "{value}%", color: "#6C7D99" },
            },
          ],
          series: [
            {
              name: t("xSeriesMedDailyImpr"),
              type: "bar",
              yAxisIndex: 0,
              barMaxWidth: 26,
              itemStyle: { color: P.teal, borderRadius: [5, 5, 0, 0] },
              data: rows.map((r) => r.median_impressions),
            },
            {
              name: t("xSeriesMedEngRate"),
              type: "line",
              yAxisIndex: 1,
              symbolSize: 8,
              lineStyle: { width: 2.5, color: "#D97706" },
              itemStyle: { color: "#D97706" },
              data: rows.map((r) => r.median_eng_rate_pct),
            },
          ],
        },
        true
      );
  }

  function renderPostsTable(data) {
    const p = data.posts || { total: 0, page: 1, total_pages: 1, items: [] };
    const items = p.items || [];
    $("#x-posts-page-info").textContent = p.total
      ? `${t("pageInfo", p.page, p.total_pages)} · ${K().fmtNum(p.total)}`
      : t("pageInfo", 1, 1);
    $("#x-posts-prev").disabled = p.page <= 1 || !p.total;
    $("#x-posts-next").disabled = p.page >= p.total_pages || !p.total;
    $("#x-posts-desc").textContent = p.total
      ? t("xPostsShowing", items.length, K().fmtNum(p.total), data.range.start || "", data.range.end || "")
      : t("xCardPostsDesc");

    const tbody = $("#table-x-posts tbody");
    if (!items.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="promo-empty-row">${esc(t("xEmptyPosts"))}</td></tr>`;
      return;
    }

    tbody.innerHTML = items
      .map(
        (r) => `
        <tr>
          <td style="white-space:nowrap">${esc(r.post_date)}</td>
          <td class="x-post-cell">
            <div>${esc(r.post_text)}</div>
            <div>
              ${r.post_link ? `<a class="x-post-link" href="${esc(r.post_link)}" target="_blank" rel="noopener">${esc(t("xOpenPost"))}</a>` : ""}
              ${r.is_truncated ? ` <span class="tag" title="${esc(t("xTagTruncatedTip"))}">${esc(t("xTagTruncated"))}</span>` : ""}
            </div>
          </td>
          <td class="num"><strong>${K().fmtNum(r.impressions)}</strong></td>
          <td class="num">${K().fmtNum(r.engagements)}</td>
          <td class="num">${K().fmtNum(r.reposts)}</td>
          <td class="num">${K().fmtNum(r.bookmarks)}</td>
          <td class="num">${K().fmtNum(r.url_clicks)}</td>
        </tr>`
      )
      .join("");
  }

  function renderRoadmap(data) {
    const k = data.kpis || {};
    $("#x-roadmap-desc").textContent = t(
      "xRoadmapDesc",
      k.truncated_posts_in_window || 0,
      k.posts_in_window || 0
    );
  }

  async function loadDashboard() {
    const params = new URLSearchParams({
      window: st.window,
      sort_by: st.sortBy,
      page: String(st.page),
      page_size: String(st.pageSize),
    });
    if (st.dateFrom) params.set("date_from", st.dateFrom);
    if (st.dateTo) params.set("date_to", st.dateTo);
    if (st.q) params.set("q", st.q);

    const data = await K().apiGet(`${API}/dashboard`, params);
    st.data = data;

    const status = data.status || {};
    renderCheckpoint(status);

    const hasAny = Boolean(status.has_any);
    $("#x-empty-card").hidden = hasAny;
    $("#x-dashboard-body").hidden = !hasAny;
    if (!hasAny) return;

    if (!$("#x-date-from").value && data.range?.start) $("#x-date-from").value = data.range.start;
    if (!$("#x-date-to").value && data.range?.end) $("#x-date-to").value = data.range.end;

    renderKpis(data);
    renderTimelineChart(data);
    renderCadenceChart(data);
    renderWeekdayChart(data);
    renderPostsTable(data);
    renderRoadmap(data);
  }

  async function handleFileUpload(fileList) {
    if (!fileList || !fileList.length) return;
    const btn = $("#btn-x-upload");
    const fb = $("#x-upload-feedback");
    btn.disabled = true;
    btn.textContent = t("xBtnUploading");
    fb.hidden = true;

    const form = new FormData();
    Array.from(fileList).forEach((f) => form.append("files", f));

    try {
      const resp = await fetch(`${API}/upload`, { method: "POST", body: form });
      const payload = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        throw new Error(payload.detail || `HTTP ${resp.status}`);
      }
      const parts = (payload.uploaded || []).map(
        (u) => `${u.dataset_type}: ${K().fmtNum(u.rows_upserted)} (${u.min_date} → ${u.max_date})`
      );
      fb.textContent = t("xUploadOk", parts);
      fb.hidden = false;
      st.page = 1;
      st.dateFrom = "";
      st.dateTo = "";
      $("#x-date-from").value = "";
      $("#x-date-to").value = "";
      $("#x-clear-dates").hidden = true;
      await loadDashboard();
    } catch (err) {
      fb.textContent = String(err.message || err);
      fb.hidden = false;
    } finally {
      btn.disabled = false;
      btn.textContent = t("xBtnUpload");
      $("#x-file-input").value = "";
    }
  }

  function bindOnce() {
    if (st.bound) return;
    st.bound = true;

    const openPicker = () => $("#x-file-input")?.click();
    $("#btn-x-upload")?.addEventListener("click", openPicker);
    $("#btn-x-empty-upload")?.addEventListener("click", openPicker);
    $("#x-file-input")?.addEventListener("change", (e) => handleFileUpload(e.target.files));

    $$("#x-window-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#x-window-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        st.window = btn.dataset.window || "30d";
        st.dateFrom = "";
        st.dateTo = "";
        $("#x-date-from").value = "";
        $("#x-date-to").value = "";
        $("#x-clear-dates").hidden = true;
        st.page = 1;
        loadDashboard();
      });
    });

    const onCustomDate = () => {
      st.dateFrom = $("#x-date-from").value || "";
      st.dateTo = $("#x-date-to").value || "";
      $$("#x-window-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
      $("#x-clear-dates").hidden = !st.dateFrom && !st.dateTo;
      st.page = 1;
      loadDashboard();
    };
    $("#x-date-from")?.addEventListener("change", onCustomDate);
    $("#x-date-to")?.addEventListener("change", onCustomDate);
    $("#x-clear-dates")?.addEventListener("click", () => {
      st.dateFrom = "";
      st.dateTo = "";
      $("#x-date-from").value = "";
      $("#x-date-to").value = "";
      $("#x-clear-dates").hidden = true;
      $$("#x-window-toggle .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.window === st.window));
      st.page = 1;
      loadDashboard();
    });

    $$("#x-timeline-mode .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#x-timeline-mode .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        st.timelineMode = btn.dataset.mode || "reach";
        if (st.data) renderTimelineChart(st.data);
      });
    });

    let searchTimer = null;
    $("#x-post-search")?.addEventListener("input", (e) => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        st.q = e.target.value || "";
        st.page = 1;
        loadDashboard();
      }, 240);
    });

    $("#x-post-sort")?.addEventListener("change", (e) => {
      st.sortBy = e.target.value || "impressions";
      st.page = 1;
      loadDashboard();
    });

    $("#x-posts-prev")?.addEventListener("click", () => {
      if (st.page > 1) {
        st.page -= 1;
        loadDashboard();
      }
    });
    $("#x-posts-next")?.addEventListener("click", () => {
      st.page += 1;
      loadDashboard();
    });
  }

  window.XAnalytics = {
    async load() {
      bindOnce();
      await loadDashboard();
    },
  };
})();
