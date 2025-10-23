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
        meshes: [],
        animationFrame: null,
        locale: 'zh',
        translationCache: new Map(),
        pendingTranslations: new Map(),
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
            'insight.model': '模型',
            'insight.reasoning': '推理轨迹',
            'charts.legend.equity': '权益',
            'charts.legend.cash': '现金',
            'charts.legend.placeholder': '暂无数据',
            'error.load_failed': '⚠️ 无法加载数据',
            'chain.empty': '暂无推理链路数据',
            'tooltip.default': '无详情',
            'translation.loading': '翻译中…',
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
            'insight.model': 'Model',
            'insight.reasoning': 'Reasoning Trace',
            'charts.legend.equity': 'Equity',
            'charts.legend.cash': 'Cash',
            'charts.legend.placeholder': 'No data',
            'error.load_failed': '⚠️ Failed to load data',
            'chain.empty': 'No reasoning chain available',
            'tooltip.default': 'No detail',
            'translation.loading': 'Translating…',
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

    document.addEventListener('DOMContentLoaded', () => {
        setupLanguageSwitch();
        applyLocale();
        loadDashboard();
    });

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
        document.querySelectorAll('[data-i18n]').forEach((el) => {
            const key = el.dataset.i18n;
            if (!key) return;
            el.innerHTML = t(key);
        });
        if (state.summary) {
            renderMetricsLabels();
        }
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

    async function fetchJSON(url) {
        const response = await fetch(url, { cache: 'no-store' });
        if (!response.ok) {
            throw new Error(`${t('error.load_failed')}: ${url} (${response.status})`);
        }
        return response.json();
    }

    async function loadDashboard() {
        try {
            const [summary, timeline, performance, chain] = await Promise.all([
                fetchJSON('/api/dashboard/summary'),
                fetchJSON('/api/dashboard/timeline?limit=25'),
                fetchJSON('/api/dashboard/performance?limit=240'),
                fetchJSON('/api/dashboard/chain'),
            ]);
            state.summary = summary;
            state.timeline = timeline;
            state.performance = performance;
            state.chain = chain;
            renderAll();
        } catch (error) {
            console.error(error);
            renderError(error);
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

            const metaRow = document.createElement('div');
            metaRow.className = 'timeline-card__meta';
            const badge = document.createElement('span');
            badge.className = `badge ${badgeByAction(item.decision?.action)}`;
            badge.textContent = (item.decision?.action || 'UNKNOWN').toUpperCase();
            metaRow.appendChild(badge);

            const timeNode = document.createElement('span');
            timeNode.textContent = formatTime(item.created_at);
            metaRow.appendChild(timeNode);

            const modelNode = document.createElement('span');
            renderLocalizedText(modelNode, `${t('timeline.model')}: ${item.llm?.model || '-'}`);
            metaRow.appendChild(modelNode);

            const confidenceNode = document.createElement('span');
            confidenceNode.textContent = `${t('timeline.confidence')}: ${(item.decision?.confidence ?? 0).toFixed(2)}`;
            metaRow.appendChild(confidenceNode);

            card.appendChild(metaRow);

            const summaryNode = document.createElement('p');
            summaryNode.className = 'timeline-card__summary';
            renderLocalizedText(summaryNode, item.summary || '-');
            card.appendChild(summaryNode);

            const detailGrid = document.createElement('div');
            detailGrid.className = 'detail-grid';
            renderTradesMini(detailGrid, item.trades);
            renderStepsMini(detailGrid, item.steps);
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

    function renderTradesMini(container, trades) {
        if (!trades || trades.length === 0) return;
        trades.forEach((trade) => {
            const row = document.createElement('div');
            row.className = 'detail-grid__row';
            const left = document.createElement('span');
            renderLocalizedText(left, `${trade.side || 'NA'} ${trade.symbol || '-'}`);
            const right = document.createElement('span');
            right.textContent = String(trade.quantity ?? 0);
            row.append(left, right);
            container.appendChild(row);
        });
    }

    function renderStepsMini(container, steps) {
        if (!steps || steps.length === 0) return;
        steps.slice(0, 3).forEach((step) => {
            const row = document.createElement('div');
            row.className = 'detail-grid__row';
            const nameSpan = document.createElement('span');
            renderLocalizedText(nameSpan, step.name || step.action || '-');
            const statusSpan = document.createElement('span');
            statusSpan.textContent = step.status || '';
            row.append(nameSpan, statusSpan);
            container.appendChild(row);
        });
    }

    function renderLatestInsight() {
        const container = document.getElementById('latest-insight');
        if (!container || !state.summary || !state.summary.latest_plan) return;
        const plan = state.summary.latest_plan;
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

    function renderChain() {
        const container = document.getElementById('chain-scene');
        if (!container) return;
        if (state.animationFrame) cancelAnimationFrame(state.animationFrame);
        if (state.renderer) {
            state.renderer.dispose();
            container.innerHTML = '';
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

        const chain = state.chain || { nodes: [], links: [] };
        const nodes = Array.isArray(chain.nodes) ? chain.nodes : [];
        const links = Array.isArray(chain.links) ? chain.links : [];

        if (nodes.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'scene-empty';
            empty.textContent = t('chain.empty');
            container.appendChild(empty);
        }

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

        function onPointerMove(event) {
            const rect = renderer.domElement.getBoundingClientRect();
            pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
            pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
            raycaster.setFromCamera(pointer, camera);
            const intersects = raycaster.intersectObjects(meshes);
            if (intersects.length > 0) {
                const { label, detail } = intersects[0].object.userData;
                const raw = detail ? `${label}: ${detail}` : label || t('tooltip.default');
                tooltip.style.left = `${event.clientX - rect.left}px`;
                tooltip.style.top = `${event.clientY - rect.top}px`;
                tooltip.style.opacity = '1';
                setTooltipText(raw);
            } else {
                tooltip.style.opacity = '0';
            }
        }

        container.addEventListener('mousemove', onPointerMove);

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
        if (state.locale === 'zh') {
            state.tooltip.textContent = rawText;
            state.tooltip.dataset.lang = 'zh';
            return;
        }
        state.tooltip.textContent = t('translation.loading');
        state.tooltip.dataset.lang = state.locale;
        localizeText(rawText).then((translated) => {
            if (state.tooltip && state.tooltip.dataset.source === rawText) {
                state.tooltip.textContent = translated;
                state.tooltip.dataset.lang = state.locale;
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
        if (state.locale === 'zh') {
            element.textContent = source;
            return;
        }
        element.textContent = t('translation.loading');
        localizeText(source).then((translated) => {
            if (element.dataset.source === source) {
                element.textContent = translated;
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
            return;
        }
        element.dataset.source = plain;
        element.textContent = t('translation.loading');
        localizeText(plain).then((translated) => {
            if (element.dataset.source === plain) {
                element.textContent = translated;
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
            return Promise.resolve(state.translationCache.get(key));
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
            .then((resp) => resp.json())
            .then((data) => {
                const result = data.translation || text;
                state.translationCache.set(key, result);
                return result;
            })
            .catch(() => text)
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
