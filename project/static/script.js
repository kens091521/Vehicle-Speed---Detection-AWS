const $ = (selector) => document.querySelector(selector);
const apiBase = "https://pacpn7i35c.execute-api.ap-southeast-2.amazonaws.com";
const state = {
    chart: null,
    refreshTimer: null,
    refreshMs: 30000,
    colors: [
        "#5EA0FF",
        "#7C4DFF",
        "#24C78B",
        "#FFB020",
        "#FF5D73",
        "#00C2FF",
        "#B084FF",
        "#39D98A",
        "#FFD166",
        "#EF476F",
    ],
    lastAlertKey: "",
};

function setStatus(message, type = "normal") {
    const status = $("#status");
    const pill = $("#statusPill");
    status.textContent = message;

    pill.textContent =
        type === "error"
            ? "Error"
            : type === "loading"
                ? "Loading"
                : "Playback Mode";

    pill.className = "pill";
    if (type === "error") {
        pill.classList.add("pill-danger");
    }
}

function formatDisplayTime(value) {
    if (!value) return "--";
    return String(value).replace("T", " ");
}

function toApiDatetime(value) {
    if (!value) return "";
    return `${String(value).replace("T", " ")}:00`;
}

async function fetchJson(url, options = {}) {
    try {
        const res = await fetch(url, {
            method: "GET",
            mode: "cors"
        });

        console.log("STATUS:", res.status, url);

        const text = await res.text();

        if (!res.ok) {
            console.error("ERROR RESPONSE:", text);
            throw new Error(`HTTP ${res.status}: ${text}`);
        }

        try {
            return JSON.parse(text);
        } catch {
            return text;
        }

    } catch (err) {
        console.error("FETCH FAILED:", err);
        throw err;
    }
}

function safeNum(value) {
    const n = Number(value);
    return Number.isFinite(n) ? n : 0;
}

function groupByDriver(speedRows) {
    const bucket = {};

    for (const row of speedRows) {
        const driver = row.driverID || row.carPlateNumber || "Unknown";
        const plate = row.carPlateNumber || "-";
        const time = formatDisplayTime(row.Time || row.time || "");
        const speed = safeNum(row.Speed);

        if (!bucket[driver]) {
            bucket[driver] = {
                driver,
                plate,
                points: [],
            };
        }

        bucket[driver].points.push({ time, speed });
    }

    for (const key of Object.keys(bucket)) {
        bucket[key].points.sort((a, b) => a.time.localeCompare(b.time));
    }

    return bucket;
}

function renderSummaryTable(rows) {
    const tbody = $("#summaryTable tbody");
    tbody.innerHTML = "";

    for (const row of rows) {
        const driverID = row.driverID ?? row.DriverID ?? "-";
        const carPlateNumber =
            row.carPlateNumber ?? row.carPlate ?? row.Plate ?? "-";
        const overspeedCount = safeNum(
            row.overspeed_count ?? row.overspeedCount ?? row.overspeed,
        );
        const fatigueCount = safeNum(
            row.fatigue_count ?? row.fatigueCount ?? row.fatigue,
        );
        const overspeedTime = safeNum(
            row.overspeed_time ?? row.totalOverspeedTime ?? row.overspeedTime,
        );
        const neutralSlideTime = safeNum(
            row.neutral_slide_time ??
            row.totalNeutralSlideTime ??
            row.neutralSlideTime,
        );

        const tr = document.createElement("tr");
        tr.innerHTML = `
            <td>${driverID}</td>
            <td>${carPlateNumber}</td>
            <td>${overspeedCount}</td>
            <td>${fatigueCount}</td>
            <td>${overspeedTime}</td>
            <td>${neutralSlideTime}</td>
          `;
        tbody.appendChild(tr);
    }

    $("#summaryCountPill").textContent = `${rows.length} rows`;
}

function renderOverspeedTable(rows) {
    const tbody = $("#overspeedTable tbody");
    tbody.innerHTML = "";

    for (const row of rows) {
        const tr = document.createElement("tr");
        tr.classList.add("danger-row");
        tr.innerHTML = `
            <td>${row.driverID ?? "-"}</td>
            <td>${row.carPlateNumber ?? "-"}</td>
            <td>${safeNum(row.Speed).toFixed(0)} km/h</td>
            <td>${formatDisplayTime(row.Time)}</td>
            <td>${row.record_date ?? "-"}</td>
          `;
        tbody.appendChild(tr);
    }

    $("#overspeedCountPill").textContent = `${rows.length} alerts`;
}

