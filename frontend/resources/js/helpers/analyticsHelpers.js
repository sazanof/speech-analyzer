import { formatDuration, formatNumber, formatPct } from './reportHelpers.js'

export const ANALYTICS_GRID = {
    columns: 12,
    gap: 12,
    rowHeight: 40,
    minCols: 1,
    maxCols: 12,
    minRows: 5,
    maxRows: 30,
    defaultCols: 6,
    defaultRows: 9
}

export const ANALYTICS_PALETTE = [
    '#f9a825',
    '#1e88e5',
    '#43a047',
    '#e53935',
    '#8e24aa',
    '#fb8c00',
    '#00897b',
    '#6d4c41',
    '#3949ab',
    '#c0ca33'
]

const SEVERITY_COLORS = {
    'Severity positive': '#2e7d32',
    'Severity none': '#9e9e9e',
    'Severity low': '#2196f3',
    'Severity medium': '#fb8c00',
    'Severity high': '#f4511e',
    'Severity critical': '#d32f2f'
}

function formatByUnit(value, unit) {
    if (value === null || value === undefined || value === '') {
        return '—'
    }
    if (unit === 'sec') {
        return formatDuration(value)
    }
    if (unit === 'pct') {
        return formatPct(value)
    }
    return formatNumber(value)
}

export function formatKpiValue(item) {
    if (!item) {
        return '—'
    }
    return formatByUnit(item.value, item.unit)
}

function translate(translateToken, value) {
    if (typeof translateToken !== 'function') {
        return value
    }
    return translateToken(value)
}

function colorForItem(item, index) {
    if (item?.key && SEVERITY_COLORS[item.key]) {
        return SEVERITY_COLORS[item.key]
    }
    return ANALYTICS_PALETTE[index % ANALYTICS_PALETTE.length]
}

function buildCartesianOption(chart, data, translateToken) {
    const horizontal = Boolean(data.horizontal)
    const categories = (data.categories || []).map(value => translate(translateToken, value))
    const series = (data.series || []).map((item, index) => {
        const unit = item.unit || null
        const series = {
            name: translate(translateToken, item.key || item.name || `series_${index}`),
            type: chart === 'line' ? 'line' : 'bar',
            smooth: chart === 'line',
            showSymbol: chart === 'line' ? categories.length <= 24 : false,
            stack: data.stacked ? 'total' : undefined,
            barMaxWidth: 28,
            itemStyle: { color: ANALYTICS_PALETTE[index % ANALYTICS_PALETTE.length] },
            data: item.data || [],
            tooltip: unit
                ? { valueFormatter: value => formatByUnit(value, unit) }
                : undefined
        }
        if (chart === 'line') {
            series.areaStyle = { opacity: 0.08 }
        }
        return series
    })

    const categoryAxis = {
        type: 'category',
        data: categories,
        axisLabel: {
            interval: 0,
            rotate: !horizontal && categories.length > 8 ? 35 : 0,
            width: horizontal ? 160 : 90,
            overflow: 'truncate'
        }
    }
    const valueAxis = { type: 'value', minInterval: 1 }

    return {
        tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
        legend: series.length > 1 || data.stacked ? { type: 'scroll', bottom: 0 } : undefined,
        grid: {
            left: horizontal ? 170 : 50,
            right: 24,
            top: 24,
            bottom: series.length > 1 || data.stacked ? 56 : 40,
            containLabel: false
        },
        xAxis: horizontal ? valueAxis : categoryAxis,
        yAxis: horizontal
            ? { ...categoryAxis, inverse: true, axisLabel: { width: 160, overflow: 'truncate' } }
            : valueAxis,
        series
    }
}

function buildPieOption(data, translateToken) {
    const items = data.items || []
    return {
        tooltip: { trigger: 'item' },
        legend: { type: 'scroll', bottom: 0 },
        series: [
            {
                type: 'pie',
                radius: [ '40%', '68%' ],
                center: [ '50%', '44%' ],
                label: { show: false },
                data: items.map((item, index) => ({
                    name: translate(translateToken, item.key || item.name),
                    value: Number(item.value) || 0,
                    itemStyle: { color: colorForItem(item, index) }
                }))
            }
        ]
    }
}

function buildHeatmapOption(data, translateToken) {
    const values = data.values || []
    const maxValue = values.reduce((result, row) => Math.max(result, Number(row[2]) || 0), 0)
    return {
        tooltip: { position: 'top' },
        grid: { left: 60, right: 20, top: 16, bottom: 64 },
        xAxis: {
            type: 'category',
            data: data.x || [],
            splitArea: { show: true }
        },
        yAxis: {
            type: 'category',
            data: (data.y || []).map(value => translate(translateToken, value)),
            splitArea: { show: true }
        },
        visualMap: {
            min: 0,
            max: Math.max(1, maxValue),
            calculable: true,
            orient: 'horizontal',
            left: 'center',
            bottom: 0,
            inRange: {
                color: [ '#fff8e1', '#ffca28', '#fb8c00', '#e53935' ]
            }
        },
        series: [
            {
                type: 'heatmap',
                data: values,
                emphasis: {
                    itemStyle: { shadowBlur: 8, shadowColor: 'rgba(0,0,0,0.35)' }
                }
            }
        ]
    }
}

export function buildAnalyticsOption(result, translateToken) {
    if (!result || !result.data || result.chart === 'kpi') {
        return null
    }
    const { chart, data } = result
    if (chart === 'pie') {
        return buildPieOption(data, translateToken)
    }
    if (chart === 'heatmap') {
        return buildHeatmapOption(data, translateToken)
    }
    return buildCartesianOption(chart, data, translateToken)
}

export function kpiColor(index) {
    const colors = [ 'primary', 'info', 'success', 'error', 'deep-orange', 'teal', 'purple', 'blue-grey' ]
    return colors[index % colors.length]
}
