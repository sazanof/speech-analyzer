<script>
import ReportChart from '../ReportChart.vue'
import ReportKpi from '../ReportKpi.vue'
import {
    formatNumber,
    formatPct,
    qualityColor,
    severityColor,
    severityKey
} from '@/helpers/reportHelpers.js'

export default {
    name: 'QualityReport',
    components: { ReportChart, ReportKpi },
    props: {
        filter: {
            type: Object,
            required: true
        }
    },
    data() {
        return {
            loading: false,
            report: null,
            details: false,
            selected: null
        }
    },
    computed: {
        summary() {
            return this.report?.summary || {}
        },
        managers() {
            return this.report?.managers || []
        },
        tags() {
            return this.report?.tags || []
        },
        clientTags() {
            return this.report?.client_tags || []
        },
        severity() {
            return this.report?.severity || []
        },
        matrix() {
            return this.report?.matrix || { managers: [], tags: [], cells: [] }
        },
        hasData() {
            return (this.summary.calls_total || 0) > 0
        },
        managerChartRows() {
            return this.managers
                .filter(item => item.calls_analyzed > 0)
                .slice(0, 10)
                .reverse()
        },
        tagChartRows() {
            return this.tags
                .filter(item => item.kind === 'negative')
                .slice(0, 10)
        },
        dynamicsOption() {
            const dynamics = this.report?.dynamics
            if (!dynamics?.dates?.length) {
                return {}
            }
            const series = Object.fromEntries(
                (dynamics.series || []).map(item => [ item.key, item.data ])
            )
            return {
                tooltip: { trigger: 'axis' },
                legend: {
                    data: [
                        this.$t('Average quality'),
                        this.$t('Problem calls share'),
                        this.$t('Critical share')
                    ]
                },
                grid: { left: 45, right: 20, top: 50, bottom: 30 },
                xAxis: { type: 'category', data: dynamics.dates },
                yAxis: { type: 'value', min: 0, max: 100 },
                series: [
                    {
                        name: this.$t('Average quality'),
                        type: 'line',
                        smooth: true,
                        data: series.avg_quality,
                        areaStyle: { opacity: 0.08 }
                    },
                    {
                        name: this.$t('Problem calls share'),
                        type: 'line',
                        smooth: true,
                        data: series.problem_pct
                    },
                    {
                        name: this.$t('Critical share'),
                        type: 'line',
                        smooth: true,
                        data: series.critical_pct
                    }
                ]
            }
        },
        severityOption() {
            const colors = {
                positive: '#2e7d32',
                none: '#9e9e9e',
                low: '#2196f3',
                medium: '#fb8c00',
                high: '#f4511e',
                critical: '#d32f2f'
            }
            const data = this.severity
                .filter(item => item.count > 0)
                .map(item => ({
                    name: this.severityLabel(item.key),
                    value: item.count,
                    itemStyle: { color: colors[item.key] }
                }))
            if (data.length === 0) {
                return {}
            }
            return {
                tooltip: { trigger: 'item' },
                legend: { bottom: 0 },
                series: [
                    {
                        type: 'pie',
                        radius: [ '45%', '70%' ],
                        center: [ '50%', '45%' ],
                        avoidLabelOverlap: true,
                        label: { show: false },
                        data
                    }
                ]
            }
        },
        managerOption() {
            if (this.managerChartRows.length === 0) {
                return {}
            }
            return {
                tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
                grid: { left: 140, right: 30, top: 20, bottom: 30 },
                xAxis: { type: 'value', min: 0, max: 100 },
                yAxis: {
                    type: 'category',
                    data: this.managerChartRows.map(item => item.name),
                    axisLabel: { fontSize: 10 }
                },
                series: [
                    {
                        name: this.$t('Problem calls share'),
                        type: 'bar',
                        data: this.managerChartRows.map(item => item.problem_pct),
                        itemStyle: { color: '#ef6c00' }
                    }
                ]
            }
        },
        tagOption() {
            if (this.tagChartRows.length === 0) {
                return {}
            }
            return {
                tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
                grid: { left: 40, right: 20, top: 20, bottom: 100 },
                xAxis: {
                    type: 'category',
                    data: this.tagChartRows.map(item => item.name),
                    axisLabel: { rotate: 30, fontSize: 10, interval: 0 }
                },
                yAxis: { type: 'value' },
                series: [
                    {
                        name: this.$t('Calls'),
                        type: 'bar',
                        data: this.tagChartRows.map(item => item.calls),
                        itemStyle: { color: '#5e35b1' }
                    }
                ]
            }
        },
        matrixOption() {
            if (!this.matrix.cells?.length) {
                return {}
            }
            const managers = this.matrix.managers
            const tags = this.matrix.tags
            return {
                tooltip: {
                    formatter: params => {
                        const [ tagIndex, managerIndex, pct ] = params.value
                        const cell = this.matrix.cells.find(
                            item => item[0] === tagIndex && item[1] === managerIndex
                        )
                        return `${managers[managerIndex]?.name || ''}<br>${tags[tagIndex]?.name || ''}: ${pct}% (${cell?.[2] ?? 0})`
                    }
                },
                grid: { left: 150, right: 20, top: 10, bottom: 90 },
                xAxis: {
                    type: 'category',
                    data: tags.map(item => item.name),
                    axisLabel: { rotate: 30, fontSize: 10, interval: 0 }
                },
                yAxis: {
                    type: 'category',
                    data: managers.map(item => item.name),
                    axisLabel: { fontSize: 10 }
                },
                visualMap: {
                    min: 0,
                    max: 100,
                    calculable: true,
                    orient: 'horizontal',
                    left: 'center',
                    bottom: 0,
                    inRange: {
                        color: [ '#e8f5e9', '#fff9c4', '#ffcc80', '#ef9a9a', '#c62828' ]
                    }
                },
                series: [
                    {
                        type: 'heatmap',
                        data: this.matrix.cells.map(cell => [ cell[0], cell[1], cell[3] ]),
                        label: {
                            show: true,
                            formatter: params => `${params.value[2]}%`,
                            fontSize: 10
                        }
                    }
                ]
            }
        },
        matrixHeight() {
            return Math.max(320, (this.matrix.managers?.length || 0) * 34)
        }
    },
    watch: {
        filter: {
            deep: true,
            immediate: true,
            handler() {
                this.load()
            }
        }
    },
    methods: {
        formatNumber,
        formatPct,
        qualityColor,
        severityColor,
        severityKey,
        severityLabel(key) {
            return this.$t(`Severity ${key}`)
        },
        openManager(item) {
            this.selected = item
            this.details = true
        },
        async load() {
            if (!this.filter?.active_search_id) {
                return
            }
            this.loading = true
            try {
                this.report = await this.$store.dispatch('getReport', {
                    kind: 'quality',
                    payload: this.filter
                })
            } finally {
                this.loading = false
            }
        }
    }
}
</script>