function updateKpis(summaryRows, speedRows, overspeedRows) {
    const uniqueDrivers = new Set();

    for (const row of summaryRows) {
        if (row.driverID) uniqueDrivers.add(row.driverID);
    }
    for (const row of speedRows) {
        if (row.driverID) uniqueDrivers.add(row.driverID);
    }

    let totalFatigue = 0;
    for (const row of summaryRows) {
        totalFatigue += safeNum(
            row.fatigue_count ?? row.fatigueCount ?? row.fatigue,
        );
    }

    let maxSpeed = 0;
    for (const row of speedRows) {
        maxSpeed = Math.max(maxSpeed, safeNum(row.Speed));
    }

    $("#kpiDrivers").textContent = uniqueDrivers.size;
    $("#kpiOverspeed").textContent = overspeedRows.length;
    $("#kpiFatigue").textContent = totalFatigue;
    $("#kpiMaxSpeed").textContent = maxSpeed.toFixed(0);
}

function renderAlert(overspeedRows) {
    const host = $("#overspeedAlertHost");

    if (!overspeedRows.length) {
        host.classList.remove("show");
        host.textContent = "";
        state.lastAlertKey = "";
        return;
    }

    const maxSpeed = Math.max(
        ...overspeedRows.map((r) => safeNum(r.Speed)),
    );
    const latest = overspeedRows
        .slice()
        .sort((a, b) =>
            formatDisplayTime(b.Time).localeCompare(formatDisplayTime(a.Time)),
        )[0];

    const alertKey = `${overspeedRows.length}-${latest?.driverID ?? ""}-${latest?.Time ?? ""}-${maxSpeed}`;
    if (alertKey === state.lastAlertKey) {
        host.classList.add("show");
        return;
    }

    state.lastAlertKey = alertKey;
    host.innerHTML = `
          ⚠ 超速警告：偵測到 ${overspeedRows.length} 筆超速事件。
          最高速度：<strong>${maxSpeed.toFixed(0)} km/h</strong>。
          最新駕駛：<strong>${latest?.driverID ?? "Unknown"}</strong>
          時間：<strong>${formatDisplayTime(latest?.Time)}</strong>。
        `;
    host.classList.add("show");
}

function renderChart(speedRows) {
    const maxPoints = 200;
    const grouped = groupByDriver(speedRows);
    const groupedList = Object.values(grouped);

    // 先產生 allTimes
    const allTimes = [
        ...new Set(groupedList.flatMap((d) => d.points.map((p) => p.time))),
    ];
    allTimes.sort((a, b) => a.localeCompare(b));

    // 若無資料，清空圖表並 return
    if (!allTimes.length || !groupedList.length) {
        if (state.chart) {
            state.chart.data.labels = [];
            state.chart.data.datasets = [];
            state.chart.update();
        }
        return;
    }

    // 處理 labels 縮減
    let labels = allTimes;
    if (labels.length > maxPoints) {
        const step = Math.ceil(labels.length / maxPoints);
        labels = labels.filter((_, i) => i % step === 0);
    }

    const datasets = groupedList.map((driverBlock, idx) => {
        const timeToSpeed = new Map(
            driverBlock.points.map((p) => [p.time, p.speed]),
        );
        return {
            label: `${driverBlock.driver} (${driverBlock.plate})`,
            data: labels.map((t) =>
                timeToSpeed.has(t) ? timeToSpeed.get(t) : null,
            ),
            borderColor: state.colors[idx % state.colors.length],
            backgroundColor: state.colors[idx % state.colors.length],
            borderWidth: 2.5,
            pointRadius: 2,
            pointHoverRadius: 4,
            tension: 0.28,
            fill: false,
            spanGaps: true,
        };
    });

    if (state.chart) {
        state.chart.data.labels = labels;
        state.chart.data.datasets = datasets;
        state.chart.update();
        return;
    }

    const ctx = $("#speedChart").getContext("2d");
    state.chart = new Chart(ctx, {
        type: "line",
        data: {
            labels: labels,
            datasets,
        },
        options: {
            maintainAspectRatio: false,
            responsive: true,
            interaction: {
                mode: "nearest",
                intersect: false,
            },
            plugins: {
                legend: {
                    position: "top",
                    labels: {
                        color: "#ecf2ff",
                        boxWidth: 14,
                        boxHeight: 14,
                        usePointStyle: true,
                        pointStyle: "circle",
                    },
                },
                tooltip: {
                    backgroundColor: "rgba(12,18,38,0.92)",
                    titleColor: "#ffffff",
                    bodyColor: "#dce8ff",
                    borderColor: "rgba(255,255,255,0.12)",
                    borderWidth: 1,
                },
            },
            scales: {
                x: {
                    ticks: {
                        color: "#a9b5d1",
                        maxRotation: 0,
                        autoSkip: true,
                        maxTicksLimit: 8,
                    },
                    grid: {
                        color: "rgba(255,255,255,0.06)",
                    },
                    title: {
                        display: true,
                        text: "Time",
                        color: "#dce8ff",
                    },
                },
                y: {
                    beginAtZero: true,
                    ticks: {
                        color: "#a9b5d1",
                    },
                    grid: {
                        color: "rgba(255,255,255,0.06)",
                    },
                    title: {
                        display: true,
                        text: "Speed (km/h)",
                        color: "#dce8ff",
                    },
                },
            },
        },
    });

    chart = state.chart;
    enableNativeInteractions(ctx.canvas);
}

