<script>
import ReportChart from '../ReportChart.vue'
import ReportKpi from '../ReportKpi.vue'
import {
    formatDuration,
    formatNumber,
    formatPct
} from '@/helpers/reportHelpers.js'

export default {
    name: 'WorkloadReport',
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
        hasData() {
            return (this.summary.calls_total || 0) > 0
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
                    data: [ this.$t('Incoming'), this.$t('Outgoing'), this.$t('Lost') ]
                },
                grid: { left: 45, right: 45, top: 50, bottom: 30 },
                xAxis: { type: 'category', data: dynamics.dates },
                yAxis: [
                    { type: 'value', name: this.$t('Calls') },
                    { type: 'value', name: this.$t('Lost') }
                ],
                series: [
                    {
                        name: this.$t('Incoming'),
                        type: 'bar',
                        stack: 'total',
                        data: series.in,
                        itemStyle: { color: '#1e88e5' }
                    },
                    {
                        name: this.$t('Outgoing'),
                        type: 'bar',
                        stack: 'total',
                        data: series.out,
                        itemStyle: { color: '#43a047' }
                    },
                    {
                        name: this.$t('Lost'),
                        type: 'line',
                        yAxisIndex: 1,
                        smooth: true,
                        data: series.lost,
                        itemStyle: { color: '#e53935' }
                    }
                ]
            }
        },
        hoursOption() {
            const hours = this.report?.hours || []
            if (hours.length === 0) {
                return {}
            }
            return {
                tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
                grid: { left: 40, right: 20, top: 20, bottom: 30 },
                xAxis: {
                    type: 'category',
                    data: hours.map((_, index) => String(index).padStart(2, '0'))
                },
                yAxis: { type: 'value' },
                series: [
                    {
                        name: this.$t('Calls'),
                        type: 'bar',
                        data: hours,
                        itemStyle: { color: '#6d4c41' }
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
        formatDuration,
        async load() {
            if (!this.filter?.active_search_id) {
                return
            }
            this.loading = true
            try {
                this.report = await this.$store.dispatch('getReport', {
                    kind: 'workload',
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
                {{ $t('Workload report') }}
            </div>
            <div class="text-body-2">
                {{ $t('Workload report description') }}
            </div>
        </VAlert>

        <VProgressLinear
            v-if="loading"
            indeterminate
            color="yellow-darken-2"
            class="mb-2" />

        <VEmptyState
            v-if="!loading && !hasData"
            icon="mdi-phone-log-outline"
            :title="$t('No data for the selected period')"
            :text="$t('Change the period or search model')" />

        <template v-else-if="report">
            <VRow density="comfortable">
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
                        :label="$t('Incoming')"
                        :value="formatNumber(summary.incoming)"
                        :hint="$t('Received') + ': ' + formatNumber(summary.received)"
                        icon="mdi-phone-incoming"
                        color="blue" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Outgoing')"
                        :value="formatNumber(summary.outgoing)"
                        :hint="$t('Calls')"
                        icon="mdi-phone-outgoing"
                        color="green" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Lost')"
                        :value="formatPct(summary.lost_pct)"
                        :hint="`${formatNumber(summary.lost)} / ${formatNumber(summary.incoming)}`"
                        icon="mdi-phone-missed"
                        color="red" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Average talk')"
                        :value="formatDuration(summary.avg_talk)"
                        :hint="`${$t('Average wait')}: ${formatDuration(summary.avg_wait)}`"
                        icon="mdi-timer-outline"
                        color="deep-orange" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Recorded')"
                        :value="formatPct(summary.recorded_pct)"
                        :hint="`${$t('Analyzed')}: ${formatPct(summary.analyzed_pct)}`"
                        icon="mdi-record-circle-outline"
                        color="teal" />
                </VCol>
            </VRow>

            <VRow class="mt-2">
                <VCol cols="12" lg="8">
                    <VCard>
                        <VCardTitle class="text-subtitle-1">
                            {{ $t('Workload dynamics') }}
                        </VCardTitle>
                        <VCardText>
                            <ReportChart
                                v-if="dynamicsOption.series"
                                :option="dynamicsOption"
                                :height="360" />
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
                            {{ $t('Calls by hour') }}
                        </VCardTitle>
                        <VCardText>
                            <ReportChart
                                v-if="hoursOption.series"
                                :option="hoursOption"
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
                    {{ $t('Workload by manager') }}
                </VCardTitle>
                <VCardText>
                    <div class="report-scroll">
                        <VTable density="compact" class="report-table">
                            <thead>
                                <tr>
                                    <th>{{ $t('Manager') }}</th>
                                    <th>{{ $t('Department') }}</th>
                                    <th class="text-right">{{ $t('Calls') }}</th>
                                    <th class="text-right">{{ $t('Incoming') }}</th>
                                    <th class="text-right">{{ $t('Outgoing') }}</th>
                                    <th class="text-right">{{ $t('Received') }}</th>
                                    <th class="text-right">{{ $t('Lost') }}</th>
                                    <th class="text-right">{{ $t('Unique lost') }}</th>
                                    <th class="text-right">{{ $t('Average wait') }}</th>
                                    <th class="text-right">{{ $t('Average talk') }}</th>
                                    <th class="text-right">{{ $t('Average total') }}</th>
                                    <th class="text-right">{{ $t('Recorded') }}</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr v-for="item in managers" :key="item.id ?? 'none'">
                                    <td>{{ item.name }}</td>
                                    <td>{{ item.department || '—' }}</td>
                                    <td class="text-right">{{ formatNumber(item.calls_total) }}</td>
                                    <td class="text-right">{{ formatNumber(item.incoming) }}</td>
                                    <td class="text-right">{{ formatNumber(item.outgoing) }}</td>
                                    <td class="text-right">{{ formatNumber(item.received) }}</td>
                                    <td class="text-right">{{ formatNumber(item.lost) }}</td>
                                    <td class="text-right">{{ formatNumber(item.unique_lost) }}</td>
                                    <td class="text-right">{{ formatDuration(item.avg_wait) }}</td>
                                    <td class="text-right">{{ formatDuration(item.avg_talk) }}</td>
                                    <td class="text-right">{{ formatDuration(item.avg_total) }}</td>
                                    <td class="text-right">{{ formatPct(item.recorded_pct) }}</td>
                                </tr>
                            </tbody>
                        </VTable>
                    </div>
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
    min-width: 1100px;
}
</style>
