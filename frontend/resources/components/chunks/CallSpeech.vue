<script>
import { convertSeconds } from '../../js/helpers/convertSeconds.js'
import {
    createErrorNotification,
    createSuccessNotification,
    createWarningNotification
} from '../../js/helpers/notificationHelper.js'
import { isSpeechBusy, speechStatusMeta } from '../../js/helpers/speechStatus.js'
import CallInfo from './CallInfo.vue'
import CallStatistics from './CallStatistics.vue'

export default {
    name: 'CallSpeech',
    components: { CallInfo, CallStatistics },
    props: {
        modelValue: {
            type: Boolean,
            default: false
        },
        call: {
            type: Object,
            default: null
        }
    },
    emits: [ 'update:model-value' ],
    data() {
        return {
            hasConversation: undefined,
            loading: false,
            show: false,
            conversation: null,
            callDetails: null,
            connectionError: null,
            showCorrected: false,
            pdfLoading: false,
            reanalyzeLoading: false,
            retryLoading: false,
            pollingMode: 'reanalysis',
            statusInfo: null,
            statusTimer: null,
            tab: 'transcript'
        }
    },
    computed: {
        currentCall() {
            return this.callDetails || this.call
        },
        hasRecord() {
            return Boolean(this.currentCall?.call_record_file)
        },
        activeRecord() {
            return this.$store.getters['getActiveRecord']
        },
        playingRecord() {
            return Boolean(
                this.hasRecord
                && this.activeRecord.url === this.currentCall.call_record_file
                && this.activeRecord.playing
            )
        },
        employeeName() {
            const employee = this.currentCall?.employee
            if (!employee) {
                return ''
            }
            const user = employee.user
            if (user && (user.firstname || user.lastname)) {
                return `${user.firstname || ''} ${user.lastname || ''}`.trim()
            }
            return employee.full_name || ''
        },
        directionLabel() {
            switch (this.currentCall?.direction) {
                case 'in':
                    return this.$t('Incoming')
                case 'out':
                    return this.$t('Outgoing')
                default:
                    return ''
            }
        },
        hasCorrected() {
            return (this.conversation || []).some(
                c => c.analysis?.corrected_text && c.analysis.corrected_text !== c.text
            )
        },
        speechStatus() {
            return this.statusInfo?.status || this.currentCall?.speech_status || 'unknown'
        },
        speechStatusInfo() {
            return speechStatusMeta(this.speechStatus)
        },
        isRecognitionFailed() {
            if (this.statusInfo?.recognize_status !== undefined) {
                return this.statusInfo.recognize_status === 3
            }
            return this.speechStatus === 'failed'
        }
    },
    watch: {
        async show(v) {
            this.$emit('update:model-value', v)
            if (v) {
                this.tab = 'transcript'
                await this.refreshStatus()
            } else {
                this.stopStatusPolling()
            }
        },
        async call() {
            this.stopStatusPolling()
            this.statusInfo = null
            this.callDetails = null
            this.tab = 'transcript'
            await this.getConversation()
        },
        modelValue(v) {
            this.show = v
        }
    },
    async mounted() {
        this.show = this.modelValue
        if (this.show) {
            await this.getConversation()
        }
    },
    beforeUnmount() {
        this.stopStatusPolling()
    },
    methods: {
        close() {
            this.show = false
            this.$emit('update:model-value', this.show)
        },
        async getConversation() {
            if (!this.call?.id) {
                return
            }
            this.conversation = []
            this.hasConversation = undefined
            this.showCorrected = false
            this.connectionError = null
            this.loading = true
            try {
                const res = await this.$store.dispatch('getSpeechConversation', this.call.id)
                if (res?.success && res.data) {
                    this.callDetails = res.data.call || null
                    this.conversation = res.data.conversation || []
                    this.hasConversation = this.conversation.length > 0
                    this.connectionError = res.data.speech_error || null
                    if (res.data.speech_status) {
                        this.statusInfo = {
                            ...(this.statusInfo || {}),
                            status: res.data.speech_status
                        }
                        this.setCallStatus(res.data.speech_status)
                        if (this.show && !this.statusTimer && isSpeechBusy(this.speechStatus)) {
                            this.startStatusPolling(false)
                        }
                    }
                } else {
                    this.connectionError = res?.message
                    this.hasConversation = false
                }
            } catch (error) {
                if (error?.response?.status === 404) {
                    this.hasConversation = false
                } else {
                    this.connectionError = error?.response?.data?.message || error?.message
                    this.hasConversation = false
                }
            } finally {
                this.loading = false
            }
        },
        async refresh() {
            await this.getConversation()
        },
        async refreshStatus() {
            if (!this.call?.id) {
                return null
            }
            try {
                const res = await this.$store.dispatch('getSpeechStatus', this.call.id)
                if (res?.data) {
                    this.statusInfo = res.data
                    this.setCallStatus(res.data.status)
                    if (this.show && !this.statusTimer && isSpeechBusy(res.data.status)) {
                        this.startStatusPolling(false)
                    }
                    return res.data.status
                }
            } catch {
                return null
            }
            return null
        },
        startStatusPolling(notify = false) {
            this.stopStatusPolling()
            this.statusTimer = setInterval(async () => {
                const status = await this.refreshStatus()
                if (!status || !isSpeechBusy(status)) {
                    this.stopStatusPolling()
                    const retryMode = this.pollingMode === 'retry'
                    if (notify && status === 'ready') {
                        this.$store.commit('addNotification', createSuccessNotification(this.$t(retryMode ? 'Recognition finished' : 'Reanalysis finished')))
                    } else if (notify && retryMode && status === 'transcribed') {
                        this.$store.commit('addNotification', createSuccessNotification(this.$t('Recognition finished')))
                    } else if (notify && status === 'failed') {
                        this.$store.commit('addNotification', createErrorNotification(this.$t(retryMode ? 'Recognition failed' : 'Reanalysis failed')))
                    }
                    if (status === 'ready' || (retryMode && status === 'transcribed')) {
                        await this.getConversation()
                    }
                }
            }, 5000)
        },
        stopStatusPolling() {
            if (this.statusTimer) {
                clearInterval(this.statusTimer)
                this.statusTimer = null
            }
        },
        setCallStatus(status) {
            if (!status || !this.call?.id) {
                return
            }
            this.$store.commit('setCallSpeechStatus', { id: this.call.id, status })
        },
        toggleRecord() {
            const call = this.currentCall
            if (!call?.call_record_file) {
                return
            }
            if (this.activeRecord.url === call.call_record_file && this.activeRecord.playing) {
                this.$store.commit('setRecordPlayStatus', false)
            } else {
                this.$store.commit('setActiveCall', call)
                this.$store.commit('setActiveRecord', {
                    playing: true,
                    duration: call.call_record_duration,
                    url: call.call_record_file
                })
            }
        },
        reanalysisReason(res) {
            switch (res?.data?.reason || res?.message) {
                case 'already_pending':
                    return this.$t('Reanalysis already in progress')
                case 'not_recognized':
                    return this.$t('Speech is not transcribed yet')
                case 'not_queued':
                    return this.$t('Speech not queued yet')
                default:
                    return this.$t('Reanalysis unavailable')
            }
        },
        toHMS(sec) {
            const hms = convertSeconds(sec)
            return `${hms.h.toString().padStart(2, '0')}:${hms.m.toString().padStart(2, '0')}:${hms.s.toString().padStart(2, '0')}`
        },
        retryReason(res) {
            switch (res?.data?.reason || res?.message) {
                case 'already_pending':
                    return this.$t('Recognition retry already in progress')
                case 'not_failed':
                    return this.$t('Recognition not failed')
                case 'not_queued':
                    return this.$t('Speech not queued yet')
                default:
                    return this.$t('Recognition retry unavailable')
            }
        },
        formatDateTime(value) {
            if (!value) {
                return ''
            }
            const date = new Date(value)
            return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
        },
        async retryRecognition() {
            if (this.retryLoading) {
                return
            }
            this.retryLoading = true
            try {
                const res = await this.$store.dispatch('retrySpeechRecognition', this.call.id)
                if (res?.success && res?.data?.queued) {
                    this.statusInfo = res.data
                    this.setCallStatus(res.data.status || 'new')
                    this.$store.commit('addNotification', createSuccessNotification(this.$t('Recognition retry queued notification')))
                    this.pollingMode = 'retry'
                    this.startStatusPolling(true)
                } else {
                    this.$store.commit('addNotification', createWarningNotification(this.retryReason(res)))
                    await this.refreshStatus()
                }
            } catch (error) {
                const message = error?.response?.data?.message
                    || error?.response?.data?.detail
                    || error?.message
                    || this.$t('Error')
                this.$store.commit('addNotification', createErrorNotification(message))
            } finally {
                this.retryLoading = false
            }
        },
        async reanalyze() {
            if (this.reanalyzeLoading) {
                return
            }
            this.reanalyzeLoading = true
            try {
                const res = await this.$store.dispatch('analyzeConversation', this.call.id)
                if (res?.success && res?.data?.queued) {
                    this.statusInfo = res.data
                    this.setCallStatus(res.data.status || 'reanalyze_pending')
                    this.$store.commit('addNotification', createSuccessNotification(this.$t('Reanalysis queued notification')))
                    this.pollingMode = 'reanalysis'
                    this.startStatusPolling(true)
                } else {
                    this.$store.commit('addNotification', createWarningNotification(this.reanalysisReason(res)))
                    await this.refreshStatus()
                }
            } catch (error) {
                const message = error?.response?.data?.message
                    || error?.response?.data?.detail
                    || error?.message
                    || this.$t('Error')
                this.$store.commit('addNotification', createErrorNotification(message))
            } finally {
                this.reanalyzeLoading = false
            }
        },
        async downloadPdf() {
            if (!this.call?.id) {
                return
            }
            this.pdfLoading = true
            try {
                await this.$store.dispatch('downloadCallPdf', this.call.id)
            } catch (error) {
                const message = error?.response?.data?.detail
                    || error?.message
                    || this.$t('Error')
                this.$store.commit('addNotification', createErrorNotification(message))
            } finally {
                this.pdfLoading = false
            }
        }
    }
}
</script>