async function loadMeta() {
    try {

        const meta = await fetchJson(`${apiBase}/query?type=meta`);
        const minTime = meta.min_time || meta.minTime || "";
        const maxTime = meta.max_time || meta.maxTime || "";
        $("#metaRange").textContent =
            minTime && maxTime ? `${minTime} → ${maxTime}` : "Playback";

        // Pre-fill query range so chart can render full time-series instead of one playback snapshot.
        const startEl = $("#start");
        const endEl = $("#end");
        if (minTime) {
            const localMin = minTime.replace(" ", "T").slice(0, 16);
            startEl.min = localMin;
            endEl.min = localMin;
        }
        if (maxTime) {
            const localMax = maxTime.replace(" ", "T").slice(0, 16);
            startEl.max = localMax;
            endEl.max = localMax;
            if (!endEl.value) endEl.value = localMax;

            // Default to latest 1 hour for monitoring responsiveness.
            if (!startEl.value) {
                const maxDt = new Date(localMax);
                if (!Number.isNaN(maxDt.getTime())) {
                    const startDt = new Date(maxDt.getTime() - 60 * 60 * 1000);
                    const pad = (v) => String(v).padStart(2, "0");
                    const startLocal = `${startDt.getFullYear()}-${pad(startDt.getMonth() + 1)}-${pad(startDt.getDate())}T${pad(startDt.getHours())}:${pad(startDt.getMinutes())}`;
                    startEl.value =
                        startEl.min && startLocal < startEl.min
                            ? startEl.min
                            : startLocal;
                }
            }
        }
    } catch {
        $("#metaRange").textContent = "Playback";
    }
}

async function loadDashboard() {
    try {

        const startVal = $("#start").value;
        const endVal = $("#end").value;
        const isQueryMode = Boolean(startVal && endVal);

        if (!isQueryMode) {
            setStatus(
                "請先選擇開始及結束時間，以圖表顯示指定期間的每位駕駛速度。",
                "error",
            );
            return;
        }

        setStatus("載入指定期間速度資料中...", "loading");

        // 這裡假設 driverID 由 UI 提供，否則可預設一個 driverID 或遍歷所有 driverID 查詢
        // 這裡以 driverID = "D001" 為例
        const driverID = "D001";

        // 查 summary
        const summaryRows = await fetchJson(`${apiBase}/query?type=summary`);

        // 查 speed
        const speedRows = await fetchJson(`${apiBase}/query?type=speed`);

        // 查 overspeed（假設 overspeed 仍由 speedRows 過濾）
        const overspeedRows = Array.isArray(speedRows)
            ? speedRows.filter(row => safeNum(row.Speed) > 80) // 80 km/h 為超速門檻，可依需求調整
            : [];

        renderSummaryTable(Array.isArray(summaryRows) ? summaryRows : []);
        renderOverspeedTable(
            Array.isArray(overspeedRows) ? overspeedRows : [],
        );
        renderChart(Array.isArray(speedRows) ? speedRows : []);
        renderAlert(Array.isArray(overspeedRows) ? overspeedRows : []);
        updateKpis(
            Array.isArray(summaryRows) ? summaryRows : [],
            Array.isArray(speedRows) ? speedRows : [],
            Array.isArray(overspeedRows) ? overspeedRows : [],
        );

        $("#time").textContent = formatDisplayTime(toApiDatetime(endVal));
        setStatus(
            `監控中（每 30 秒更新）- ${new Date().toLocaleTimeString()}`,
        );
    } catch (err) {
        console.error(err);
        setStatus(`Failed to load dashboard: ${err.message}`, "error");
    }
}

