<script>
import ReportChart from './ReportChart.vue'
import ReportKpi from './ReportKpi.vue'
import {
    ANALYTICS_GRID,
    buildAnalyticsOption,
    formatKpiValue,
    kpiColor
} from '@/helpers/analyticsHelpers.js'

export default {
    name: 'AnalyticsWidget',
    components: { ReportChart, ReportKpi },
    props: {
        widget: {
            type: Object,
            required: true
        },
        state: {
            type: Object,
            default: () => ({ loading: false, data: null, error: null })
        },
        typeMeta: {
            type: Object,
            default: null
        }
    },
    emits: [ 'refresh', 'edit', 'delete', 'resize' ],
    data() {
        return {
            resizing: false,
            localCols: this.normalizeCols(this.widget.cols),
            localRows: this.normalizeRows(this.widget.rows),
            resizeStart: null
        }
    },
    computed: {
        result() {
            return this.state?.data || null
        },
        chart() {
            return this.result?.chart || null
        },
        chartData() {
            return this.result?.data || null
        },
        isKpi() {
            return this.chart === 'kpi'
        },
        hasData() {
            if (!this.chartData) {
                return false
            }
            if (this.isKpi) {
                return (this.chartData.items || []).length > 0
            }
            if (this.chart === 'pie') {
                return (this.chartData.items || []).some(item => Number(item.value) > 0)
            }
            if (this.chart === 'heatmap') {
                return (this.chartData.values || []).length > 0
            }
            return (this.chartData.series || []).some(series =>
                (series.data || []).some(value =>
                    value !== null && value !== undefined && Number(value) !== 0
                )
            )
        },
        option() {
            if (!this.result || this.isKpi || !this.hasData) {
                return null
            }
            return buildAnalyticsOption(this.result, this.translateToken)
        },
        title() {
            if (this.widget.title) {
                return this.widget.title
            }
            if (this.typeMeta?.title_key) {
                return this.translateToken(this.typeMeta.title_key)
            }
            return this.widget.widget_type
        },
        periodLabel() {
            const preset = this.widget.period_preset
            if (preset === 'hour') {
                return this.$t('Last hour')
            }
            if (preset === 'day') {
                return this.$t('Last 24 hours')
            }
            if (preset === 'week') {
                return this.$t('Last 7 days')
            }
            return this.$t('Last N days', { days: this.widget.period_days })
        },
        gridCols() {
            return this.resizing ? this.localCols : this.normalizeCols(this.widget.cols)
        },
        gridRows() {
            return this.resizing ? this.localRows : this.normalizeRows(this.widget.rows)
        },
        gridStyle() {
            return {
                gridColumn: `span ${this.gridCols}`,
                gridRow: `span ${this.gridRows}`
            }
        }
    },
    watch: {
        'widget.cols'(value) {
            if (!this.resizing) {
                this.localCols = this.normalizeCols(value)
            }
        },
        'widget.rows'(value) {
            if (!this.resizing) {
                this.localRows = this.normalizeRows(value)
            }
        }
    },
    beforeUnmount() {
        this.detachResizeListeners()
    },
    methods: {
        formatKpiValue,
        kpiColor,
        clamp(value, min, max) {
            return Math.min(Math.max(value, min), max)
        },
        normalizeCols(value) {
            const number = Number(value)
            return this.clamp(
                Number.isFinite(number) && number > 0 ? Math.round(number) : ANALYTICS_GRID.defaultCols,
                ANALYTICS_GRID.minCols,
                ANALYTICS_GRID.maxCols
            )
        },
        normalizeRows(value) {
            const number = Number(value)
            return this.clamp(
                Number.isFinite(number) && number > 0 ? Math.round(number) : ANALYTICS_GRID.defaultRows,
                ANALYTICS_GRID.minRows,
                ANALYTICS_GRID.maxRows
            )
        },
        translateToken(value) {
            if (value === null || value === undefined) {
                return ''
            }
            const text = String(value)
            return this.$te(text) ? this.$t(text) : text
        },
        kpiLabel(item) {
            if (item?.key && this.$te(item.key)) {
                return this.$t(item.key)
            }
            return item?.label || item?.key || ''
        },
        startResize(event) {
            if (event.button !== undefined && event.button !== 0) {
                return
            }
            event.preventDefault()
            event.stopPropagation()
            const grid = this.$el.closest('.analytics-grid')
            const gridWidth = grid?.getBoundingClientRect().width || this.$el.getBoundingClientRect().width
            const colWidth = (
                gridWidth - ANALYTICS_GRID.gap * (ANALYTICS_GRID.columns - 1)
            ) / ANALYTICS_GRID.columns
            this.resizing = true
            this.localCols = this.gridCols
            this.localRows = this.gridRows
            this.resizeStart = {
                x: event.clientX,
                y: event.clientY,
                cols: this.localCols,
                rows: this.localRows,
                stepX: colWidth + ANALYTICS_GRID.gap,
                stepY: ANALYTICS_GRID.rowHeight + ANALYTICS_GRID.gap
            }
            window.addEventListener('pointermove', this.onResizeMove)
            window.addEventListener('pointerup', this.stopResize)
            window.addEventListener('pointercancel', this.stopResize)
        },
        onResizeMove(event) {
            if (!this.resizeStart) {
                return
            }
            const deltaX = event.clientX - this.resizeStart.x
            const deltaY = event.clientY - this.resizeStart.y
            this.localCols = this.clamp(
                this.resizeStart.cols + Math.round(deltaX / this.resizeStart.stepX),
                ANALYTICS_GRID.minCols,
                ANALYTICS_GRID.maxCols
            )
            this.localRows = this.clamp(
                this.resizeStart.rows + Math.round(deltaY / this.resizeStart.stepY),
                ANALYTICS_GRID.minRows,
                ANALYTICS_GRID.maxRows
            )
        },
        stopResize() {
            this.detachResizeListeners()
            if (!this.resizeStart) {
                return
            }
            const cols = this.localCols
            const rows = this.localRows
            const changed = cols !== this.normalizeCols(this.widget.cols)
                || rows !== this.normalizeRows(this.widget.rows)
            this.resizing = false
            this.resizeStart = null
            if (changed) {
                this.$emit('resize', { cols, rows })
            }
        },
        detachResizeListeners() {
            window.removeEventListener('pointermove', this.onResizeMove)
            window.removeEventListener('pointerup', this.stopResize)
            window.removeEventListener('pointercancel', this.stopResize)
        }
    }
}
</script>

