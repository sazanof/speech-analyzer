<script>
import ReportChart from '../ReportChart.vue'
import ReportKpi from '../ReportKpi.vue'
import {
    formatNumber,
    formatPct,
    severityColor
} from '@/helpers/reportHelpers.js'

export default {
    name: 'StandardsReport',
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
            report: null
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
        matrix() {
            return this.report?.matrix || { managers: [], tags: [], cells: [] }
        },
        hasData() {
            return (this.summary.calls_total || 0) > 0
        },
        standardRows() {
            const labels = {
                greeting: 'Standard greeting',
                company: 'Standard company',
                farewell: 'Standard farewell',
                profanity: 'Standard profanity',
                filler: 'Standard filler',
                vague: 'Standard vague'
            }
            return (this.report?.standards || []).map(item => ({
                ...item,
                label: this.$t(labels[item.key] || item.key)
            }))
        },
        standardsOption() {
            if (this.standardRows.length === 0) {
                return {}
            }
            return {
                tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
                grid: { left: 40, right: 20, top: 20, bottom: 80 },
                xAxis: {
                    type: 'category',
                    data: this.standardRows.map(item => item.label),
                    axisLabel: { rotate: 25, fontSize: 10, interval: 0 }
                },
                yAxis: { type: 'value', min: 0, max: 100 },
                series: [
                    {
                        name: this.$t('Share of analyzed calls'),
                        type: 'bar',
                        data: this.standardRows.map(item => item.pct),
                        itemStyle: { color: '#00897b' }
                    }
                ]
            }
        },
        tagOption() {
            const rows = this.tags.slice(0, 12)
            if (rows.length === 0) {
                return {}
            }
            return {
                tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
                grid: { left: 40, right: 20, top: 20, bottom: 110 },
                xAxis: {
                    type: 'category',
                    data: rows.map(item => item.name),
                    axisLabel: { rotate: 30, fontSize: 10, interval: 0 }
                },
                yAxis: { type: 'value' },
                series: [
                    {
                        name: this.$t('Calls'),
                        type: 'bar',
                        data: rows.map(item => ({
                            value: item.calls,
                            itemStyle: {
                                color: item.kind === 'positive'
                                    ? '#2e7d32'
                                    : item.kind === 'negative'
                                        ? '#d84315'
                                        : '#757575'
                            }
                        }))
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
        severityColor,
        kindLabel(kind) {
            if (kind === 'positive') {
                return this.$t('Positive')
            }
            if (kind === 'negative') {
                return this.$t('Negative')
            }
            return this.$t('Unscored')
        },
        async load() {
            if (!this.filter?.active_search_id) {
                return
            }
            this.loading = true
            try {
                this.report = await this.$store.dispatch('getReport', {
                    kind: 'standards',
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
                {{ $t('Standards report') }}
            </div>
            <div class="text-body-2">
                {{ $t('Standards report description') }}
            </div>
        </VAlert>

        <VProgressLinear
            v-if="loading"
            indeterminate
            color="yellow-darken-2"
            class="mb-2" />

        <VEmptyState
            v-if="!loading && !hasData"
            icon="mdi-clipboard-check-outline"
            :title="$t('No data for the selected period')"
            :text="$t('Change the period or search model')" />

        <template v-else-if="report">
            <VRow density="comfortable">
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Analyzed')"
                        :value="formatNumber(summary.calls_analyzed)"
                        :hint="formatPct(summary.coverage_pct)"
                        icon="mdi-check-decagram"
                        color="teal" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Positive tags')"
                        :value="formatPct(summary.positive_pct)"
                        :hint="`${formatNumber(summary.positive_calls)} / ${formatNumber(summary.calls_scored)}`"
                        icon="mdi-check-circle-outline"
                        color="green" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Negative tags')"
                        :value="formatPct(summary.problem_pct)"
                        :hint="`${formatNumber(summary.problem_calls)} / ${formatNumber(summary.calls_scored)}`"
                        icon="mdi-alert-circle-outline"
                        color="red" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Tags scored')"
                        :value="formatNumber(summary.tags_positive + summary.tags_negative)"
                        :hint="$t('Positive and negative')"
                        icon="mdi-tag-multiple-outline"
                        color="indigo" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Unscored')"
                        :value="formatNumber(summary.tags_unscored)"
                        :hint="$t('Set a problem level')"
                        icon="mdi-tag-off-outline"
                        color="grey" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('With tags')"
                        :value="formatPct(summary.with_tags_pct)"
                        :hint="`${formatNumber(summary.calls_with_tags)} / ${formatNumber(summary.calls_analyzed)}`"
                        icon="mdi-tag-outline"
                        color="blue-grey" />
                </VCol>
            </VRow>

            <VRow class="mt-2">
                <VCol cols="12" lg="6">
                    <VCard height="100%">
                        <VCardTitle class="text-subtitle-1">
                            {{ $t('Standards compliance') }}
                        </VCardTitle>
                        <VCardText>
                            <ReportChart
                                v-if="standardsOption.series"
                                :option="standardsOption"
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
                            {{ $t('Tag use in calls') }}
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
                    {{ $t('Standards by manager') }}
                </VCardTitle>
                <VCardText>
                    <div class="report-scroll">
                        <VTable density="compact" class="report-table">
                            <thead>
                                <tr>
                                    <th>{{ $t('Manager') }}</th>
                                    <th>{{ $t('Department') }}</th>
                                    <th class="text-right">{{ $t('Analyzed') }}</th>
                                    <th class="text-right">{{ $t('Positive tags') }}</th>
                                    <th class="text-right">{{ $t('Negative tags') }}</th>
                                    <th>{{ $t('Top positive') }}</th>
                                    <th>{{ $t('Top negative') }}</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr v-for="item in managers" :key="item.id ?? 'none'">
                                    <td>{{ item.name }}</td>
                                    <td>{{ item.department || '—' }}</td>
                                    <td class="text-right">{{ formatNumber(item.calls_analyzed) }}</td>
                                    <td class="text-right">{{ formatPct(item.positive_pct) }}</td>
                                    <td class="text-right">{{ formatPct(item.problem_pct) }}</td>
                                    <td>
                                        <template v-if="item.top_positive.length">
                                            <VChip
                                                v-for="tag in item.top_positive"
                                                :key="tag.id"
                                                size="x-small"
                                                variant="tonal"
                                                color="success"
                                                class="mr-1 mb-1"
                                                :text="`${tag.name} · ${tag.count}`" />
                                        </template>
                                        <span v-else class="text-medium-emphasis">—</span>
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

            <VCard class="mt-2">
                <VCardTitle class="text-subtitle-1">
                    {{ $t('Tags in analyzed calls') }}
                </VCardTitle>
                <VCardText>
                    <VTable v-if="tags.length" density="compact">
                        <thead>
                            <tr>
                                <th>{{ $t('Tag') }}</th>
                                <th>{{ $t('Type') }}</th>
                                <th>{{ $t('Kind') }}</th>
                                <th class="text-right">{{ $t('Problem level') }}</th>
                                <th class="text-right">{{ $t('Calls') }}</th>
                                <th class="text-right">{{ $t('Share') }}</th>
                                <th class="text-right">{{ $t('Managers') }}</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="tag in tags" :key="tag.id">
                                <td>{{ tag.name }}</td>
                                <td>{{ tag.type }}</td>
                                <td>{{ kindLabel(tag.kind) }}</td>
                                <td class="text-right">
                                    <VChip
                                        size="x-small"
                                        variant="tonal"
                                        :color="severityColor(tag.score)"
                                        :text="tag.score === null ? $t('Unscored') : tag.score" />
                                </td>
                                <td class="text-right">{{ formatNumber(tag.calls) }}</td>
                                <td class="text-right">{{ formatPct(tag.pct) }}</td>
                                <td class="text-right">{{ formatNumber(tag.managers) }}</td>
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
        </template>
    </VSheet>
</template>

<style scoped>
.report-scroll {
    overflow-x: auto;
}
.report-table {
    min-width: 900px;
}
</style>