async function resetPlayback() {
    try {
        await fetchJson("/api/reset-playback");
        await loadDashboard();
    } catch (err) {
        console.error(err);
        setStatus(`Failed to reset playback: ${err.message}`, "error");
    }
}

function startAutoRefresh() {
    if (state.refreshTimer) clearInterval(state.refreshTimer);
    state.refreshTimer = setInterval(async () => {
        await loadDashboard();
    }, state.refreshMs);
}

$("#searchBtn").addEventListener("click", loadDashboard);
$("#resetBtn").addEventListener("click", resetPlayback);

window.addEventListener("DOMContentLoaded", async () => {
    $("#time").textContent = "--";
    await loadMeta();
    await loadDashboard();
    startAutoRefresh();
});

function enableNativeInteractions(canvas) {
    if (!canvas) return;

    nativeInteractionBound = true;

    let isPanning = false;
    let panStartX = 0;
    let panStartMin;
    let panStartMax;

    const getBounds = () => {
        const total = chart?.data?.labels?.length || 0;
    };
            const summaryRows = await fetchJson(`${apiBase}/query?type=summary`);
            const summaryRows = await fetchJson(`${apiBase}/query?type=summary`);
        const scale = chart?.scales?.x;
            const speedRows = await fetchJson(`${apiBase}/query?type=speed`);
            const speedRows = await fetchJson(`${apiBase}/query?type=speed`);
        const bounds = getBounds();

        return {
            scale,
            bounds,
            currentMin: scale.min ?? bounds.min,
            currentMax: scale.max ?? bounds.max,
        };
    };

    // =========================
    // 🔍 ZOOM (Shift + wheel)
    // =========================
    canvas.addEventListener(
        "wheel",
        (event) => {
            if (!event.shiftKey) return;

            const rangeInfo = getCurrentRange();
            if (!rangeInfo) return;

            event.preventDefault();

            const { bounds, currentMin, currentMax } = rangeInfo;
            const range = currentMax - currentMin;

            if (range <= 0) return;

            const zoomFactor = event.deltaY < 0 ? 0.8 : 1.2;
            const newRange = Math.max(10, range * zoomFactor);
            const center = (currentMin + currentMax) / 2;

            let min = center - newRange / 2;
            let max = center + newRange / 2;

            if (min < bounds.min) {
                max += bounds.min - min;
                min = bounds.min;
            }

            if (max > bounds.max) {
                min -= max - bounds.max;
                max = bounds.max;
            }

            chart.options.scales.x.min = min;
            chart.options.scales.x.max = max;
            chart.update("none");
        },
        { passive: false },
    );

    // =========================
    // 🖐️ PAN (drag)
    // =========================
    canvas.addEventListener("mousedown", (e) => {
        const rangeInfo = getCurrentRange();
        if (!rangeInfo) return;

        isPanning = true;
        panStartX = e.clientX;
        panStartMin = rangeInfo.currentMin;
        panStartMax = rangeInfo.currentMax;

        canvas.style.cursor = "grabbing";
    });

    window.addEventListener("mousemove", (e) => {
        if (!isPanning) return;

        const bounds = getBounds();
        const width = canvas.clientWidth || 1;
        const range = panStartMax - panStartMin;

        const dx = e.clientX - panStartX;
        const shift = (dx / width) * range;

        let min = panStartMin - shift;
        let max = panStartMax - shift;

        if (min < bounds.min) {
            max += bounds.min - min;
            min = bounds.min;
        }

        if (max > bounds.max) {
            min -= max - bounds.max;
            max = bounds.max;
        }

        chart.options.scales.x.min = min;
        chart.options.scales.x.max = max;
        chart.update("none");
    });

    window.addEventListener("mouseup", () => {
        isPanning = false;
        canvas.style.cursor = "default";
    });
}