<template>
    <Teleport to="body">
        <VNavigationDrawer
            v-model="show"
            width="560"
            location="right"
            temporary
            rounded="0">
            <VSheet style="z-index:100" class="position-absolute top-0 right-0 mr-4 mt-2">
                <VBtn
                    v-if="hasRecord"
                    v-tooltip="$t('Listen to record')"
                    :icon="playingRecord ? 'mdi-pause' : 'mdi-play'"
                    color="default"
                    density="comfortable"
                    variant="plain"
                    @click="toggleRecord" />
                <VBtn
                    v-tooltip="$t('Export to PDF')"
                    icon="mdi-file-pdf-box"
                    color="default"
                    density="comfortable"
                    variant="plain"
                    :disabled="pdfLoading"
                    :loading="pdfLoading"
                    @click="downloadPdf" />
                <VBtn
                    icon="mdi-refresh"
                    color="default"
                    density="comfortable"
                    variant="plain"
                    :disabled="loading"
                    :loading="loading"
                    @click="refresh" />
                <VBtn
                    icon="mdi-close"
                    color="default"
                    density="comfortable"
                    variant="plain"
                    @click="close" />
            </VSheet>

            <VSheet
                v-if="currentCall"
                class="pa-4">
                <VTabs
                    v-model="tab"
                    density="compact"
                    color="yellow-darken-2"
                    show-arrows>
                    <VTab
                        value="transcript"
                        :text="$t('Transcript')"
                        prepend-icon="mdi-message-text-outline" />
                    <VTab
                        value="statistics"
                        :text="$t('Call statistics')"
                        prepend-icon="mdi-chart-box-outline" />
                </VTabs>

                <VWindow v-model="tab" class="pa-2">
                    <VWindowItem value="transcript">
                        <VSheet
                            v-if="currentCall.tags !== null && currentCall.tags.length > 0">
                            <div class="text-body-large font-weight-bold mb-2">
                                {{ $t('Tags') }}
                            </div>
                            <VChip
                                v-for="tag in currentCall.tags"
                                :key="tag"
                                size="small"
                                prepend-icon="mdi-tag"
                                class="mr-2 mb-2"
                                variant="outlined"
                                :text="tag.dictionary_name"
                                :color="tag.dictionary_color" />

                            <VDivider class="my-2" />
                        </VSheet>
                        <VSheet class="d-flex align-center flex-wrap ga-2 mb-4 mt-2">
                            <VBtn
                                v-if="hasConversation === true"
                                prepend-icon="mdi-restore"
                                :text="$t('Reanalyze conversation')"
                                density="comfortable"
                                :loading="reanalyzeLoading"
                                :disabled="reanalyzeLoading || speechStatusInfo.busy"
                                @click="reanalyze" />
                            <VBtn
                                v-if="isRecognitionFailed && hasConversation !== true"
                                prepend-icon="mdi-refresh"
                                :text="$t('Retry recognition')"
                                density="comfortable"
                                :loading="retryLoading"
                                :disabled="retryLoading || speechStatusInfo.busy"
                                @click="retryRecognition" />
                            <VSpacer />
                            <VChip
                                v-if="speechStatus"
                                size="small"
                                variant="tonal"
                                :color="speechStatusInfo.color"
                                :prepend-icon="speechStatusInfo.icon"
                                :text="$t(speechStatusInfo.label)" />
                        </VSheet>
                        <VAlert
                            v-if="statusInfo?.next_attempt_at"
                            type="warning"
                            variant="tonal"
                            density="compact"
                            class="mb-2">
                            {{ $t('Speech retry scheduled') }}: {{ formatDateTime(statusInfo.next_attempt_at) }}
                            <span v-if="statusInfo.attempts">
                                ({{ $t('Attempts') }}: {{ statusInfo.attempts }} / {{ statusInfo.max_attempts }})
                            </span>
                            <div v-if="statusInfo.error" class="text-body-small mt-1">
                                {{ statusInfo.error }}
                            </div>
                        </VAlert>
                        <VAlert
                            v-else-if="isRecognitionFailed && statusInfo?.error"
                            type="error"
                            variant="tonal"
                            density="compact"
                            class="mb-2">
                            <div class="font-weight-bold">{{ $t('Last recognition error') }}</div>
                            <div class="text-body-small">{{ statusInfo.error }}</div>
                            <div v-if="statusInfo.attempts" class="text-caption mt-1">
                                {{ $t('Attempts') }}: {{ statusInfo.attempts }} / {{ statusInfo.max_attempts }}
                            </div>
                        </VAlert>
                        <VDivider />

                        <VSheet class="py-2">
                            <div class="text-body-large font-weight-bold mb-2">
                                {{ $t('Call information') }}
                            </div>
                            <VList density="compact">
                                <VListItem
                                    :title="$t('Contact phone number')"
                                    :subtitle="currentCall.contact_phone_number || '—'" />
                                <VListItem
                                    :title="$t('User')"
                                    :subtitle="employeeName || '—'" />
                                <VListItem
                                    :title="$t('Direction')"
                                    :subtitle="directionLabel || '—'" />
                                <VListItem
                                    :title="$t('Scenario')"
                                    :subtitle="currentCall.scenario?.name || '—'" />
                                <VListItem
                                    :title="$t('Start time')"
                                    :subtitle="currentCall.start_time || '—'" />
                                <VListItem
                                    :title="$t('Finish time')"
                                    :subtitle="currentCall.finish_time || '—'" />
                                <VListItem
                                    :title="$t('Call record duration')"
                                    :subtitle="currentCall.call_record_duration ? toHMS(currentCall.call_record_duration) : '—'" />
                            </VList>
                            <VBtn
                                v-if="hasRecord"
                                prepend-icon="mdi-play"
                                :text="$t('Listen to record')"
                                density="comfortable"
                                variant="tonal"
                                class="mt-2"
                                @click="toggleRecord" />
                        </VSheet>

                        <VDivider />

                        <VSheet>
                            <CallInfo :call="currentCall" />
                        </VSheet>

                        <VAlert
                            v-if="connectionError"
                            type="warning"
                            variant="tonal"
                            density="compact"
                            class="mt-2 mb-2">
                            {{ connectionError }}
                        </VAlert>

                        <VSheet v-if="hasConversation === true">
                            <div class="d-flex align-center mb-2">
                                <div class="text-body-large font-weight-bold mb-2">
                                    {{ $t('Conversation') }} ({{ toHMS(currentCall.call_record_duration) }})
                                </div>
                                <VSpacer />
                                <VBtnToggle
                                    v-if="hasCorrected"
                                    v-model="showCorrected"
                                    density="compact"
                                    variant="outlined"
                                    divided
                                    mandatory>
                                    <VBtn
                                        :value="false"
                                        :text="$t('Original')" />
                                    <VBtn
                                        :value="true"
                                        :text="$t('Corrected')" />
                                </VBtnToggle>
                            </div>
                            <VSheet
                                v-for="c in conversation"
                                :key="c.id"
                                :class="c.speaker"
                                class="position-relative dialog-item">
                                <VAvatar
                                    class="abs-avatar"
                                    :class="c.speaker"
                                    variant="tonal"
                                    :color="c.speaker === 'client' ? 'purple' : 'orange'"
                                    :text="c.speaker === 'client' ? 'К' : 'О'" />
                                <VCard
                                    rounded="lg"
                                    max-width="400"
                                    class="mb-4 dialog-card"
                                    variant="tonal"
                                    :color="c.speaker === 'client' ? 'primary' : 'grey'">
                                    <template #text>
                                        <VChip
                                            size="small"
                                            density="compact"
                                            class="mb-2">
                                            {{ toHMS(c.start_time) }}
                                        </VChip>
                                        <VSheet v-if="showCorrected && c.analysis?.corrected_text">
                                            {{ c.analysis.corrected_text }}
                                        </VSheet>
                                        <VSheet v-else-if="c.text_with_highlights">
                                            <span v-html="c.text_with_highlights" />
                                        </VSheet>
                                        <VSheet v-else>
                                            {{ c.text }}
                                        </VSheet>
                                        <template v-if="c.analysis?.corrections?.length">
                                            <VDivider class="my-2" />
                                            <VChip
                                                v-for="(correction, index) in c.analysis.corrections"
                                                :key="index"
                                                size="x-small"
                                                density="compact"
                                                class="mr-1 mb-1"
                                                prepend-icon="mdi-swap-horizontal">
                                                {{ correction.alias }} → {{ correction.canonical }}
                                            </VChip>
                                        </template>
                                    </template>
                                </VCard>
                            </VSheet>
                        </VSheet>
                        <VSheet
                            v-else-if="hasConversation === false"
                            class="text-center text-medium-emphasis py-8">
                            <VIcon
                                size="48"
                                icon="mdi-message-text-clock-outline"
                                class="mb-2" />
                            <div>{{ $t('No conversation yet') }}</div>
                            <div class="text-caption">
                                {{ $t(speechStatusInfo.label) }}
                            </div>
                        </VSheet>
                    </VWindowItem>

                    <VWindowItem value="statistics">
                        <CallStatistics
                            v-if="tab === 'statistics'"
                            :call="currentCall"
                            :conversation="conversation || []" />
                    </VWindowItem>
                </VWindow>
            </VSheet>
        </VNavigationDrawer>
    </Teleport>
</template>

<style scoped lang="scss">


.dialog-item {
    display: flex;
    align-items: flex-start;

    .abs-avatar {
        position: relative;
        top: 0;

    }

    &.operator {
        justify-content: right;
        flex-direction: row-reverse;

        .abs-avatar {
            margin-left: 10px
        }
    }

    &.client {
        justify-content: left;

        .abs-avatar {
            margin-right: 10px
        }
    }
}


</style>
