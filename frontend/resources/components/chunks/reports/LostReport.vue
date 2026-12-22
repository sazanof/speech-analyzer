<script>
import ReportChart from '../ReportChart.vue'
import ReportKpi from '../ReportKpi.vue'
import {
    formatDuration,
    formatNumber,
    formatPct
} from '@/helpers/reportHelpers.js'

export default {
    name: 'LostReport',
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
            reasonKeys: [
                'internal_error',
                'no_operation',
                'no_success_subscriber_call',
                'no_success_operator_call',
                'operator_busy',
                'operator_not_responsible',
                'operator_disconnects',
                'operator_number_problems',
                'sip_offline',
                'subscriber_disconnects',
                'timeout'
            ]
        }
    },
    computed: {
        summary() {
            return this.report?.summary || {}
        },
        managers() {
            return this.report?.managers || []
        },
        reasons() {
            return this.report?.reasons || []
        },
        hasData() {
            return (this.summary.calls_total || 0) > 0
        },
        reasonsOption() {
            const rows = this.reasons.slice(0, 12).reverse()
            if (rows.length === 0) {
                return {}
            }
            return {
                tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
                grid: { left: 190, right: 30, top: 20, bottom: 30 },
                xAxis: { type: 'value' },
                yAxis: {
                    type: 'category',
                    data: rows.map(item => this.reasonLabel(item.reason)),
                    axisLabel: { fontSize: 10 }
                },
                series: [
                    {
                        name: this.$t('Lost'),
                        type: 'bar',
                        data: rows.map(item => item.count),
                        itemStyle: { color: '#c62828' }
                    }
                ]
            }
        },
        dynamicsOption() {
            const dynamics = this.report?.dynamics
            if (!dynamics?.dates?.length) {
                return {}
            }
            const series = dynamics.series?.[0]?.data || []
            return {
                tooltip: { trigger: 'axis' },
                grid: { left: 40, right: 20, top: 20, bottom: 30 },
                xAxis: { type: 'category', data: dynamics.dates },
                yAxis: { type: 'value', minInterval: 1 },
                series: [
                    {
                        name: this.$t('Lost'),
                        type: 'line',
                        smooth: true,
                        areaStyle: { opacity: 0.12 },
                        data: series,
                        itemStyle: { color: '#c62828' }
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
        reasonLabel(reason) {
            if (!reason || reason === 'unknown') {
                return this.$t('Unknown')
            }
            return this.reasonKeys.includes(reason) ? this.$t(reason) : reason
        },
        async load() {
            if (!this.filter?.active_search_id) {
                return
            }
            this.loading = true
            try {
                this.report = await this.$store.dispatch('getReport', {
                    kind: 'lost',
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
                {{ $t('Lost report') }}
            </div>
            <div class="text-body-2">
                {{ $t('Lost report description') }}
            </div>
        </VAlert>

        <VProgressLinear
            v-if="loading"
            indeterminate
            color="yellow-darken-2"
            class="mb-2" />

        <VEmptyState
            v-if="!loading && !hasData"
            icon="mdi-phone-missed"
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
                        :label="$t('Lost')"
                        :value="formatNumber(summary.lost)"
                        :hint="formatPct(summary.lost_pct)"
                        icon="mdi-phone-missed"
                        color="red" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Unique lost')"
                        :value="formatNumber(summary.unique_lost)"
                        :hint="formatPct(summary.unique_lost_pct)"
                        icon="mdi-account-alert-outline"
                        color="deep-orange" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Average wait')"
                        :value="formatDuration(summary.avg_wait)"
                        :hint="$t('Before the call was lost')"
                        icon="mdi-timer-sand"
                        color="orange" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Top reason')"
                        :value="summary.top_reason ? reasonLabel(summary.top_reason.reason) : '—'"
                        :hint="summary.top_reason ? `${summary.top_reason.count} · ${formatPct(summary.top_reason.pct)}` : null"
                        icon="mdi-alert-circle-outline"
                        color="brown" />
                </VCol>
                <VCol cols="12" sm="6" md="4" lg="2">
                    <ReportKpi
                        :label="$t('Incoming')"
                        :value="formatNumber(summary.by_direction?.in || 0)"
                        :hint="`${$t('Outgoing')}: ${formatNumber(summary.by_direction?.out || 0)}`"
                        icon="mdi-phone-incoming"
                        color="blue" />
                </VCol>
            </VRow>

            <VRow class="mt-2">
                <VCol cols="12" lg="6">
                    <VCard height="100%">
                        <VCardTitle class="text-subtitle-1">
                            {{ $t('Lost by reason') }}
                        </VCardTitle>
                        <VCardText>
                            <ReportChart
                                v-if="reasonsOption.series"
                                :option="reasonsOption"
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
                            {{ $t('Lost dynamics') }}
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
            </VRow>

            <VCard class="mt-2">
                <VCardTitle class="text-subtitle-1">
                    {{ $t('Lost by manager') }}
                </VCardTitle>
                <VCardText>
                    <div class="report-scroll">
                        <VTable density="compact" class="report-table">
                            <thead>
                                <tr>
                                    <th>{{ $t('Manager') }}</th>
                                    <th>{{ $t('Department') }}</th>
                                    <th class="text-right">{{ $t('Calls') }}</th>
                                    <th class="text-right">{{ $t('Lost') }}</th>
                                    <th class="text-right">{{ $t('Lost share') }}</th>
                                    <th class="text-right">{{ $t('Unique lost') }}</th>
                                    <th class="text-right">{{ $t('Average wait') }}</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr v-for="item in managers" :key="item.id ?? 'none'">
                                    <td>{{ item.name }}</td>
                                    <td>{{ item.department || '—' }}</td>
                                    <td class="text-right">{{ formatNumber(item.calls_total) }}</td>
                                    <td class="text-right">{{ formatNumber(item.lost) }}</td>
                                    <td class="text-right">{{ formatPct(item.lost_pct) }}</td>
                                    <td class="text-right">{{ formatNumber(item.unique_lost) }}</td>
                                    <td class="text-right">{{ formatDuration(item.avg_wait) }}</td>
                                </tr>
                            </tbody>
                        </VTable>
                    </div>
                </VCardText>
            </VCard>

            <VCard class="mt-2">
                <VCardTitle class="text-subtitle-1">
                    {{ $t('Lost by reason') }}
                </VCardTitle>
                <VCardText>
                    <VTable v-if="reasons.length" density="compact">
                        <thead>
                            <tr>
                                <th>{{ $t('Reason') }}</th>
                                <th class="text-right">{{ $t('Lost') }}</th>
                                <th class="text-right">{{ $t('Share') }}</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="item in reasons" :key="item.reason">
                                <td>{{ reasonLabel(item.reason) }}</td>
                                <td class="text-right">{{ formatNumber(item.count) }}</td>
                                <td class="text-right">{{ formatPct(item.pct) }}</td>
                            </tr>
                        </tbody>
                    </VTable>
                    <VAlert
                        v-else
                        type="info"
                        variant="tonal"
                        :text="$t('No lost calls for the selected period')" />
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
