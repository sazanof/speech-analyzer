<script>
import ReportChart from '../ReportChart.vue'
import ReportKpi from '../ReportKpi.vue'
import {
    formatNumber,
    formatPct,
    severityColor
} from '@/helpers/reportHelpers.js'

export default {
    name: 'CoverageReport',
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
        dictionaries() {
            return this.report?.dictionaries || []
        },
        unscoredTags() {
            return this.report?.unscored_tags || []
        },
        hasData() {
            return (this.summary.calls_total || 0) > 0
        },
        coverageOption() {
            const rows = this.managers
                .filter(item => item.calls_total > 0)
                .slice(0, 15)
                .reverse()
            if (rows.length === 0) {
                return {}
            }
            return {
                tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
                grid: { left: 150, right: 30, top: 20, bottom: 30 },
                xAxis: { type: 'value', min: 0, max: 100 },
                yAxis: {
                    type: 'category',
                    data: rows.map(item => item.name),
                    axisLabel: { fontSize: 10 }
                },
                series: [
                    {
                        name: this.$t('Coverage'),
                        type: 'bar',
                        data: rows.map(item => item.coverage_pct),
                        itemStyle: { color: '#00897b' }
                    }
                ]
            }
        },
        dictionaryOption() {
            const positive = this.summary.dictionaries_positive || 0
            const negative = this.summary.dictionaries_negative || 0
            const neutral = this.summary.dictionaries_neutral || 0
            if (positive + negative + neutral === 0) {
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
                        label: { show: false },
                        data: [
                            {
                                name: this.$t('Positive'),
                                value: positive,
                                itemStyle: { color: '#2e7d32' }
                            },
                            {
                                name: this.$t('Negative'),
                                value: negative,
                                itemStyle: { color: '#c62828' }
                            },
                            {
                                name: this.$t('Unscored'),
                                value: neutral,
                                itemStyle: { color: '#9e9e9e' }
                            }
                        ]
                    }
                ]
            }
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
        noTags(item) {
            return Math.max(0, (item.calls_analyzed || 0) - (item.calls_with_tags || 0))
        },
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
                    kind: 'coverage',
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
                {{ $t('Coverage report') }}
            </div>
            <div class="text-body-2">
                {{ $t('Coverage report description') }}
            </div>
        </VAlert>

        <VProgressLinear
            v-if="loading"
            indeterminate
            color="yellow-darken-2"
            class="mb-2" />

        <VEmptyState
            v-if="!loading && !hasData"
            icon="mdi-database-check-outline"
            :title="$t('No data for the selected period')"
            :text="$t('Change the period or search model')" />

        <template v-else-if="report">
            <VRow density="comfortable">
                123
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Calls')"
                        :value="formatNumber(summary.calls_total)"
                        :hint="$t('All calls in the search model')"
                        icon="mdi-phone"
                        color="blue-grey" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('With speech')"
                        :value="formatPct(summary.speech_pct)"
                        :hint="`${formatNumber(summary.with_speech)} / ${formatNumber(summary.calls_total)}`"
                        icon="mdi-microphone-outline"
                        color="indigo" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Analyzed')"
                        :value="formatPct(summary.coverage_pct)"
                        :hint="`${formatNumber(summary.analyzed)} / ${formatNumber(summary.calls_total)}`"
                        icon="mdi-check-decagram"
                        color="teal" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('With tags')"
                        :value="formatPct(summary.with_tags_pct)"
                        :hint="`${formatNumber(summary.with_tags)} / ${formatNumber(summary.calls_total)}`"
                        icon="mdi-tag-outline"
                        color="green" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Without employee')"
                        :value="formatPct(summary.no_employee_pct)"
                        :hint="`${formatNumber(summary.no_employee)} / ${formatNumber(summary.calls_total)}`"
                        icon="mdi-account-question-outline"
                        color="orange" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Unscored')"
                        :value="formatNumber(summary.dictionaries_neutral)"
                        :hint="$t('Set a problem level')"
                        icon="mdi-tag-off-outline"
                        color="grey" />
                </VCol>
            </VRow>

            <VRow class="mt-2">
                <VCol cols="12" lg="8">
                    <VCard>
                        <VCardTitle class="text-subtitle-1">
                            {{ $t('Coverage by manager') }}
                        </VCardTitle>
                        <VCardText>
                            <ReportChart
                                v-if="coverageOption.series"
                                :option="coverageOption"
                                :height="400" />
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
                            {{ $t('Dictionary scores') }}
                        </VCardTitle>
                        <VCardText>
                            <ReportChart
                                v-if="dictionaryOption.series"
                                :option="dictionaryOption"
                                :height="400" />
                            <VAlert
                                v-else
                                type="info"
                                variant="tonal"
                                :text="$t('No dictionaries')" />
                        </VCardText>
                    </VCard>
                </VCol>
            </VRow>

            <VCard class="mt-2">
                <VCardTitle class="text-subtitle-1">
                    {{ $t('Coverage by manager') }}
                </VCardTitle>
                <VCardText>
                    <div class="report-scroll">
                        <VTable density="compact" class="report-table">
                            <thead>
                                <tr>
                                    <th>{{ $t('Manager') }}</th>
                                    <th>{{ $t('Department') }}</th>
                                    <th class="text-right">{{ $t('Calls') }}</th>
                                    <th class="text-right">{{ $t('With speech') }}</th>
                                    <th class="text-right">{{ $t('Analyzed') }}</th>
                                    <th class="text-right">{{ $t('Coverage') }}</th>
                                    <th class="text-right">{{ $t('With tags') }}</th>
                                    <th class="text-right">{{ $t('No tags') }}</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr v-for="item in managers" :key="item.id ?? 'none'">
                                    <td>{{ item.name }}</td>
                                    <td>{{ item.department || '—' }}</td>
                                    <td class="text-right">{{ formatNumber(item.calls_total) }}</td>
                                    <td class="text-right">{{ formatPct(item.speech_pct) }}</td>
                                    <td class="text-right">{{ formatNumber(item.calls_analyzed) }}</td>
                                    <td class="text-right">{{ formatPct(item.coverage_pct) }}</td>
                                    <td class="text-right">{{ formatNumber(item.calls_with_tags) }}</td>
                                    <td class="text-right">{{ formatNumber(noTags(item)) }}</td>
                                </tr>
                            </tbody>
                        </VTable>
                    </div>
                </VCardText>
            </VCard>

            <VCard class="mt-2">
                <VCardTitle class="text-subtitle-1">
                    {{ $t('Dictionary scores') }}
                </VCardTitle>
                <VCardText>
                    <VTable v-if="dictionaries.length" density="compact">
                        <thead>
                            <tr>
                                <th>{{ $t('Tag') }}</th>
                                <th>{{ $t('Type') }}</th>
                                <th>{{ $t('Kind') }}</th>
                                <th class="text-right">{{ $t('Problem level') }}</th>
                                <th class="text-right">{{ $t('Calls') }}</th>
                                <th class="text-right">{{ $t('Managers') }}</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="item in dictionaries" :key="item.id">
                                <td>{{ item.name }}</td>
                                <td>{{ item.type }}</td>
                                <td>{{ kindLabel(item.kind) }}</td>
                                <td class="text-right">
                                    <VChip
                                        size="x-small"
                                        variant="tonal"
                                        :color="severityColor(item.problem_score)"
                                        :text="item.problem_score === null ? $t('Unscored') : item.problem_score" />
                                </td>
                                <td class="text-right">{{ formatNumber(item.calls) }}</td>
                                <td class="text-right">{{ formatNumber(item.managers) }}</td>
                            </tr>
                        </tbody>
                    </VTable>
                    <VAlert
                        v-else
                        type="info"
                        variant="tonal"
                        :text="$t('No dictionaries')" />
                </VCardText>
            </VCard>

            <VCard
                v-if="unscoredTags.length"
                class="mt-2">
                <VCardTitle class="text-subtitle-1">
                    {{ $t('Unscored tags in calls') }}
                </VCardTitle>
                <VCardText>
                    <VChip
                        v-for="item in unscoredTags"
                        :key="item.name"
                        size="small"
                        variant="tonal"
                        color="grey"
                        class="mr-1 mb-1"
                        :text="`${item.name} · ${item.calls}`" />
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
