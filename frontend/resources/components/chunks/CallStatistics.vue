<script>
import ReportChart from './ReportChart.vue'
import ReportKpi from './ReportKpi.vue'
import {
    formatDuration,
    formatNumber,
    qualityColor,
    severityColor,
    severityKey
} from '@/helpers/reportHelpers.js'

export default {
    name: 'CallStatistics',
    components: { ReportChart, ReportKpi },
    props: {
        call: {
            type: Object,
            required: true
        },
        conversation: {
            type: Array,
            default: () => []
        }
    },
    computed: {
        dictionaries() {
            const result = {}
            for (const item of this.$store.getters['getDictionaries'] || []) {
                result[Number(item.id)] = item
            }
            return result
        },
        normalizedTags() {
            const rows = []
            for (const raw of this.call?.tags || []) {
                if (!raw || typeof raw !== 'object') {
                    continue
                }
                const dictionaryId = Number(raw.dictionary_id)
                const dictionary = this.dictionaries[dictionaryId] || {}
                const score = dictionary.problem_score !== undefined
                    ? dictionary.problem_score
                    : raw.problem_score
                rows.push({
                    id: Number.isNaN(dictionaryId) ? null : dictionaryId,
                    name: dictionary.name || raw.dictionary_name || '—',
                    type: dictionary.type || raw.dictionary_type || 'both',
                    score: score === null || score === undefined ? null : Number(score),
                    color: dictionary.color || raw.dictionary_color || null
                })
            }
            return rows
        },
        operatorTags() {
            return this.effectiveTags.filter(tag => tag.type === 'operator' || tag.type === 'both')
        },
        negativeTags() {
            return this.operatorTags.filter(tag => tag.score !== null && tag.score > 0)
        },
        positiveTags() {
            return this.operatorTags.filter(tag => tag.score === 0)
        },
        quality() {
            const maxScore = this.negativeTags.reduce(
                (result, tag) => Math.max(result, tag.score),
                0
            )
            const count = this.negativeTags.length
            const penalty = maxScore * 6 + Math.max(0, count - 1) * 4
            return {
                maxScore,
                count,
                quality: count ? Math.max(0, 100 - penalty) : 100,
                severity: maxScore > 0 ? severityKey(maxScore) : 'none'
            }
        },
        highlightTags() {
            const rows = []
            for (const line of this.conversation || []) {
                for (const highlight of line?.analysis?.highlights || []) {
                    const dictionaryId = Number(highlight.dictionary_id)
                    const dictionary = this.dictionaries[dictionaryId] || {}
                    const score = dictionary.problem_score !== undefined
                        ? dictionary.problem_score
                        : highlight.problem_score
                    rows.push({
                        id: Number.isNaN(dictionaryId) ? null : dictionaryId,
                        name: dictionary.name || highlight.dictionary_name || '—',
                        type: dictionary.type || highlight.dictionary_type || 'both',
                        score: score === null || score === undefined ? null : Number(score),
                        time: Number(line.start_time) || 0,
                        phrase: highlight.phrase
                    })
                }
            }
            return rows
        },
        highlightTagList() {
            const map = new Map()
            for (const tag of this.highlightTags) {
                const key = tag.id !== null ? `id:${tag.id}` : `name:${tag.name}`
                if (!map.has(key)) {
                    map.set(key, tag)
                }
            }
            return [ ...map.values() ]
        },
        effectiveTags() {
            return this.normalizedTags.length ? this.normalizedTags : this.highlightTagList
        },
        tagCounts() {
            const source = this.highlightTags.length
                ? this.highlightTags
                : this.effectiveTags.map(tag => ({ ...tag, count: 1 }))
            const counts = new Map()
            for (const tag of source) {
                const key = tag.id !== null ? `id:${tag.id}` : `name:${tag.name}`
                const row = counts.get(key) || {
                    id: tag.id,
                    name: tag.name,
                    score: tag.score,
                    count: 0
                }
                row.count += tag.count || 1
                counts.set(key, row)
            }
            return [ ...counts.values() ].sort((a, b) => b.count - a.count)
        },
        severityRows() {
            const counts = {}
            for (const tag of this.effectiveTags) {
                const key = severityKey(tag.score)
                counts[key] = (counts[key] || 0) + 1
            }
            return Object.entries(counts).map(([ key, count ]) => ({ key, count }))
        },
        speakerStats() {
            let operatorSeconds = 0
            let clientSeconds = 0
            let operatorUtterances = 0
            let clientUtterances = 0
            for (const line of this.conversation || []) {
                const seconds = Math.max(0, Number(line.end_time || 0) - Number(line.start_time || 0))
                if (line.speaker === 'operator') {
                    operatorSeconds += seconds
                    operatorUtterances += 1
                } else if (line.speaker === 'client') {
                    clientSeconds += seconds
                    clientUtterances += 1
                }
            }
            return {
                operatorSeconds,
                clientSeconds,
                operatorUtterances,
                clientUtterances,
                totalSeconds: operatorSeconds + clientSeconds,
                totalUtterances: operatorUtterances + clientUtterances
            }
        },
        hasTags() {
            return this.effectiveTags.length > 0 || this.highlightTags.length > 0
        },
        hasConversation() {
            return (this.conversation || []).length > 0
        },
        tagCountOption() {
            const rows = this.tagCounts.slice(0, 8).reverse()
            if (rows.length === 0) {
                return {}
            }
            return {
                tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
                grid: { left: 120, right: 20, top: 10, bottom: 20 },
                xAxis: { type: 'value', minInterval: 1 },
                yAxis: {
                    type: 'category',
                    data: rows.map(item => item.name),
                    axisLabel: { fontSize: 10 }
                },
                series: [
                    {
                        type: 'bar',
                        data: rows.map(item => ({
                            value: item.count,
                            itemStyle: { color: this.severityColorHex(item.score) }
                        }))
                    }
                ]
            }
        },
        severityOption() {
            const rows = this.severityRows.filter(item => item.count > 0)
            if (rows.length === 0) {
                return {}
            }
            return {
                tooltip: { trigger: 'item' },
                legend: { bottom: 0 },
                series: [
                    {
                        type: 'pie',
                        radius: [ '45%', '70%' ],
                        center: [ '50%', '42%' ],
                        label: { show: false },
                        data: rows.map(item => ({
                            name: this.severityLabel(item.key),
                            value: item.count,
                            itemStyle: { color: this.severityColorByKey(item.key) }
                        }))
                    }
                ]
            }
        },
        timelineOption() {
            if (this.highlightTags.length === 0) {
                return {}
            }
            const tags = [ ...new Set(this.highlightTags.map(item => item.name)) ]
            const duration = Math.max(
                Number(this.call?.call_record_duration) || 0,
                ...(this.conversation || []).map(line => Number(line.end_time) || 0),
                1
            )
            const data = this.highlightTags.map(item => ({
                value: [ item.time, tags.indexOf(item.name), item.score ],
                itemStyle: { color: this.severityColorHex(item.score) }
            }))
            return {
                tooltip: {
                    formatter: params => {
                        const [ time, tagIndex, score ] = params.value
                        return `${tags[tagIndex]}<br>${this.toHMS(time)}${score === null ? '' : ` · ${score}`}`
                    }
                },
                grid: { left: 130, right: 20, top: 10, bottom: 30 },
                xAxis: {
                    type: 'value',
                    min: 0,
                    max: duration,
                    axisLabel: { formatter: value => this.toHMS(value) }
                },
                yAxis: {
                    type: 'category',
                    data: tags,
                    axisLabel: { fontSize: 10 }
                },
                series: [
                    {
                        type: 'scatter',
                        data,
                        symbolSize: value => 8 + Math.min(12, Number(value[2]) || 0)
                    }
                ]
            }
        },
        speakerOption() {
            if (!this.hasConversation) {
                return {}
            }
            const useSeconds = this.speakerStats.totalSeconds > 0
            return {
                tooltip: { trigger: 'item' },
                legend: { bottom: 0 },
                series: [
                    {
                        type: 'pie',
                        radius: [ '45%', '70%' ],
                        center: [ '50%', '42%' ],
                        label: { show: false },
                        data: [
                            {
                                name: this.$t('Operator'),
                                value: useSeconds
                                    ? this.speakerStats.operatorSeconds
                                    : this.speakerStats.operatorUtterances,
                                itemStyle: { color: '#fb8c00' }
                            },
                            {
                                name: this.$t('Client'),
                                value: useSeconds
                                    ? this.speakerStats.clientSeconds
                                    : this.speakerStats.clientUtterances,
                                itemStyle: { color: '#8e24aa' }
                            }
                        ]
                    }
                ]
            }
        }
    },
    methods: {
        formatNumber,
        formatDuration,
        qualityColor,
        severityColor,
        toHMS(sec) {
            return formatDuration(sec)
        },
        severityLabel(key) {
            return this.$t(`Severity ${key}`)
        },
        severityColorByKey(key) {
            switch (key) {
                case 'positive':
                    return '#2e7d32'
                case 'low':
                    return '#2196f3'
                case 'medium':
                    return '#fb8c00'
                case 'high':
                    return '#f4511e'
                case 'critical':
                    return '#d32f2f'
                default:
                    return '#9e9e9e'
            }
        },
        severityColorHex(score) {
            const key = score === null || score === undefined ? 'none' : severityKey(score)
            return this.severityColorByKey(key)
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
                {{ $t('Call statistics') }}
            </div>
            <div class="text-body-2">
                {{ $t('Call statistics description') }}
            </div>
        </VAlert>

        <VRow density="comfortable">
            <VCol cols="6">
                <ReportKpi
                    :label="$t('Quality score')"
                    :value="quality.quality"
                    :hint="$t('From 0 to 100')"
                    icon="mdi-star-circle-outline"
                    :color="qualityColor(quality.quality)" />
            </VCol>
            <VCol cols="6">
                <ReportKpi
                    :label="$t('Problem level')"
                    :value="quality.maxScore"
                    :hint="$t('From 0 to 10')"
                    icon="mdi-speedometer"
                    :color="severityColor(quality.maxScore)" />
            </VCol>
            <VCol cols="6">
                <ReportKpi
                    :label="$t('Tags')"
                    :value="formatNumber(effectiveTags.length)"
                    :hint="$t('In call')"
                    icon="mdi-tag-outline"
                    color="blue-grey" />
            </VCol>
            <VCol cols="6">
                <ReportKpi
                    :label="$t('Utterances')"
                    :value="formatNumber(speakerStats.totalUtterances)"
                    :hint="`${$t('Operator')}: ${speakerStats.operatorUtterances} · ${$t('Client')}: ${speakerStats.clientUtterances}`"
                    icon="mdi-message-text-outline"
                    color="purple" />
            </VCol>
            <VCol cols="6">
                <ReportKpi
                    :label="$t('Talk time')"
                    :value="formatDuration(call.talk_time_duration)"
                    :hint="`${$t('Wait time')}: ${formatDuration(call.wait_time_duration)}`"
                    icon="mdi-timer-outline"
                    color="deep-orange" />
            </VCol>
            <VCol cols="6">
                <ReportKpi
                    :label="$t('Duration')"
                    :value="formatDuration(call.call_record_duration || call.total_time_duration)"
                    :hint="call.start_time || ''"
                    icon="mdi-clock-outline"
                    color="teal" />
            </VCol>
        </VRow>

        <VAlert
            v-if="!hasTags"
            type="info"
            variant="tonal"
            class="mt-2"
            :text="$t('No tags in call')" />

        <VCard
            v-if="hasTags"
            class="mt-2">
            <VCardTitle class="text-subtitle-1">
                {{ $t('Tag severity') }}
            </VCardTitle>
            <VCardText>
                <ReportChart
                    v-if="severityOption.series"
                    :option="severityOption"
                    :height="240" />
            </VCardText>
        </VCard>

        <VCard
            v-if="tagCountOption.series"
            class="mt-2">
            <VCardTitle class="text-subtitle-1">
                {{ $t('Tags in conversation') }}
            </VCardTitle>
            <VCardText>
                <ReportChart
                    :option="tagCountOption"
                    :height="240" />
            </VCardText>
        </VCard>

        <VCard
            v-if="hasConversation"
            class="mt-2">
            <VCardTitle class="text-subtitle-1">
                {{ $t('Speaker balance') }}
            </VCardTitle>
            <VCardText>
                <ReportChart
                    v-if="speakerOption.series"
                    :option="speakerOption"
                    :height="240" />
            </VCardText>
        </VCard>

        <VCard
            v-if="timelineOption.series"
            class="mt-2">
            <VCardTitle class="text-subtitle-1">
                {{ $t('Tag timeline') }}
            </VCardTitle>
            <VCardText>
                <ReportChart
                    :option="timelineOption"
                    :height="260" />
            </VCardText>
        </VCard>

        <VAlert
            v-if="!hasConversation"
            type="warning"
            variant="tonal"
            class="mt-2"
            :text="$t('No transcript for statistics')" />
    </VSheet>
</template>

<style scoped>

</style>