<template>
    <div
        class="analytics-widget"
        :class="{ 'widget-resizing': resizing }"
        :style="gridStyle">
        <VCard
            class="analytics-widget-card"
            variant="elevated">
            <VProgressLinear
                v-if="state?.loading"
                indeterminate
                color="yellow-darken-2" />
            <VCardTitle class="d-flex align-start text-subtitle-1 widget-header">
                <span
                    class="widget-drag-handle"
                    :title="$t('Drag widget')">
                    <VIcon
                        icon="mdi-drag"
                        size="18"
                        class="text-medium-emphasis" />
                </span>
                <div class="flex-grow-1 min-width-0">
                    <div class="text-truncate">{{ title }}</div>
                    <div class="text-caption text-medium-emphasis text-truncate">
                        {{ widget.search_name }} · {{ periodLabel }}
                    </div>
                </div>
                <VMenu>
                    <template #activator="{ props }">
                        <VBtn
                            v-bind="props"
                            icon="mdi-dots-vertical"
                            density="comfortable"
                            variant="plain"
                            color="default" />
                    </template>
                    <VList density="compact">
                        <VListItem
                            prepend-icon="mdi-refresh"
                            :title="$t('Refresh')"
                            @click="$emit('refresh')" />
                        <VListItem
                            prepend-icon="mdi-pencil"
                            :title="$t('Edit')"
                            @click="$emit('edit')" />
                        <VListItem
                            prepend-icon="mdi-trash-can"
                            :title="$t('Delete')"
                            @click="$emit('delete')" />
                    </VList>
                </VMenu>
            </VCardTitle>
            <VCardText
                class="pt-0 widget-body"
                :class="{ 'widget-body-scroll': isKpi }">
                <VAlert
                    v-if="state?.error"
                    type="error"
                    variant="tonal"
                    density="compact"
                    :text="state.error" />
                <div
                    v-else-if="!result"
                    class="d-flex align-center justify-center text-medium-emphasis widget-empty">
                    <VProgressCircular
                        v-if="state?.loading"
                        indeterminate
                        color="yellow-darken-2" />
                    <span v-else>{{ $t('No data') }}</span>
                </div>
                <template v-else-if="isKpi">
                    <VRow
                        v-if="hasData"
                        dense>
                        <VCol
                            v-for="(item, index) in chartData.items"
                            :key="item.key || index"
                            cols="6"
                            md="4">
                            <ReportKpi
                                :label="kpiLabel(item)"
                                :value="formatKpiValue(item)"
                                :icon="typeMeta?.icon || 'mdi-chart-box-outline'"
                                :color="kpiColor(index)" />
                        </VCol>
                    </VRow>
                    <VAlert
                        v-else
                        type="info"
                        variant="tonal"
                        :text="$t('No data for the selected period')" />
                </template>
                <template v-else-if="hasData && option">
                    <div class="widget-chart">
                        <ReportChart
                            :option="option"
                            height="100%" />
                    </div>
                </template>
                <VAlert
                    v-else
                    type="info"
                    variant="tonal"
                    :text="$t('No data for the selected period')" />
            </VCardText>
            <span
                v-if="resizing"
                class="resize-badge">
                {{ gridCols }} × {{ gridRows }}
            </span>
            <div
                class="widget-resize-handle"
                :title="$t('Resize widget')"
                @pointerdown="startResize">
                <VIcon
                    icon="mdi-resize-bottom-right"
                    size="16" />
            </div>
        </VCard>
    </div>
