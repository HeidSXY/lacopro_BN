(function () {
    const state = {
        summary: null,
        timeline: [],
        performance: null,
        chain: null,
        charts: [],
        renderer: null,
        scene: null,
        camera: null,
        tooltip: null,
        tooltipPositioner: null,
        meshes: [],
        animationFrame: null,
        locale: 'en',
        translationCache: new Map(),
        pendingTranslations: new Map(),
        chainPointerHandler: null,
        chainLeaveHandler: null,
        bootLoader: null,
        isBooting: true,
        lastPointer: null,
        chainRenderScheduled: false,
        realRefreshScheduled: false,
        realRefreshInFlight: false,
    };

    const I18N = {
        zh: {
            'hero.badge': 'LacoPro · Autonomous Trading Intelligence',
            'hero.title': 'Agent 指挥舱',
            'hero.subtitle': '实时洞察 AI 投资体的推理链路、资产脉动与风险态势',
            'panel.metrics.title': '核心指标',
            'panel.chain.title': '链式推理全景',
            'panel.chain.caption': '每一次决策都包含多轮思考与工具协同',
            'panel.charts.title': '资产与风控监测',
            'panel.timeline.title': '推理时间轴',
            'panel.insight.title': '最新决策洞察',
            'meta.model': '当前模型',
            'meta.confidence': '平均信心',
            'meta.snapshot': '最新快照',
            'footer.caption': '构建于 LacoPro Core · 多轮推理 · Function Calling · 三层记忆系统',
            'footer.copyright': 'Copyright © <span id="foot-year"></span> LacoPro',
            'footer.community.title': '社区联络',
            'footer.community.telegram': '加入 Telegram 社群',
            'footer.community.twitter': '关注 X 频道',
            'metrics.decisions': '决策总数',
            'metrics.trades': '执行交易',
            'metrics.trade_decisions': '交易型决策',
            'metrics.hold_decisions': '持仓审视',
            'metrics.risk_alerts': '风险告警',
            'metrics.total_equity': '组合权益 (USDT)',
            'metrics.cash_balance': '可用现金 (USDT)',
            'timeline.empty': '暂无决策记录',
            'timeline.model': '模型',
            'timeline.confidence': '信心',
            'timeline.step.status': '状态',
            'timeline.metric.rounds': '推理轮数',
            'timeline.metric.tools': '工具调用',
            'timeline.metric.trades': '交易指令',
            'timeline.metric.risk': '风险等级',
            'timeline.section.reasoning': '推理链路',
            'timeline.section.tools': '工具调用日志',
            'timeline.section.trades': '交易执行',
            'timeline.section.observation': '环境观测',
            'timeline.section.empty': '暂无数据',
            'timeline.toggle.expand': '展开详情',
            'timeline.toggle.collapse': '收起详情',
            'insight.model': '模型',
            'insight.reasoning': '推理轨迹',
            'charts.legend.equity': '权益',
            'charts.legend.cash': '现金',
            'charts.legend.placeholder': '暂无数据',
            'error.load_failed': '⚠️ 无法加载数据',
            'chain.empty': '暂无推理链路数据',
            'chain.metrics.rounds': '思考轮次',
            'chain.metrics.tools': '工具调用',
            'chain.metrics.nodes': '链节点数',
            'chain.metrics.links': '链路连接',
            'chain.metrics.confidence': '决策置信度',
            'chain.metrics.risk': '风险等级',
            'chain.section.reasoning': '推理轨迹回放',
            'chain.section.tools': '工具信号板',
            'chain.section.empty': '暂无记录',
            'tooltip.default': '无详情',
            'translation.loading': '翻译中...',
            'translation.error': '翻译失败',
        },
        en: {
            'hero.badge': 'LacoPro · Autonomous Trading Intelligence',
            'hero.title': 'Agent Command Center',
            'hero.subtitle': 'Real-time visibility into AI trading cognition, portfolio pulse, and risk posture',
            'panel.metrics.title': 'Core Metrics',
            'panel.chain.title': 'Reasoning Constellation',
            'panel.chain.caption': 'Every decision reveals multi-round thinking and tool orchestration',
            'panel.charts.title': 'Portfolio & Risk Monitoring',
            'panel.timeline.title': 'Reasoning Timeline',
            'panel.insight.title': 'Latest Insight',
            'meta.model': 'Active Model',
            'meta.confidence': 'Avg. Confidence',
            'meta.snapshot': 'Last Snapshot',
            'footer.caption': 'Powered by LacoPro Core · Multi-round Reasoning · Function Calling · Tri-Layer Memory',
            'footer.copyright': 'Copyright © <span id="foot-year"></span> LacoPro',
            'footer.community.title': 'Community Channels',
            'footer.community.telegram': 'Join Telegram',
            'footer.community.twitter': 'Follow on X',
            'metrics.decisions': 'Total Decisions',
            'metrics.trades': 'Executed Trades',
            'metrics.trade_decisions': 'Trade Decisions',
            'metrics.hold_decisions': 'Hold Decisions',
            'metrics.risk_alerts': 'Risk Alerts',
            'metrics.total_equity': 'Portfolio Equity (USDT)',
            'metrics.cash_balance': 'Available Cash (USDT)',
            'timeline.empty': 'No decisions yet',
            'timeline.model': 'Model',
            'timeline.confidence': 'Confidence',
            'timeline.step.status': 'Status',
            'timeline.metric.rounds': 'Reasoning Rounds',
            'timeline.metric.tools': 'Tool Calls',
            'timeline.metric.trades': 'Trade Signals',
            'timeline.metric.risk': 'Risk Tier',
            'timeline.section.reasoning': 'Reasoning Sequence',
            'timeline.section.tools': 'Tool Invocation Log',
            'timeline.section.trades': 'Executed Trades',
            'timeline.section.observation': 'Observations',
            'timeline.section.empty': 'No data',
            'timeline.toggle.expand': 'Expand details',
            'timeline.toggle.collapse': 'Collapse details',
            'insight.model': 'Model',
            'insight.reasoning': 'Reasoning Trace',
            'charts.legend.equity': 'Equity',
            'charts.legend.cash': 'Cash',
            'charts.legend.placeholder': 'No data',
            'error.load_failed': '⚠️ Failed to load data',
            'chain.empty': 'No reasoning chain available',
            'chain.metrics.rounds': 'Reasoning Rounds',
            'chain.metrics.tools': 'Tool Calls',
            'chain.metrics.nodes': 'Nodes in Chain',
            'chain.metrics.links': 'Signal Links',
            'chain.metrics.confidence': 'Decision Confidence',
            'chain.metrics.risk': 'Risk Tier',
            'chain.section.reasoning': 'Reasoning Playback',
            'chain.section.tools': 'Tool Signal Board',
            'chain.section.empty': 'No entries yet',
            'tooltip.default': 'No detail',
            'translation.loading': 'Translating...',
            'translation.error': 'Translation unavailable',
        },
    };

    const METRIC_TEMPLATE = [
        { key: 'decisions', source: 'summary.totals.decisions' },
        { key: 'trades', source: 'summary.totals.executed_trades' },
        { key: 'trade_decisions', source: 'summary.totals.trade_decisions' },
        { key: 'hold_decisions', source: 'summary.totals.hold_decisions' },
        { key: 'risk_alerts', source: 'summary.totals.risk_alerts' },
        { key: 'total_equity', source: 'summary.portfolio.total_equity', formatter: formatNumber },
        { key: 'cash_balance', source: 'summary.portfolio.cash_balance', formatter: formatNumber },
    ];

    const IGNORED_METADATA_KEYS = new Set([
        'reasoning_trace',
        'reasoning_steps',
        'tool_calls',
        'tools',
        'observation_summary',
        'observation',
        'decision',
        'confidence',
        'llm_model',
        'llm_provider',
        'rounds',
        'reasoning_rounds',
        'fallback',
        'chain',
        'steps',
        'account_snapshot',
        'account',
        'portfolio_state',
        'risk_assessment',
        'risk_summary',
        'strategy_notes',
        'strategy_brief',
        'market_snapshot',
        'market',
        'market_status',
    ]);

    document.addEventListener('DOMContentLoaded', () => {
        prepareBootLoader();
        setupLanguageSwitch();
        applyLocale();
        initAmbientEffects();
        loadDashboard();
    });

    function delay(ms) {
        return new Promise((resolve) => setTimeout(resolve, ms));
    }

    function prepareBootLoader() {
        state.bootLoader = document.getElementById('boot-loader');
        state.isBooting = true;
        updateBootStatus('Initializing cognition stream...');
    }

    function updateBootStatus(message) {
        if (!state.bootLoader) return;
        const status = state.bootLoader.querySelector('.boot-loader__status');
        if (status) {
            status.textContent = message;
        }
    }

    async function settleTranslations() {
        if (!state.pendingTranslations.size) return;
        let attempts = 0;
        const MAX_ATTEMPTS = 3;
        while (state.pendingTranslations.size && attempts < MAX_ATTEMPTS) {
            const pending = Array.from(state.pendingTranslations.values());
            await Promise.race([Promise.allSettled(pending), delay(1500)]);
            attempts += 1;
        }
        if (state.pendingTranslations.size) {
            console.warn('Translation promises still pending after timeout window. Proceeding with partial results.');
        }
    }

    function completeBoot(withError = false) {
        if (!state.isBooting) return;
        state.isBooting = false;
        const body = document.body;
        if (withError) {
            updateBootStatus('Data stream interrupted.');
        } else {
            updateBootStatus('Neural console online.');
        }
        requestAnimationFrame(() => {
            body.classList.remove('is-booting');
            if (state.bootLoader) {
                state.bootLoader.classList.add('is-hidden');
            }
        });
    }

    function t(key) {
        return I18N[state.locale][key] ?? I18N.zh[key] ?? key;
    }

    function setupLanguageSwitch() {
        const switcher = document.getElementById('language-switch');
        if (!switcher) return;
        switcher.addEventListener('click', (event) => {
            const target = event.target.closest('[data-lang]');
            if (!target) return;
            const lang = target.dataset.lang;
            if (lang === state.locale) return;
            state.locale = lang;
            updateLanguageSwitch();
            applyLocale();
            renderAll();
        });
        updateLanguageSwitch();
    }

    function updateLanguageSwitch() {
        const switcher = document.getElementById('language-switch');
        if (!switcher) return;
        switcher.querySelectorAll('[data-lang]').forEach((el) => {
            const lang = el.dataset.lang;
            el.classList.toggle('is-active', lang === state.locale);
        });
    }

    function applyLocale() {
        const html = document.documentElement;
        if (html) {
            html.setAttribute('lang', state.locale === 'zh' ? 'zh-CN' : 'en');
        }
        document.querySelectorAll('[data-i18n]').forEach((el) => {
            const key = el.dataset.i18n;
            if (!key) return;
            const localized = t(key);
            el.innerHTML = localized;
            if (el.classList.contains('hero__title-text')) {
                const ghost = document.createElement('div');
                ghost.innerHTML = localized;
                const content = ghost.textContent || localized;
                el.dataset.content = content;
            }
        });
        if (state.summary) {
            renderMetricsLabels();
        }
    }

    function initAmbientEffects() {
        if (!window.gsap) return;
        const tl = window.gsap.timeline({ defaults: { ease: 'power3.out' } });
        tl.from('.hero__badge', { opacity: 0, y: -20, duration: 0.6 })
            .from('.hero__title-text', { opacity: 0, y: 30, duration: 0.8 }, '-=0.3')
            .from('.hero__subtitle', { opacity: 0, y: 22, duration: 0.6 }, '-=0.4')
            .from('.hero__meta', { opacity: 0, y: 18, duration: 0.6 }, '-=0.4');

        window.gsap.utils.toArray('.panel').forEach((panel, index) => {
            window.gsap.from(panel, {
                opacity: 0,
                y: 42,
                duration: 0.85,
                delay: 0.45 + index * 0.08,
                ease: 'power3.out',
            });
        });
    }

    function renderMetricsLabels() {
        const container = document.getElementById('core-metrics');
        if (!container) return;
        container.querySelectorAll('.metric span').forEach((span) => {
            const key = span.closest('.metric')?.dataset.key;
            if (!key) return;
            span.textContent = t(`metrics.${key}`);
        });
    }

    function formatNumber(value) {
        const num = Number(value || 0);
        if (!Number.isFinite(num)) return '-';
        if (Math.abs(num) >= 1e9) return (num / 1e9).toFixed(2) + 'B';
        if (Math.abs(num) >= 1e6) return (num / 1e6).toFixed(2) + 'M';
        if (Math.abs(num) >= 1e3) return (num / 1e3).toFixed(2) + 'K';
        return num.toLocaleString('en-US', { maximumFractionDigits: 2 });
    }

    function formatPercent(value) {
        const num = Number(value || 0);
        if (!Number.isFinite(num)) return '-';
        return `${(num * 100).toFixed(2)}%`;
    }

    function formatTime(value) {
        if (!value) return '-';
        try {
            const date = new Date(value);
            return `${date.getUTCFullYear()}-${String(date.getUTCMonth() + 1).padStart(2, '0')}-${String(date.getUTCDate()).padStart(2, '0')} ${String(date.getUTCHours()).padStart(2, '0')}:${String(date.getUTCMinutes()).padStart(2, '0')}`;
        } catch (err) {
            return value;
        }
    }

    function formatMetaKey(key) {
        return String(key || '')
            .split(/[_\-\s]+/)
            .filter(Boolean)
            .map((segment) => segment.charAt(0).toUpperCase() + segment.slice(1))
            .join(' ');
    }

    function formatMetaValue(value, depth = 0, locale = state.locale) {
        if (value == null) return '';
        if (typeof value === 'string') return value;
        if (typeof value === 'number') {
            if (!Number.isFinite(value)) return String(value);
            if (Math.abs(value) >= 1e6) return (value / 1e6).toFixed(2) + 'M';
            if (Math.abs(value) >= 1e3) return (value / 1e3).toFixed(2) + 'K';
            return depth > 0 ? value.toString() : value.toFixed(2);
        }
        if (typeof value === 'boolean') return value ? (locale === 'zh' ? '是' : 'YES') : locale === 'zh' ? '否' : 'NO';
        if (Array.isArray(value)) {
            if (!value.length) return '';
            return value
                .slice(0, 5)
                .map((item) => formatMetaValue(item, depth + 1, locale))
                .filter(Boolean)
                .join(' · ');
        }
        if (typeof value === 'object') {
            const entries = Object.entries(value)
                .filter(([, v]) => v != null)
                .slice(0, 6)
                .map(([k, v]) => `${formatMetaKey(k)}=${formatMetaValue(v, depth + 1, locale)}`);
            return entries.join(' | ');
        }
        return String(value);
    }

    function getByPath(source, path) {
        if (!source || !path) return undefined;
        const segments = path.split('.');
        let current = source;
        for (const segment of segments) {
            if (current == null) return undefined;
            current = current[segment];
        }
        return current;
    }

    async function fetchJSON(url, options = {}) {
        const timeoutMs = Number.isFinite(options.timeoutMs) ? options.timeoutMs : 4500;
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), timeoutMs);
        try {
            const response = await fetch(url, { cache: 'no-store', signal: controller.signal });
            if (!response.ok) {
                throw new Error(`${t('error.load_failed')}: ${url} (${response.status})`);
            }
            return response.json();
        } catch (error) {
            if (error && error.name === 'AbortError') {
                throw new Error(`${t('error.load_failed')}: ${url} (timeout)`);
            }
            throw error;
        } finally {
            clearTimeout(timeoutId);
        }
    }

    async function loadDashboard() {
        updateBootStatus('Synchronizing live telemetry...');
        const summaryPromise = loadSummary({ fast: true });
        Promise.race([summaryPromise.catch(() => null), delay(1800)])
            .finally(() => {
                Promise.race([settleTranslations(), delay(1200)])
                    .catch(() => {})
                    .finally(() => completeBoot());
            });

        loadTimeline({ fast: true });
        loadPerformance({ fast: true });
        loadChain({ fast: true });
        scheduleRealRefresh();
    }

    async function loadSummary(options = {}) {
        const { fast = true, timeoutMs = 4500, silent = false } = options;
        try {
            const url = `/api/dashboard/summary?lite=1&fast=${fast ? 1 : 0}`;
            const summary = await fetchJSON(url, { timeoutMs });
            state.summary = summary;
            if (summary?.latest_plan?.chain) {
                state.chain = summary.latest_plan.chain;
            }
            renderMetrics();
            renderMeta();
            renderLatestInsight();
            renderCharts();
            renderChainConsole();
            queueChainRender();
            if (!state.timeline.length && summary?.latest_plan) {
                state.timeline = [summary.latest_plan];
                renderTimeline();
            }
            if (!silent) {
                updateBootStatus('Rendering intelligence feed...');
            }
            return summary;
        } catch (error) {
            if (!silent) {
                console.error(error);
                renderError(error);
                updateBootStatus('Data stream interrupted.');
            } else {
                console.warn(error);
            }
            return null;
        }
    }

    async function loadTimeline(options = {}) {
        const { fast = true, timeoutMs = 4500, silent = false, limit } = options;
        try {
            const safeLimit = Number.isFinite(limit) ? limit : fast ? 8 : 20;
            const url = `/api/dashboard/timeline?limit=${safeLimit}&lite=1&fast=${fast ? 1 : 0}`;
            const timeline = await fetchJSON(url, { timeoutMs });
            state.timeline = Array.isArray(timeline) ? timeline : [];
            renderTimeline();
            renderChainConsole();
            renderLatestInsight();
        } catch (error) {
            if (!silent) {
                console.warn(error);
            }
            if (!state.timeline.length && state.summary?.latest_plan) {
                state.timeline = [state.summary.latest_plan];
                renderTimeline();
            }
        }
    }

    async function loadPerformance(options = {}) {
        const { fast = true, timeoutMs = 5000, silent = false, limit } = options;
        try {
            const safeLimit = Number.isFinite(limit) ? limit : 120;
            const url = `/api/dashboard/performance?limit=${safeLimit}&lite=1&fast=${fast ? 1 : 0}`;
            const performance = await fetchJSON(url, { timeoutMs });
            state.performance = performance || { equity_curve: [], trades: [], alerts: [] };
            renderCharts();
        } catch (error) {
            if (!silent) {
                console.warn(error);
            }
            if (!state.performance) {
                state.performance = { equity_curve: [], trades: [], alerts: [] };
            }
            renderCharts();
        }
    }

    async function loadChain(options = {}) {
        const { fast = true, timeoutMs = 4000, silent = false } = options;
        if (state.chain?.nodes?.length) {
            queueChainRender();
            return;
        }
        try {
            const url = `/api/dashboard/chain?lite=1&fast=${fast ? 1 : 0}`;
            const chain = await fetchJSON(url, { timeoutMs });
            state.chain = chain;
            renderChainConsole();
            queueChainRender();
        } catch (error) {
            if (!silent) {
                console.warn(error);
            }
        }
    }

    function scheduleRealRefresh(delayMs = 2600) {
        if (state.realRefreshScheduled || state.realRefreshInFlight) return;
        state.realRefreshScheduled = true;
        setTimeout(() => {
            state.realRefreshScheduled = false;
            refreshRealData();
        }, delayMs);
    }

    async function refreshRealData() {
        if (state.realRefreshInFlight) return;
        state.realRefreshInFlight = true;
        try {
            await Promise.allSettled([
                loadSummary({ fast: false, timeoutMs: 8000, silent: true }),
                loadTimeline({ fast: false, timeoutMs: 8000, silent: true }),
                loadPerformance({ fast: false, timeoutMs: 9000, silent: true }),
                loadChain({ fast: false, timeoutMs: 7000, silent: true }),
            ]);
        } finally {
            state.realRefreshInFlight = false;
        }
    }

    function queueChainRender() {
        if (state.chainRenderScheduled) return;
        state.chainRenderScheduled = true;
        const run = () => {
            state.chainRenderScheduled = false;
            renderChainConsole();
            renderChain();
        };
        if (window.requestIdleCallback) {
            window.requestIdleCallback(run, { timeout: 1200 });
        } else {
            setTimeout(run, 60);
        }
    }

    function renderError(err) {
        const panel = document.getElementById('overview-panel');
        if (panel && !panel.querySelector('.error-banner')) {
            panel.insertAdjacentHTML(
                'beforeend',
                `<div class="error-banner">${t('error.load_failed')}: ${err.message}</div>`
            );
        }
    }

    function renderAll() {
        setFooterYear();
        renderMetrics();
        renderMeta();
        renderTimeline();
        renderLatestInsight();
        renderCharts();
        renderChainConsole();
        renderChain();
    }

    function setFooterYear() {
        const target = document.getElementById('foot-year');
        if (target) {
            target.textContent = String(new Date().getFullYear());
        }
    }

    function renderMetrics() {
        const container = document.getElementById('core-metrics');
        if (!container || !state.summary) return;
        if (!container.hasChildNodes()) {
            container.innerHTML = METRIC_TEMPLATE
                .map(
                    (m) => `
                    <div class="metric" data-key="${m.key}">
                        <span>${t(`metrics.${m.key}`)}</span>
                        <strong data-value="0">-</strong>
                    </div>
                `
                )
                .join('');
        } else {
            renderMetricsLabels();
        }
        METRIC_TEMPLATE.forEach((m) => {
            const value = getByPath(state, m.source);
            const card = container.querySelector(`.metric[data-key="${m.key}"] strong`);
            if (!card) return;
            const formatter = m.formatter || ((v) => formatNumber(v));
            animateNumber(card, value, formatter);
        });
    }

    function animateNumber(element, value, formatter) {
        const num = Number(value || 0);
        const current = Number(element.dataset.value || 0);
        if (!window.gsap) {
            element.textContent = formatter(num);
            element.dataset.value = String(num);
            return;
        }
        window.gsap.to(
            { val: current },
            {
                val: num,
                duration: 1.2,
                ease: 'power2.out',
                onUpdate: function () {
                    element.textContent = formatter(this.targets()[0].val);
                },
                onComplete: function () {
                    element.dataset.value = String(num);
                },
            }
        );
    }

    function renderMeta() {
        if (!state.summary) return;
        const { summary } = state;
        setPlainText('#active-model', summary.models.favorite || '-');
        setPlainText('#avg-confidence', summary.confidence ? formatPercent(summary.confidence.average) : '-');
        setPlainText('#snapshot-time', summary.portfolio ? formatTime(summary.portfolio.captured_at) : '-');
    }

    function setPlainText(selector, content) {
        const el = document.querySelector(selector);
        if (el) el.textContent = content ?? '-';
    }

    function renderTimeline() {
        const container = document.getElementById('timeline');
        if (!container) return;
        container.innerHTML = '';
        if (!state.timeline || state.timeline.length === 0) {
            const empty = document.createElement('p');
            empty.className = 'timeline-empty';
            empty.textContent = t('timeline.empty');
            container.appendChild(empty);
            return;
        }

        state.timeline.forEach((item) => {
            const card = document.createElement('article');
            card.className = 'timeline-card';

            const header = document.createElement('div');
            header.className = 'timeline-card__header';

            const badge = document.createElement('span');
            badge.className = `badge ${badgeByAction(item.decision?.action)}`;
            badge.textContent = (item.decision?.action || 'UNKNOWN').toUpperCase();
            header.appendChild(badge);

            const meta = document.createElement('div');
            meta.className = 'timeline-card__meta';

            const timeNode = document.createElement('span');
            timeNode.textContent = formatTime(item.created_at);
            meta.appendChild(timeNode);

            const modelNode = document.createElement('span');
            renderLocalizedText(modelNode, `${t('timeline.model')}: ${item.llm?.model || '-'}`);
            meta.appendChild(modelNode);

            const confidenceNode = document.createElement('span');
            confidenceNode.textContent = `${t('timeline.confidence')}: ${(item.decision?.confidence ?? 0).toFixed(2)}`;
            meta.appendChild(confidenceNode);

            const riskNode = document.createElement('span');
            riskNode.textContent = `${t('timeline.metric.risk')}: ${(item.decision?.risk_level || '--').toString().toUpperCase()}`;
            meta.appendChild(riskNode);

            header.appendChild(meta);
            card.appendChild(header);

            const summaryNode = document.createElement('p');
            summaryNode.className = 'timeline-card__summary';
            const summaryText = item.summary && String(item.summary).trim().length ? item.summary : '-';
            renderLocalizedText(summaryNode, summaryText);
            card.appendChild(summaryNode);

            card.appendChild(buildTimelineStatsRow(item));

            const detailGrid = document.createElement('div');
            detailGrid.className = 'timeline-card__grid';

            detailGrid.appendChild(
                buildTimelineSectionSimple(
                    state.locale === 'zh' ? '推理摘录' : 'Reasoning Highlights',
                    extractReasoningEntries(item).slice(0, 4),
                    state.locale === 'zh' ? '暂无推理轨迹' : 'No reasoning trace'
                )
            );
            detailGrid.appendChild(
                buildTimelineSectionSimple(
                    state.locale === 'zh' ? '工具调用' : 'Tool Calls',
                    extractToolEntries(item).slice(0, 4),
                    state.locale === 'zh' ? '暂无工具调用' : 'No tool calls'
                )
            );
            detailGrid.appendChild(
                buildTimelineSectionSimple(
                    state.locale === 'zh' ? '执行记录' : 'Trade Signals',
                    extractTradeEntries(item),
                    state.locale === 'zh' ? '暂无交易执行' : 'No executions'
                )
            );
            detailGrid.appendChild(
                buildTimelineSectionSimple(
                    state.locale === 'zh' ? '观测快照' : 'Observation',
                    extractObservationEntry(item),
                    state.locale === 'zh' ? '暂无观测' : 'No observation'
                )
            );

            const diagnostics = buildTimelineDiagnostics(item);
            if (diagnostics) {
                detailGrid.appendChild(
                    buildTimelineSectionSimple(
                        diagnostics.title,
                        diagnostics.items.map((entry) => ({
                            badge: '',
                            title: entry.label,
                            body: entry.value,
                            footer: '',
                        })),
                        state.locale === 'zh' ? '暂无诊断' : 'No diagnostics'
                    )
                );
            }

            card.appendChild(detailGrid);
            container.appendChild(card);
        });
    }

    function badgeByAction(action) {
        const type = (action || '').toLowerCase();
        if (type.includes('sell')) return 'badge--sell';
        if (type.includes('hold')) return 'badge--hold';
        if (type.includes('pause')) return 'badge--hold';
        return '';
    }

    function buildTimelineStatsRow(item) {
        const metadata = item.metadata || {};
        const rounds = metadata.reasoning_rounds || item.llm?.rounds || (metadata.reasoning_trace?.length ?? 0);
        const toolCalls = metadata.tool_calls || metadata.tools || [];
        const tradesCount = Array.isArray(item.trades) ? item.trades.length : 0;
        const metrics = [
            { label: t('timeline.metric.rounds'), value: rounds ? String(rounds).padStart(2, '0') : '00' },
            { label: t('timeline.metric.tools'), value: String(Array.isArray(toolCalls) ? toolCalls.length : 0).padStart(2, '0') },
            { label: t('timeline.metric.trades'), value: String(tradesCount).padStart(2, '0') },
            { label: t('timeline.metric.risk'), value: (item.decision?.risk_level || metadata.risk_level || '--').toString().toUpperCase() },
        ];

        const row = document.createElement('div');
        row.className = 'timeline-card__stats';
        metrics.forEach((metric) => {
            const tile = document.createElement('div');
            tile.className = 'timeline-card__stat';
            const label = document.createElement('span');
            label.textContent = metric.label;
            const value = document.createElement('strong');
            value.textContent = metric.value;
            tile.append(label, value);
            row.appendChild(tile);
        });
        return row;
    }

    function buildTimelineList(entries, emptyText) {
        const list = document.createElement('div');
        list.className = 'timeline-list';
        if (!entries || entries.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'timeline-list__empty';
            empty.textContent = emptyText;
            list.appendChild(empty);
            return list;
        }

        entries.forEach((entry, index) => {
            const item = document.createElement('div');
            item.className = 'timeline-list__item';
            const badge = entry.badge || String(index + 1).padStart(2, '0');
            const badgeNode = document.createElement('span');
            badgeNode.className = 'timeline-list__badge';
            badgeNode.textContent = badge;
            item.appendChild(badgeNode);

            const content = document.createElement('div');
            content.className = 'timeline-list__content';

            if (entry.title) {
                const titleNode = document.createElement('strong');
                titleNode.className = 'timeline-list__title';
                renderLocalizedText(titleNode, entry.title);
                content.appendChild(titleNode);
            }
            if (entry.body) {
                const bodyNode = document.createElement('div');
                bodyNode.className = 'timeline-list__body';
                renderLocalizedText(bodyNode, entry.body);
                content.appendChild(bodyNode);
            }
            if (entry.footer) {
                const footerNode = document.createElement('div');
                footerNode.className = 'timeline-list__footer';
                footerNode.textContent = entry.footer;
                content.appendChild(footerNode);
            }

            item.appendChild(content);
        list.appendChild(item);
        });
        return list;
    }

    function buildTimelineSectionSimple(title, entries, emptyText) {
        const section = document.createElement('div');
        section.className = 'timeline-card__section';

        const heading = document.createElement('h4');
        heading.className = 'timeline-card__section-title';
        heading.textContent = title;
        section.appendChild(heading);

        const list = buildTimelineList(entries, emptyText);
        section.appendChild(list);
        return section;
    }

    function extractReasoningEntries(item) {
        const metadata = item.metadata || {};
        const reasoningTrace = Array.isArray(metadata.reasoning_trace)
            ? metadata.reasoning_trace
            : Array.isArray(metadata.reasoning_steps)
              ? metadata.reasoning_steps
              : [];
        const steps = reasoningTrace.length ? reasoningTrace : Array.isArray(item.steps) ? item.steps : [];
        let entries = steps.map((step, index) => {
            const badgePrefix = state.locale === 'zh' ? '轮次 ' : 'R ';
            const badge = `${badgePrefix}${String(index + 1).padStart(2, '0')}`;
            const title = step.summary || step.thought || step.content || step.name || step.title || '-';
            const body = step.observation || step.analysis || step.result || step.detail || '';
            const footerParts = [];
            if (step.tool) footerParts.push(step.tool);
            if (step.action) footerParts.push(step.action);
            if (step.status) footerParts.push(step.status);
            return {
                badge,
                title,
                body,
                footer: footerParts.length ? footerParts.join(' · ').toUpperCase() : '',
            };
        });

        if (!entries.length && item.chain?.nodes) {
            const reasoningNodes = item.chain.nodes.filter((node) => node.type === 'reasoning');
            if (reasoningNodes.length) {
                entries = reasoningNodes.map((node, index) => {
                    const badgePrefix = state.locale === 'zh' ? '链路 ' : 'CHAIN ';
                    const badge = `${badgePrefix}${String(index + 1).padStart(2, '0')}`;
                    return {
                        badge,
                        title: node.label || (state.locale === 'zh' ? '推理节点' : 'Reasoning Node'),
                        body: node.detail || '',
                        footer: state.locale === 'zh' ? '链路追踪' : 'CHAIN TRACE',
                    };
                });
            }
        }

        if (!entries.length && item.summary) {
            entries.push({
                badge: state.locale === 'zh' ? '概要' : 'BRIEF',
                title: item.summary,
                body: metadata.analysis || metadata.reasoning_notes || '',
                footer: '',
            });
        }

        return entries;
    }

    function extractToolEntries(item) {
        const metadata = item.metadata || {};
        const toolCalls = Array.isArray(metadata.tool_calls)
            ? metadata.tool_calls
            : Array.isArray(metadata.tools)
              ? metadata.tools
              : [];
        let entries = toolCalls.map((tool, index) => {
            const badgePrefix = state.locale === 'zh' ? '工具 ' : 'T ';
            const badge = `${badgePrefix}${String(index + 1).padStart(2, '0')}`;
            const title = tool.name || tool.tool_name || tool.tool || tool.label || 'Tool';
            const args = tool.arguments || tool.input || tool.detail || tool.payload;
            const body = args ? (typeof args === 'object' ? JSON.stringify(args) : String(args)) : '';
            const footerParts = [];
            if (tool.result) footerParts.push(`RES:${tool.result}`);
            if (tool.status) footerParts.push(tool.status);
            return {
                badge,
                title,
                body,
                footer: footerParts.length ? footerParts.join(' · ').toUpperCase() : '',
            };
        });

        if (!entries.length && item.chain?.nodes) {
            const toolNodes = item.chain.nodes.filter((node) => node.type === 'tool');
            if (toolNodes.length) {
                entries = toolNodes.map((node, index) => {
                    const badgePrefix = state.locale === 'zh' ? '工具 ' : 'TOOL ';
                    const badge = `${badgePrefix}${String(index + 1).padStart(2, '0')}`;
                    return {
                        badge,
                        title: node.label || 'Tool',
                        body: node.detail || '',
                        footer: state.locale === 'zh' ? '链路追踪' : 'CHAIN TRACE',
                    };
                });
            }
        }

        const toolSummary = metadata.tool_summary || metadata.tools_used;
        if (!entries.length && toolSummary) {
            entries.push({
                badge: state.locale === 'zh' ? '工具' : 'TOOLS',
                title: toolSummary,
                body: '',
                footer: '',
            });
        }

        return entries;
    }

    function extractTradeEntries(item) {
        if (!Array.isArray(item.trades)) return [];
        return item.trades.map((trade, index) => {
            const badgePrefix = state.locale === 'zh' ? '交易 ' : 'S ';
            const badge = `${badgePrefix}${String(index + 1).padStart(2, '0')}`;
            const title = `${trade.side || ''} ${trade.symbol || ''}`.trim() || t('timeline.section.trades');
            const body = `qty=${trade.quantity ?? 0} · ${trade.price ?? '-'}`;
            const footer = trade.mode ? String(trade.mode).toUpperCase() : '';
            return { badge, title, body, footer };
        });
    }

    function extractObservationEntry(item) {
        const metadata = item.metadata || {};
        const entries = [];
        const badge = state.locale === 'zh' ? '观测' : 'OBS';
        const primary = metadata.observation_summary || metadata.observation || '';
        if (primary) {
            entries.push({
                badge,
                title: t('timeline.section.observation'),
                body: primary,
                footer: '',
            });
        }

        if (!entries.length && item.chain?.nodes) {
            const observationNode = item.chain.nodes.find((node) => node.type === 'observation');
            if (observationNode) {
                entries.push({
                    badge,
                    title: observationNode.label || t('timeline.section.observation'),
                    body: observationNode.detail || '',
                    footer: state.locale === 'zh' ? '链路追踪' : 'CHAIN TRACE',
                });
            }
        }

        const marketSnapshot = metadata.market_snapshot || metadata.market || metadata.market_status;
        if (marketSnapshot) {
            entries.push({
                badge,
                title: state.locale === 'zh' ? '市场快照' : 'Market Snapshot',
                body: formatMetaValue(marketSnapshot),
                footer: '',
            });
        }

        return entries;
    }

    function buildTimelineDiagnostics(item) {
        const metadata = item.metadata || {};
        const chain = item.chain || {};
        const nodes = Array.isArray(chain.nodes) ? chain.nodes : [];
        const reasoningDepth = metadata.reasoning_rounds || metadata.rounds || item.llm?.rounds || nodes.filter((node) => node.type === 'reasoning').length;
        const toolCalls = Array.isArray(metadata.tool_calls)
            ? metadata.tool_calls
            : Array.isArray(metadata.tools)
              ? metadata.tools
              : [];
        const toolNames = toolCalls
            .map((tool) => tool.name || tool.tool_name || tool.tool || tool.label)
            .filter(Boolean);
        if (!toolNames.length && nodes.length) {
            nodes
                .filter((node) => node.type === 'tool')
                .forEach((node) => {
                    if (node.label) toolNames.push(node.label);
                });
        }

        const diagnostics = [
            {
                zh: '决策动作',
                en: 'Decision Action',
                value: (item.decision?.action || 'UNKNOWN').toUpperCase(),
            },
            {
                zh: '标的资产',
                en: 'Target Asset',
                value: item.decision?.symbol || '-',
            },
            {
                zh: '风险等级',
                en: 'Risk Tier',
                value: (item.decision?.risk_level || '--').toString().toUpperCase(),
            },
            {
                zh: '决策置信度',
                en: 'Decision Confidence',
                value:
                    typeof item.decision?.confidence === 'number'
                        ? formatPercent(item.decision.confidence)
                        : '--',
            },
            {
                zh: '推理轮次',
                en: 'Reasoning Rounds',
                value: reasoningDepth ? String(reasoningDepth).padStart(2, '0') : '00',
            },
            {
                zh: '工具矩阵',
                en: 'Tool Matrix',
                value: toolNames.length ? toolNames.slice(0, 6).join(' · ') : '',
            },
            {
                zh: '链节点数',
                en: 'Chain Nodes',
                value: nodes.length ? String(nodes.length).padStart(2, '0') : '00',
            },
        ];

        const accountSnapshot = metadata.account_snapshot || metadata.account || metadata.portfolio_state;
        if (accountSnapshot) {
            diagnostics.push({
                zh: '账户状态',
                en: 'Account Status',
                value: formatMetaValue(accountSnapshot),
            });
        }

        const riskInsight = metadata.risk_assessment || metadata.risk_summary;
        if (riskInsight) {
            diagnostics.push({
                zh: '风险解析',
                en: 'Risk Insight',
                value: formatMetaValue(riskInsight),
            });
        }

        const strategyNotes = metadata.strategy_notes || metadata.strategy_brief;
        if (strategyNotes) {
            diagnostics.push({
                zh: '策略提示',
                en: 'Strategy Notes',
                value: formatMetaValue(strategyNotes),
            });
        }

        const extraEntries = Object.entries(metadata)
            .filter(([key, value]) => {
                if (IGNORED_METADATA_KEYS.has(key)) return false;
                if (value == null) return false;
                const serialized = formatMetaValue(value);
                return serialized.length > 0;
            })
            .slice(0, 4)
            .map(([key, value]) => ({
                zh: formatMetaKey(key),
                en: formatMetaKey(key),
                value: formatMetaValue(value),
            }));

        diagnostics.push(...extraEntries);

        const renderedDiagnostics = diagnostics
            .map((entry) => ({
                label: state.locale === 'zh' ? entry.zh : entry.en,
                value: entry.value,
            }))
            .filter((entry) => entry.value && String(entry.value).trim().length);

        if (!renderedDiagnostics.length) {
            return null;
        }

        return {
            title: state.locale === 'zh' ? '链路诊断矩阵' : 'Chain Diagnostics Matrix',
            items: renderedDiagnostics,
        };
    }

    function renderLatestInsight() {
        const container = document.getElementById('latest-insight');
        const plan = state.summary?.latest_plan || state.timeline?.[0];
        if (!container || !plan) return;
        const badgeClass = badgeByAction(plan.decision?.action);
        setPlainText('#latest-action', (plan.decision?.action || 'UNKNOWN').toUpperCase());
        const actionBadge = document.getElementById('latest-action');
        if (actionBadge) {
            actionBadge.className = `badge ${badgeClass}`;
        }
        renderLocalizedText(document.getElementById('latest-model'), `${t('insight.model')} ${plan.llm?.model || '-'}`);
        setPlainText('#latest-time', formatTime(plan.created_at));
        renderLocalizedText(document.getElementById('latest-summary'), plan.summary || '-');

        const details = document.getElementById('latest-details');
        if (!details) return;
        details.innerHTML = '';
        if (plan.trades?.length) {
            plan.trades.forEach((trade) => {
                const row = document.createElement('div');
                renderLocalizedText(row, `${trade.side || '-'} ${trade.symbol || ''} · ${trade.quantity ?? 0}`);
                details.appendChild(row);
            });
        }
        if (plan.metadata?.reasoning_trace) {
            const reasoningBlock = document.createElement('div');
            const thoughts = plan.metadata.reasoning_trace
                .map((step) => step.summary || step.thought || step.content)
                .filter(Boolean)
                .join(' → ');
            renderLocalizedHTML(reasoningBlock, `<strong>${t('insight.reasoning')}:</strong> ${thoughts}`);
            details.appendChild(reasoningBlock);
        }
    }

    function renderCharts() {
        if (!state.performance || !state.summary) return;
        disposeCharts();
        renderEquityChart();
        renderModelChart();
        renderAlertChart();
        window.addEventListener('resize', resizeCharts, { passive: true });
    }

    function disposeCharts() {
        state.charts.forEach((chart) => chart.dispose());
        state.charts = [];
    }

    function resizeCharts() {
        state.charts.forEach((chart) => chart.resize());
        if (state.renderer && state.camera) {
            const container = document.getElementById('chain-scene');
            if (!container) return;
            const width = container.clientWidth;
            const height = container.clientHeight;
            state.renderer.setSize(width, height);
            state.camera.aspect = width / height;
            state.camera.updateProjectionMatrix();
        }
    }

    function renderEquityChart() {
        const dom = document.getElementById('equity-chart');
        if (!dom || !window.echarts) return;
        const chart = window.echarts.init(dom);
        state.charts.push(chart);
        const curve = state.performance.equity_curve || [];
        chart.setOption({
            backgroundColor: 'transparent',
            textStyle: { color: '#d9e3ff', fontFamily: 'Inter, sans-serif' },
            grid: { left: 40, right: 20, top: 32, bottom: 36 },
            tooltip: { trigger: 'axis' },
            legend: {
                data: [t('charts.legend.equity'), t('charts.legend.cash')],
                textStyle: { color: '#b5c4ff' },
            },
            xAxis: {
                type: 'category',
                data: curve.map((point) => formatTime(point.time)),
                boundaryGap: false,
                axisLine: { lineStyle: { color: 'rgba(111,255,233,0.3)' } },
            },
            yAxis: {
                type: 'value',
                axisLine: { show: false },
                splitLine: { lineStyle: { color: 'rgba(111,255,233,0.08)' } },
            },
            series: [
                {
                    name: t('charts.legend.equity'),
                    type: 'line',
                    smooth: true,
                    data: curve.map((p) => p.equity),
                    lineStyle: { color: '#6fffe9' },
                    areaStyle: { color: 'rgba(111,255,233,0.18)' },
                },
                {
                    name: t('charts.legend.cash'),
                    type: 'line',
                    smooth: true,
                    data: curve.map((p) => p.cash),
                    lineStyle: { color: '#59b7ff' },
                    areaStyle: { color: 'rgba(89,183,255,0.16)' },
                },
            ],
        });
    }

    function renderModelChart() {
        const dom = document.getElementById('distribution-chart');
        if (!dom || !window.echarts || !state.summary) return;
        const chart = window.echarts.init(dom);
        state.charts.push(chart);
        const distribution = state.summary.models?.distribution || {};
        const data = Object.keys(distribution).length
            ? Object.entries(distribution).map(([name, value]) => ({ value, name }))
            : [{ value: 1, name: t('charts.legend.placeholder') }];
        chart.setOption({
            backgroundColor: 'transparent',
            tooltip: { trigger: 'item' },
            legend: { show: false },
            series: [
                {
                    name: t('panel.charts.title'),
                    type: 'pie',
                    radius: ['42%', '68%'],
                    roseType: 'radius',
                    itemStyle: {
                        borderRadius: 12,
                        borderColor: '#050510',
                        borderWidth: 2,
                    },
                    data,
                    color: ['#6fffe9', '#59b7ff', '#ff6f91', '#ffd86f', '#9c6fff'],
                    label: {
                        color: '#dce4ff',
                        formatter: '{b}\n{d}%',
                    },
                },
            ],
        });
    }

    function renderAlertChart() {
        const dom = document.getElementById('alerts-chart');
        if (!dom || !window.echarts || !state.performance) return;
        const chart = window.echarts.init(dom);
        state.charts.push(chart);
        const alerts = state.performance.alerts || [];
        const buckets = alerts.reduce(
            (acc, cur) => {
                const severity = (cur.severity || 'info').toLowerCase();
                acc[severity] = (acc[severity] || 0) + 1;
                return acc;
            },
            { critical: 0, warning: 0, info: 0 }
        );
        const categories = Object.keys(buckets);
        chart.setOption({
            backgroundColor: 'transparent',
            grid: { left: 48, right: 20, top: 24, bottom: 32 },
            xAxis: {
                type: 'category',
                data: categories.map((name) => name.toUpperCase()),
                axisLine: { lineStyle: { color: 'rgba(255,255,255,0.26)' } },
            },
            yAxis: {
                type: 'value',
                axisLine: { show: false },
                splitLine: { lineStyle: { color: 'rgba(111,255,233,0.08)' } },
            },
            tooltip: { trigger: 'axis' },
            series: [
                {
                    data: categories.map((name) => buckets[name]),
                    type: 'bar',
                    barWidth: '42%',
                    itemStyle: {
                        borderRadius: [12, 12, 0, 0],
                        color: function (params) {
                            const palette = {
                                critical: '#ff6f91',
                                warning: '#ffd86f',
                                info: '#59b7ff',
                            };
                            const key = categories[params.dataIndex];
                            return palette[key] || '#6fffe9';
                        },
                    },
                },
            ],
        });
    }

    function renderChainConsole() {
        const metricsContainer = document.getElementById('chain-metrics');
        const reasoningContainer = document.getElementById('chain-reasoning');
        const toolsContainer = document.getElementById('chain-tools');
        if (!metricsContainer || !reasoningContainer || !toolsContainer) return;

        metricsContainer.innerHTML = '';
        reasoningContainer.innerHTML = '';
        toolsContainer.innerHTML = '';

        const chain = state.chain || { nodes: [], links: [] };
        const nodes = Array.isArray(chain.nodes) ? chain.nodes : [];
        const links = Array.isArray(chain.links) ? chain.links : [];

        const plan = state.summary?.latest_plan || state.timeline?.[0] || null;
        const metadata = (plan && plan.metadata) || {};
        const reasoningTrace = Array.isArray(metadata.reasoning_trace)
            ? metadata.reasoning_trace
            : Array.isArray(metadata.reasoning_steps)
              ? metadata.reasoning_steps
              : [];
        const toolCalls = Array.isArray(metadata.tool_calls)
            ? metadata.tool_calls
            : Array.isArray(metadata.tools)
              ? metadata.tools
              : [];
        const decision = (plan && plan.decision) || {};

        const rounds = plan?.llm?.rounds || reasoningTrace.length || nodes.filter((n) => n.type === 'reasoning').length;
        const toolCount = toolCalls.length || nodes.filter((n) => n.type === 'tool').length;
        const chainNodes = nodes.length;
        const linkCount = links.length;
        const confidence = typeof decision.confidence === 'number' ? decision.confidence : null;
        const risk = decision.risk_level || metadata.risk_level || '';

        const metrics = [
            { label: t('chain.metrics.rounds'), value: rounds ? String(rounds).padStart(2, '0') : '00' },
            { label: t('chain.metrics.tools'), value: String(toolCount).padStart(2, '0') },
            { label: t('chain.metrics.nodes'), value: String(chainNodes).padStart(2, '0') },
            { label: t('chain.metrics.links'), value: String(linkCount).padStart(2, '0') },
            {
                label: t('chain.metrics.confidence'),
                value: confidence !== null ? formatPercent(confidence) : '--',
            },
            { label: t('chain.metrics.risk'), value: risk ? String(risk).toUpperCase() : '--' },
        ];

        metrics.forEach((metric) => {
            const card = document.createElement('div');
            card.className = 'chain-metric';
            const label = document.createElement('span');
            label.className = 'chain-metric__label';
            label.textContent = metric.label;
            const value = document.createElement('strong');
            value.className = 'chain-metric__value';
            value.textContent = metric.value;
            card.append(label, value);
            metricsContainer.appendChild(card);
        });

        const reasoningItems = reasoningTrace.length ? reasoningTrace : nodes.filter((node) => node.type === 'reasoning');
        if (reasoningItems.length) {
            reasoningItems.forEach((step, index) => {
                const badgePrefix = state.locale === 'zh' ? '轮次 ' : 'ROUND ';
                const badge = `${badgePrefix}${String(index + 1).padStart(2, '0')}`;
                const item = document.createElement('div');
                item.className = 'chain-console__item';
                item.dataset.badge = badge;

                const title = document.createElement('strong');
                const primary = step.summary || step.thought || step.content || step.title || step.name || step.label || '-';
                renderLocalizedText(title, primary);
                item.appendChild(title);

                const detail = step.observation || step.analysis || step.reason || step.result || step.detail || step.output;
                if (detail) {
                    const body = document.createElement('div');
                    renderLocalizedText(body, detail);
                    item.appendChild(body);
                }

                const footerParts = [];
                if (step.tool) footerParts.push(step.tool);
                if (step.action) footerParts.push(step.action);
                if (step.status) footerParts.push(step.status);
                if (footerParts.length) {
                    const footer = document.createElement('div');
                    footer.className = 'chain-console__item-footer';
                    footer.textContent = footerParts.join(' · ').toUpperCase();
                    item.appendChild(footer);
                }

                reasoningContainer.appendChild(item);
            });
        } else {
            const empty = document.createElement('div');
            empty.className = 'chain-console__empty';
            empty.textContent = t('chain.section.empty');
            reasoningContainer.appendChild(empty);
        }

        const toolItems = toolCalls.length ? toolCalls : nodes.filter((node) => node.type === 'tool');
        if (toolItems.length) {
            toolItems.forEach((tool, index) => {
                const badgePrefix = state.locale === 'zh' ? '工具 ' : 'TOOL ';
                const badge = `${badgePrefix}${String(index + 1).padStart(2, '0')}`;
                const item = document.createElement('div');
                item.className = 'chain-console__item';
                item.dataset.badge = badge;

                const title = document.createElement('strong');
                const name = tool.name || tool.tool_name || tool.tool || tool.label || 'Tool';
                renderLocalizedText(title, name);
                item.appendChild(title);

                const detail = tool.arguments || tool.input || tool.detail || tool.payload;
                if (detail) {
                    const body = document.createElement('div');
                    const serialized = typeof detail === 'object' ? JSON.stringify(detail) : String(detail);
                    renderLocalizedText(body, serialized);
                    item.appendChild(body);
                }

                const footerParts = [];
                if (tool.result) footerParts.push(`RES:${tool.result}`);
                if (tool.status) footerParts.push(tool.status);
                if (footerParts.length) {
                    const footer = document.createElement('div');
                    footer.className = 'chain-console__item-footer';
                    footer.textContent = footerParts.join(' · ').toUpperCase();
                    item.appendChild(footer);
                }

                toolsContainer.appendChild(item);
            });
        } else {
            const empty = document.createElement('div');
            empty.className = 'chain-console__empty';
            empty.textContent = t('chain.section.empty');
            toolsContainer.appendChild(empty);
        }

    }

    function renderChain() {
        const container = document.getElementById('chain-scene');
        if (!container) return;
        if (state.animationFrame) cancelAnimationFrame(state.animationFrame);
        if (state.renderer) {
            state.renderer.dispose();
            state.renderer = null;
        }
        if (state.chainPointerHandler) {
            container.removeEventListener('mousemove', state.chainPointerHandler);
        }
        if (state.chainLeaveHandler) {
            container.removeEventListener('mouseleave', state.chainLeaveHandler);
        }
        state.chainPointerHandler = null;
        state.chainLeaveHandler = null;
        state.scene = null;
        state.camera = null;
        state.meshes = [];
        state.tooltip = null;
        state.tooltipPositioner = null;
        state.lastPointer = null;
        container.innerHTML = '';

        const chain = state.chain || { nodes: [], links: [] };
        const nodes = Array.isArray(chain.nodes) ? chain.nodes : [];
        const links = Array.isArray(chain.links) ? chain.links : [];

        if (nodes.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'scene-empty';
            empty.textContent = t('chain.empty');
            container.appendChild(empty);
            return;
        }

        const tooltip = document.createElement('div');
        tooltip.className = 'scene__tooltip';
        container.appendChild(tooltip);
        state.tooltip = tooltip;

        const width = container.clientWidth;
        const height = container.clientHeight;
        const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
        renderer.setSize(width, height);
        container.appendChild(renderer.domElement);

        const scene = new THREE.Scene();
        const camera = new THREE.PerspectiveCamera(55, width / height, 0.1, 1000);
        camera.position.set(0, 0, 28);

        const ambient = new THREE.AmbientLight(0x6080ff, 0.9);
        scene.add(ambient);
        const pointLight = new THREE.PointLight(0x6fffe9, 1.4, 200);
        pointLight.position.set(12, 10, 16);
        scene.add(pointLight);

        const meshes = [];
        const nodeMap = new Map();
        const radius = Math.max(5, nodes.length * 0.9);
        const colors = {
            observation: 0x59b7ff,
            reasoning: 0x6fffe9,
            tool: 0xffd86f,
            trade: 0xff6f91,
            decision: 0x9c6fff,
            step: 0x5f89ff,
        };

        nodes.forEach((node, index) => {
            const angle = (index / Math.max(1, nodes.length)) * Math.PI * 2;
            const elevation = ((index % 5) - 2) * 2.2;
            const x = Math.cos(angle) * radius;
            const y = elevation;
            const z = Math.sin(angle) * radius * 0.6;

            const geometry = new THREE.SphereGeometry(0.9, 32, 32);
            const material = new THREE.MeshPhongMaterial({
                color: colors[node.type] || 0x61bdff,
                emissive: 0x050505,
                emissiveIntensity: 0.6,
                shininess: 80,
            });
            const sphere = new THREE.Mesh(geometry, material);
            sphere.position.set(x, y, z);
            sphere.userData = node;
            scene.add(sphere);
            meshes.push(sphere);
            node.position = { x, y, z };
            nodeMap.set(node.id, node);
        });

        const lineMaterial = new THREE.LineBasicMaterial({ color: 0x6fffe9, opacity: 0.45, transparent: true });
        links.forEach((link) => {
            const source = nodeMap.get(link.source);
            const target = nodeMap.get(link.target);
            if (!source || !target) return;
            const points = [];
            points.push(new THREE.Vector3(source.position.x, source.position.y, source.position.z));
            points.push(new THREE.Vector3(target.position.x, target.position.y, target.position.z));
            const geometry = new THREE.BufferGeometry().setFromPoints(points);
            const line = new THREE.Line(geometry, lineMaterial.clone());
            scene.add(line);
        });

        const raycaster = new THREE.Raycaster();
        const pointer = new THREE.Vector2();

        function positionTooltip(localX, localY) {
            if (!state.tooltip) return;
            const rect = container.getBoundingClientRect();
            const tooltipWidth = state.tooltip.offsetWidth || 180;
            const tooltipHeight = state.tooltip.offsetHeight || 96;
            const margin = 18;

            let x = localX + margin;
            let y = localY - tooltipHeight - margin;

            if (y < margin) {
                y = localY + margin;
            }

            if (x + tooltipWidth > rect.width - margin) {
                x = rect.width - tooltipWidth - margin;
            }

            if (x < margin) {
                x = margin;
            }

            if (y + tooltipHeight > rect.height - margin) {
                y = rect.height - tooltipHeight - margin;
            }

            state.tooltip.style.left = `${x}px`;
            state.tooltip.style.top = `${y}px`;
        }

        state.tooltipPositioner = positionTooltip;

        function onPointerMove(event) {
            const rect = container.getBoundingClientRect();
            pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
            pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
            raycaster.setFromCamera(pointer, camera);
            const intersects = raycaster.intersectObjects(meshes);
            if (intersects.length > 0) {
                const { label, detail } = intersects[0].object.userData;
                const raw = detail ? `${label}: ${detail}` : label || t('tooltip.default');
                const localX = event.clientX - rect.left;
                const localY = event.clientY - rect.top;
                state.lastPointer = { x: localX, y: localY };
                tooltip.style.opacity = '1';
                positionTooltip(localX, localY);
                setTooltipText(raw);
            } else {
                tooltip.style.opacity = '0';
                state.lastPointer = null;
            }
        }

        if (state.chainPointerHandler) {
            container.removeEventListener('mousemove', state.chainPointerHandler);
        }
        if (state.chainLeaveHandler) {
            container.removeEventListener('mouseleave', state.chainLeaveHandler);
        }
        container.addEventListener('mousemove', onPointerMove);
        const onPointerLeave = () => {
            tooltip.style.opacity = '0';
            state.lastPointer = null;
        };
        container.addEventListener('mouseleave', onPointerLeave);
        state.chainPointerHandler = onPointerMove;
        state.chainLeaveHandler = onPointerLeave;

        function animate() {
            state.animationFrame = requestAnimationFrame(animate);
            meshes.forEach((mesh, idx) => {
                mesh.rotation.y += 0.003;
                mesh.rotation.x += 0.002 * (idx % 2 === 0 ? 1 : -1);
            });
            scene.rotation.y += 0.0018;
            renderer.render(scene, camera);
        }
        animate();

        state.renderer = renderer;
        state.scene = scene;
        state.camera = camera;
        state.meshes = meshes;
    }

    function setTooltipText(rawText) {
        if (!state.tooltip) return;
        state.tooltip.dataset.source = rawText;
        if (state.locale === 'zh' || !needsTranslation(rawText)) {
            state.tooltip.textContent = rawText;
            state.tooltip.dataset.lang = state.locale;
            return;
        }
        state.tooltip.textContent = t('translation.loading');
        state.tooltip.dataset.lang = state.locale;
        localizeText(rawText).then((translated) => {
            if (state.tooltip && state.tooltip.dataset.source === rawText) {
                state.tooltip.textContent = translated;
                state.tooltip.dataset.lang = state.locale;
                if (state.tooltipPositioner && state.lastPointer) {
                    state.tooltipPositioner(state.lastPointer.x, state.lastPointer.y);
                }
            }
        });
    }

    function renderLocalizedText(element, text) {
        if (!element) return;
        const source = text || '';
        element.dataset.source = source;
        if (!source) {
            element.textContent = '';
            return;
        }
        if (state.locale === 'zh' || !needsTranslation(source)) {
            element.textContent = source;
            element.dataset.lang = state.locale;
            return;
        }
        element.textContent = t('translation.loading');
        element.dataset.lang = state.locale;
        localizeText(source).then((translated) => {
            if (element.dataset.source === source) {
                element.textContent = translated;
                element.dataset.lang = state.locale;
            }
        });
    }

    function renderLocalizedHTML(element, html) {
        if (!element) return;
        const parser = document.createElement('div');
        parser.innerHTML = html;
        const plain = parser.textContent || parser.innerText || '';
        if (state.locale === 'zh') {
            element.innerHTML = html;
            element.dataset.source = plain;
            element.dataset.lang = 'zh';
            return;
        }
        element.dataset.source = plain;
        if (!needsTranslation(plain)) {
            element.innerHTML = html;
            element.dataset.lang = state.locale;
            return;
        }
        element.textContent = t('translation.loading');
        element.dataset.lang = state.locale;
        localizeText(plain).then((translated) => {
            if (element.dataset.source === plain) {
                element.textContent = translated;
                element.dataset.lang = state.locale;
            }
        });
    }

    function localizeText(text) {
        if (!text) return Promise.resolve('');
        if (state.locale === 'zh' || !needsTranslation(text)) {
            return Promise.resolve(text);
        }
        const key = `${text}::${state.locale}`;
        if (state.translationCache.has(key)) {
            const cached = state.translationCache.get(key);
            if (state.translationCache.get(`${key}::fallback`)) {
                return Promise.resolve(text);
            }
            return Promise.resolve(cached);
        }
        if (state.pendingTranslations.has(key)) {
            return state.pendingTranslations.get(key);
        }
        const payload = {
            text,
            target_lang: state.locale,
        };
        const promise = fetch('/api/dashboard/translate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        })
            .then(async (resp) => {
                if (!resp.ok) {
                    return { translation: text, fallback: true };
                }
                try {
                    const data = await resp.json();
                    return {
                        translation: data.translation ?? text,
                        fallback: Boolean(data.fallback),
                    };
                } catch (err) {
                    return { translation: text, fallback: true };
                }
            })
            .then((data) => {
                const result = data.translation || text;
                state.translationCache.set(key, result);
                if (data.fallback) {
                    state.translationCache.set(`${key}::fallback`, true);
                }
                return result;
            })
            .catch(() => {
                const fallback = t('translation.error');
                state.translationCache.set(key, fallback);
                state.translationCache.set(`${key}::fallback`, true);
                return fallback;
            })
            .finally(() => {
                state.pendingTranslations.delete(key);
            });
        state.pendingTranslations.set(key, promise);
        return promise;
    }

    function needsTranslation(text) {
        if (!text) return false;
        // 如果已经主要由 ASCII 字符组成，视为无需翻译
        return /[^\x00-\x7F]/.test(text);
    }
})();