<template>
    <VSheet color="transparent">
        <VAlert
            type="info"
            variant="tonal"
            icon="mdi-information-outline"
            class="mb-4">
            <div class="font-weight-medium">
                {{ $t('Quality report') }}
            </div>
            <div class="text-body-2">
                {{ $t('Quality report description') }}
            </div>
        </VAlert>

        <VProgressLinear
            v-if="loading"
            indeterminate
            color="yellow-darken-2"
            class="mb-2" />

        <VAlert
            v-if="summary.calls_analyzed && summary.scored_pct < 100"
            type="warning"
            variant="tonal"
            icon="mdi-alert-outline"
            class="mb-4"
            :text="$t('Some calls have no scored tags')" />

        <VEmptyState
            v-if="!loading && !hasData"
            icon="mdi-chart-box-outline"
            :title="$t('No data for the selected period')"
            :text="$t('Change the period or search model')" />

        <template v-else-if="report">
            <VRow density="comfortable">
                <VCol cols="12" sm="6" md="4" lg="3">
                    <ReportKpi
                        :label="$t('Calls')"
                        :value="formatNumber(summary.calls_total)"
                        :hint="$t('All calls in the search model')"
                        icon="mdi-phone"
                        color="blue-grey" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="3">
                    <ReportKpi
                        :label="$t('Analyzed')"
                        :value="formatPct(summary.coverage_pct)"
                        :hint="`${formatNumber(summary.calls_analyzed)} / ${formatNumber(summary.calls_total)}`"
                        icon="mdi-check-decagram"
                        color="teal" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="3">
                    <ReportKpi
                        :label="$t('Scored')"
                        :value="formatPct(summary.scored_pct)"
                        :hint="`${formatNumber(summary.calls_scored)} / ${formatNumber(summary.calls_analyzed)}`"
                        icon="mdi-tag-check-outline"
                        color="indigo" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="3">
                    <ReportKpi
                        :label="$t('With tags')"
                        :value="formatPct(summary.with_tags_pct)"
                        :hint="`${formatNumber(summary.calls_with_tags)} / ${formatNumber(summary.calls_analyzed)}`"
                        icon="mdi-tag-outline"
                        color="blue-grey" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="3">
                    <ReportKpi
                        :label="$t('Problem calls')"
                        :value="formatPct(summary.problem_pct)"
                        :hint="`${formatNumber(summary.problem_calls)} / ${formatNumber(summary.calls_scored)}`"
                        icon="mdi-alert-circle-outline"
                        color="orange" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="3">
                    <ReportKpi
                        :label="$t('Critical')"
                        :value="formatPct(summary.critical_pct)"
                        :hint="`${formatNumber(summary.critical_calls)} / ${formatNumber(summary.calls_scored)}`"
                        icon="mdi-alert-octagon-outline"
                        color="red" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="3">
                    <ReportKpi
                        :label="$t('Average quality')"
                        :value="summary.avg_quality === null ? '—' : summary.avg_quality"
                        :hint="$t('Among scored calls')"
                        icon="mdi-star-circle-outline"
                        color="green" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="3">
                    <ReportKpi
                        :label="$t('Average problem level')"
                        :value="summary.avg_problem_score === null ? '—' : summary.avg_problem_score"
                        :hint="$t('Among scored calls')"
                        icon="mdi-speedometer"
                        color="deep-orange" />
                </VCol>
            </VRow>

            <VRow class="mt-2">
                <VCol cols="12" lg="8">
                    <VCard>
                        <VCardTitle class="text-subtitle-1">
                            {{ $t('Quality dynamics') }}
                        </VCardTitle>
                        <VCardText>
                            <ReportChart
                                v-if="dynamicsOption.series"
                                :option="dynamicsOption" />
                            <VAlert
                                v-else
                                type="info"
                                variant="tonal"
                                :text="$t('No data for the selected period')" />
                        </VCardText>
                    </VCard>
                </VCol>
                <VCol cols="12" lg="4">
                    <VCard height="100%">
                        <VCardTitle class="text-subtitle-1">
                            {{ $t('Severity distribution') }}
                        </VCardTitle>
                        <VCardText>
                            <ReportChart
                                v-if="severityOption.series"
                                :option="severityOption"
                                :height="320" />
                            <VAlert
                                v-else
                                type="info"
                                variant="tonal"
                                :text="$t('No data for the selected period')" />
                        </VCardText>
                    </VCard>
                </VCol>
            </VRow>

            <VRow class="mt-2">
                <VCol cols="12" lg="6">
                    <VCard height="100%">
                        <VCardTitle class="text-subtitle-1">
                            {{ $t('Problem calls by manager') }}
                        </VCardTitle>
                        <VCardText>
                            <ReportChart
                                v-if="managerOption.series"
                                :option="managerOption"
                                :height="360" />
                            <VAlert
                                v-else
                                type="info"
                                variant="tonal"
                                :text="$t('No data for the selected period')" />
                        </VCardText>
                    </VCard>
                </VCol>
                <VCol cols="12" lg="6">
                    <VCard height="100%">
                        <VCardTitle class="text-subtitle-1">
                            {{ $t('Top problem tags') }}
                        </VCardTitle>
                        <VCardText>
                            <ReportChart
                                v-if="tagOption.series"
                                :option="tagOption"
                                :height="360" />
                            <VAlert
                                v-else
                                type="info"
                                variant="tonal"
                                :text="$t('No data for the selected period')" />
                        </VCardText>
                    </VCard>
                </VCol>
            </VRow>

            <VCard class="mt-2">
                <VCardTitle class="text-subtitle-1">
                    {{ $t('Quality by manager') }}
                </VCardTitle>
                <VCardText>
                    <div class="report-scroll">
                        <VTable density="compact" class="report-table">
                            <thead>
                                <tr>
                                    <th>#</th>
                                    <th>{{ $t('Manager') }}</th>
                                    <th>{{ $t('Department') }}</th>
                                    <th class="text-right">{{ $t('Calls') }}</th>
                                    <th class="text-right">{{ $t('Analyzed') }}</th>
                                    <th class="text-right">{{ $t('Scored') }}</th>
                                    <th class="text-right">{{ $t('Coverage') }}</th>
                                    <th class="text-right">{{ $t('Problem calls share') }}</th>
                                    <th class="text-right">{{ $t('Critical share') }}</th>
                                    <th class="text-right">{{ $t('Average quality') }}</th>
                                    <th class="text-right">{{ $t('Average problem level') }}</th>
                                    <th>{{ $t('Top tags') }}</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr
                                    v-for="item in managers"
                                    :key="item.id ?? 'none'"
                                    class="manager-row"
                                    @click="openManager(item)">
                                    <td>{{ item.rank ?? '—' }}</td>
                                    <td>
                                        <div class="font-weight-medium">
                                            {{ item.name }}
                                        </div>
                                        <div class="text-caption text-medium-emphasis">
                                            {{ item.position || item.login || '' }}
                                        </div>
                                        <VChip
                                            v-if="!item.sample_ok && item.calls_analyzed"
                                            size="x-small"
                                            color="warning"
                                            variant="tonal"
                                            class="mt-1"
                                            :text="$t('Low sample')" />
                                    </td>
                                    <td>{{ item.department || '—' }}</td>
                                    <td class="text-right">{{ formatNumber(item.calls_total) }}</td>
                                    <td class="text-right">{{ formatNumber(item.calls_analyzed) }}</td>
                                    <td class="text-right">
                                        <div>{{ formatNumber(item.calls_scored) }}</div>
                                        <div class="text-caption text-medium-emphasis">{{ formatPct(item.scored_pct) }}</div>
                                    </td>
                                    <td class="text-right">
                                        <div>{{ formatPct(item.coverage_pct) }}</div>
                                        <VProgressLinear
                                            :model-value="item.coverage_pct"
                                            color="teal"
                                            height="4"
                                            rounded
                                            class="mt-1" />
                                    </td>
                                    <td class="text-right">{{ formatPct(item.problem_pct) }}</td>
                                    <td class="text-right">{{ formatPct(item.critical_pct) }}</td>
                                    <td class="text-right">
                                        <VChip
                                            :color="qualityColor(item.avg_quality)"
                                            size="small"
                                            variant="tonal"
                                            :text="item.avg_quality === null ? '—' : item.avg_quality" />
                                    </td>
                                    <td class="text-right">
                                        {{ item.avg_problem_score === null ? '—' : item.avg_problem_score }}
                                    </td>
                                    <td>
                                        <template v-if="item.top_tags.length">
                                            <VChip
                                                v-for="tag in item.top_tags"
                                                :key="tag.id"
                                                size="x-small"
                                                variant="tonal"
                                                :color="severityColor(tag.score)"
                                                class="mr-1 mb-1"
                                                :text="`${tag.name} · ${tag.count}`" />
                                        </template>
                                        <span v-else class="text-medium-emphasis">—</span>
                                    </td>
                                </tr>
                            </tbody>
                        </VTable>
                    </div>
                </VCardText>
            </VCard>

            <VCard class="mt-2">
                <VCardTitle class="text-subtitle-1">
                    {{ $t('Manager and tag matrix') }}
                </VCardTitle>
                <VCardText>
                    <ReportChart
                        v-if="matrixOption.series"
                        :option="matrixOption"
                        :height="matrixHeight" />
                    <VAlert
                        v-else
                        type="info"
                        variant="tonal"
                        :text="$t('No data for the selected period')" />
                </VCardText>
            </VCard>

            <VRow class="mt-2">
                <VCol cols="12" :lg="clientTags.length ? 6 : 12">
                    <VCard height="100%">
                        <VCardTitle class="text-subtitle-1">
                            {{ $t('Tags in analyzed calls') }}
                        </VCardTitle>
                        <VCardText>
                            <VTable v-if="tags.length" density="compact">
                                <thead>
                                    <tr>
                                        <th>{{ $t('Tag') }}</th>
                                        <th>{{ $t('Type') }}</th>
                                        <th class="text-right">{{ $t('Calls') }}</th>
                                        <th class="text-right">{{ $t('Share') }}</th>
                                        <th class="text-right">{{ $t('Problem level') }}</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    <tr v-for="tag in tags" :key="tag.id">
                                        <td>{{ tag.name }}</td>
                                        <td>{{ tag.type }}</td>
                                        <td class="text-right">{{ formatNumber(tag.calls) }}</td>
                                        <td class="text-right">{{ formatPct(tag.pct) }}</td>
                                        <td class="text-right">
                                            <VChip
                                                size="x-small"
                                                variant="tonal"
                                                :color="severityColor(tag.score)"
                                                :text="tag.score === null ? $t('Unscored') : tag.score" />
                                        </td>
                                    </tr>
                                </tbody>
                            </VTable>
                            <VAlert
                                v-else
                                type="info"
                                variant="tonal"
                                :text="$t('No data for the selected period')" />
                        </VCardText>
                    </VCard>
                </VCol>
                <VCol v-if="clientTags.length" cols="12" lg="6">
                    <VCard height="100%">
                        <VCardTitle class="text-subtitle-1">
                            {{ $t('Client risk tags') }}
                        </VCardTitle>
                        <VCardText>
                            <VTable density="compact">
                                <thead>
                                    <tr>
                                        <th>{{ $t('Tag') }}</th>
                                        <th class="text-right">{{ $t('Calls') }}</th>
                                        <th class="text-right">{{ $t('Share') }}</th>
                                        <th class="text-right">{{ $t('Problem level') }}</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    <tr v-for="tag in clientTags" :key="tag.id">
                                        <td>{{ tag.name }}</td>
                                        <td class="text-right">{{ formatNumber(tag.calls) }}</td>
                                        <td class="text-right">{{ formatPct(tag.pct) }}</td>
                                        <td class="text-right">
                                            <VChip
                                                size="x-small"
                                                variant="tonal"
                                                :color="severityColor(tag.score)"
                                                :text="tag.score === null ? $t('Unscored') : tag.score" />
                                        </td>
                                    </tr>
                                </tbody>
                            </VTable>
                        </VCardText>
                    </VCard>
                </VCol>
            </VRow>
        </template>

        <VDialog
            v-model="details"
            max-width="1000">
            <VCard v-if="selected">
                <VCardTitle>{{ selected.name }}</VCardTitle>
                <div class="px-4 text-subtitle-2 text-medium-emphasis">
                    {{ selected.department || '—' }}
                    <template v-if="selected.position">
                        · {{ selected.position }}
                    </template>
                </div>
                <VCardText>
                    <VAlert
                        v-if="!selected.sample_ok && selected.calls_scored"
                        type="warning"
                        variant="tonal"
                        class="mb-4"
                        :text="$t('Low sample')" />
                    <VRow density="comfortable">
                        <VCol cols="6" md="3">
                            <ReportKpi
                                :label="$t('Calls')"
                                :value="formatNumber(selected.calls_total)"
                                icon="mdi-phone"
                                color="blue-grey" />
                        </VCol>
                        <VCol cols="6" md="3">
                            <ReportKpi
                                :label="$t('Analyzed')"
                                :value="formatPct(selected.coverage_pct)"
                                :hint="`${formatNumber(selected.calls_analyzed)} / ${formatNumber(selected.calls_total)}`"
                                icon="mdi-check-decagram"
                                color="teal" />
                        </VCol>
                        <VCol cols="6" md="3">
                            <ReportKpi
                                :label="$t('Scored')"
                                :value="formatPct(selected.scored_pct)"
                                :hint="`${formatNumber(selected.calls_scored)} / ${formatNumber(selected.calls_analyzed)}`"
                                icon="mdi-tag-check-outline"
                                color="indigo" />
                        </VCol>
                        <VCol cols="6" md="3">
                            <ReportKpi
                                :label="$t('Problem calls share')"
                                :value="formatPct(selected.problem_pct)"
                                :hint="`${formatNumber(selected.problem_calls)} / ${formatNumber(selected.calls_scored)}`"
                                icon="mdi-alert-circle-outline"
                                color="orange" />
                        </VCol>
                        <VCol cols="6" md="3">
                            <ReportKpi
                                :label="$t('Critical share')"
                                :value="formatPct(selected.critical_pct)"
                                :hint="`${formatNumber(selected.critical_calls)} / ${formatNumber(selected.calls_scored)}`"
                                icon="mdi-alert-octagon-outline"
                                color="red" />
                        </VCol>
                        <VCol cols="6" md="3">
                            <ReportKpi
                                :label="$t('Average quality')"
                                :value="selected.avg_quality === null ? '—' : selected.avg_quality"
                                :hint="$t('Among scored calls')"
                                icon="mdi-star-circle-outline"
                                color="green" />
                        </VCol>
                        <VCol cols="6" md="3">
                            <ReportKpi
                                :label="$t('Average problem level')"
                                :value="selected.avg_problem_score === null ? '—' : selected.avg_problem_score"
                                :hint="$t('Among scored calls')"
                                icon="mdi-speedometer"
                                color="deep-orange" />
                        </VCol>
                        <VCol cols="6" md="3">
                            <ReportKpi
                                :label="$t('Positive tags')"
                                :value="formatPct(selected.positive_pct)"
                                :hint="`${formatNumber(selected.positive_calls)} / ${formatNumber(selected.calls_scored)}`"
                                icon="mdi-check-circle-outline"
                                color="green" />
                        </VCol>
                    </VRow>

                    <div class="text-subtitle-2 mt-4 mb-2">
                        {{ $t('Top problem tags') }}
                    </div>
                    <template v-if="selected.top_tags.length">
                        <VChip
                            v-for="tag in selected.top_tags"
                            :key="tag.id"
                            size="small"
                            variant="tonal"
                            :color="severityColor(tag.score)"
                            class="mr-1 mb-1"
                            :text="`${tag.name} · ${tag.count}`" />
                    </template>
                    <span v-else class="text-medium-emphasis">—</span>

                    <template v-if="selected.top_positive.length">
                        <div class="text-subtitle-2 mt-4 mb-2">
                            {{ $t('Top positive') }}
                        </div>
                        <VChip
                            v-for="tag in selected.top_positive"
                            :key="tag.id"
                            size="small"
                            variant="tonal"
                            color="success"
                            class="mr-1 mb-1"
                            :text="`${tag.name} · ${tag.count}`" />
                    </template>
                </VCardText>
                <VCardActions>
                    <VSpacer />
                    <VBtn
                        variant="text"
                        :text="$t('Close')"
                        @click="details = false" />
                </VCardActions>
            </VCard>
        </VDialog>
    </VSheet>
</template>

<style scoped>
.report-scroll {
    overflow-x: auto;
}
.report-table {
    min-width: 1200px;
}
.manager-row {
    cursor: pointer;
}
</style>