</template>

<style scoped>
.analytics-widget {
    min-width: 0;
    height: 100%;
    position: relative;
}

.analytics-widget-card {
    display: flex;
    flex-direction: column;
    height: 100%;
    min-height: 0;
    overflow: hidden;
}

.widget-header {
    flex: 0 0 auto;
    gap: 6px;
}

.widget-drag-handle {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    align-self: center;
    cursor: grab;
    touch-action: none;
    user-select: none;
    flex: 0 0 auto;
}

.widget-body {
    flex: 1 1 auto;
    min-height: 0;
    display: flex;
    flex-direction: column;
    overflow: hidden;
}

.widget-body-scroll {
    overflow-y: auto;
}

.widget-empty {
    flex: 1 1 auto;
    min-height: 120px;
}

.widget-chart {
    flex: 1 1 auto;
    min-height: 0;
    width: 100%;
}

.widget-resize-handle {
    position: absolute;
    right: 2px;
    bottom: 2px;
    width: 24px;
    height: 24px;
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: nwse-resize;
    touch-action: none;
    user-select: none;
    color: rgba(var(--v-theme-on-surface), 0.45);
    z-index: 2;
}

.widget-resize-handle:hover {
    color: rgb(var(--v-theme-primary));
}

.widget-resizing {
    user-select: none;
    outline: 2px solid rgb(var(--v-theme-primary));
    outline-offset: 2px;
    border-radius: 12px;
}

.resize-badge {
    position: absolute;
    right: 28px;
    bottom: 8px;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 500;
    color: rgb(var(--v-theme-on-primary));
    background: rgb(var(--v-theme-primary));
    z-index: 3;
    pointer-events: none;
}

.min-width-0 {
    min-width: 0;
}
</style>
