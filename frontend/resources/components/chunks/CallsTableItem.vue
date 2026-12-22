<script>
import { convertSeconds } from '../../js/helpers/convertSeconds.js'
import { speechStatusMeta } from '../../js/helpers/speechStatus.js'

export default {
    name: 'CallsTableItem',
    props: {
        call: {
            type: Object,
            required: true
        },
        parentId: {
            type: Number,
            default: null
        }
    },
    emits: [ 'on-play-record-click', 'on-speech-click', 'on-contact-click' ],
    computed: {
        activeRecord() {
            return this.$store.getters['getActiveRecord']
        },
        hasSpeechId() {
            return this.call.speech_id !== null
        },
        analyzeFinished() {
            return this.call.analyze_finished
        },
        speechStatus() {
            if (this.call.speech_status) {
                return this.call.speech_status
            }
            if (!this.hasSpeechId) {
                return 'not_queued'
            }
            return this.analyzeFinished ? 'ready' : 'unknown'
        },
        speechStatusInfo() {
            return speechStatusMeta(this.speechStatus)
        },
        hasRecord() {
            return this.call.call_record_file !== null
        },
        isInternal() {
            return this.call.is_internal
        },
        isIncoming() {
            return this.call.direction === 'in'
        },
        isOutgoing() {
            return this.call.direction === 'out'
        },
        isLost() {
            return this.call.call_status === 'lost'
        },
        isReceived() {
            return this.call.call_status === 'received'
        },
        user() {
            return this.call.employee?.user
        },
        userStr() {
            return this.user !== null && this.user !== undefined ? `${this.user.firstname} ${this.user.lastname}` : this.call.employee?.full_name
        },
        callStatus() {
            switch (this.call.call_status) {
                case 'received':
                    return this.$t('Received')
                case 'lost':
                    return this.$t('Lost')
                default:
                    return this.$t('Attention needed')
            }
        }
    },
    methods: {
        toHMS(sec) {
            const hms = convertSeconds(sec)
            return `${hms.h.toString().padStart(2, '0')}:${hms.m.toString().padStart(2, '0')}:${hms.s.toString().padStart(2, '0')}`
        },
        playRecord(call) {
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
            this.$emit('on-play-record-click', call)
        },
        getSpeechAnalyze(call) {
            this.$emit('on-speech-click', call)
        }
    }
}
</script>

<template>
    <tr
        :class="
            {
                'bg-amber-lighten-4':call.unique,
                'bg-grey-lighten-3': call?.related?.length>0
            }
        ">
        <td
            :class="{'parent': call?.related?.length > 0, 'child': parentId !== null && parentId === call.id}"
            class="position-relative">
            <VBtn
                v-if="parentId !== null"
                class="position-absolute top-0 left-0"
                density="comfortable"
                size="small"
                variant="plain"
                color="default"
                readonly
                icon="mdi-link" />
            <VBtnGroup
                size="small"
                variant="text"
                density="comfortable">
                <VBtn
                    v-tooltip="`${call.call_session_id} - ${callStatus}`"
                    size="small"
                    density="comfortable"
                    :color="isLost ? 'error': (isReceived ? 'success' : 'secondary')"
                    :icon="isLost ? 'mdi-thumb-down': (isReceived ? 'mdi-thumb-up' : 'mdi-help-circle')" />
                <VBtn
                    size="small"
                    density="comfortable"
                    color="default"
                    icon="mdi-phone"
                    @click="getSpeechAnalyze(call)" />
                <VBtn
                    v-if="call.unique"
                    size="small"
                    color="error"
                    icon="mdi-alert" />
                <VBtn
                    v-if="hasRecord"
                    size="small"
                    density="comfortable"
                    :icon="activeRecord.url === call.call_record_file && activeRecord.playing ? 'mdi-pause' : 'mdi-play'"
                    @click.stop="playRecord(call)" />
                <VBtn
                    v-if="hasSpeechId && analyzeFinished"
                    size="small"
                    density="comfortable"
                    color="purple"
                    icon="mdi-text"
                    @click.stop="getSpeechAnalyze(call)" />
                <VBtn
                    v-else-if="hasSpeechId && !analyzeFinished"
                    size="small"
                    color="grey"
                    icon="mdi-hours-24" />
            </VBtnGroup>
        </td>
        <td>
            <VChip
                v-if="call.virtual_number?.number"
                size="small"
                density="comfortable"
                prepend-icon="mdi-phone"
                :text="call.virtual_number?.number" />
        </td>
        <td>{{ call.scenario?.name }}</td>
        <td>{{ call.last_scenario_operation_name }}</td>
        <td>{{ userStr }}</td>
        <td>
            <VHover>
                <template #default="{ isHovering, props }">
                    <VChip
                        v-bind="props"
                        size="small"
                        :color="isHovering ? 'yellow-darken-2' : 'default'"
                        density="comfortable"
                        :prepend-icon="call.in_ ? 'mdi-account-check' :'mdi-account-plus'"
                        :text="call.contact_phone_number"
                        @click="$emit('on-contact-click', call.contact_phone_number)" />
                </template>
            </VHover>
        </td>
        <td>
            <VSheet
                v-if="call && call.tags !== null && call.tags.length > 0">
                <VMenu
                    v-if="call.tags.length > 1"
                    max-width="250"
                    open-on-hover>
                    <template #activator="{props}">
                        <VChip
                            v-bind="props"
                            density="comfortable"
                            prepend-icon="mdi-tag"
                            size="small"
                            class="mr-1 mb-1"
                            :text="call.tags[0].dictionary_name + ` + ${call.tags.length - 1}`"
                            :color="call.tags[0].dictionary_color" />
                    </template>
                    <VCard :title="$t('Tags')">
                        <VCardText>
                            <VChip
                                v-for="tag in call.tags"
                                :key="tag"
                                density="comfortable"
                                prepend-icon="mdi-tag"
                                size="small"
                                class="mr-1 mb-1"
                                :text="tag.dictionary_name + '...'"
                                :color="tag.dictionary_color" />
                        </VCardText>
                    </VCard>
                </VMenu>
                <VChip
                    v-else
                    density="comfortable"
                    prepend-icon="mdi-tag"
                    size="small"
                    class="mr-1 mb-1"
                    :text="call.tags[0].dictionary_name"
                    :color="call.tags[0].dictionary_color" />
            </VSheet>
        </td>
        <td>
            <VChip
                v-if="hasSpeechId"
                :color="speechStatusInfo.color"
                :prepend-icon="speechStatusInfo.icon"
                :text="$t(speechStatusInfo.label)"
                size="small"
                density="comfortable"
                variant="tonal" />
        </td>
        <td class="text-center">
            <VIcon
                v-if="isIncoming"
                size="small"
                icon="mdi-phone-incoming"
                color="green" />
            <VIcon
                v-else-if="isOutgoing"
                size="small"
                color="blue"
                icon="mdi-phone-outgoing" />
        </td>
        <td>{{ isInternal ? $t('Yes') : $t('No') }}</td>
        <td>{{ call.start_time }}</td>
        <td>{{ call.answer_time }}</td>
        <td>{{ call.finish_time }}</td>
        <td>{{ call.finish_reason ? $t(call.finish_reason) : '' }}</td>
        <td>
            <VChip
                size="small"
                density="comfortable"
                prepend-icon="mdi-timer">
                {{ toHMS(call.talk_time_duration) }}
            </VChip>
        </td>
        <td>
            <VChip
                size="small"
                density="comfortable"
                prepend-icon="mdi-timer">
                {{ toHMS(call.wait_time_duration) }}
            </VChip>
        </td>
        <td>
            <VChip
                size="small"
                density="comfortable"
                prepend-icon="mdi-timer">
                {{ toHMS(call.call_record_duration) }}
            </VChip>
        </td>
    </tr>
    <CallsTableItem
        v-for="c in call?.related"
        :key="c.id"
        :parent-id="c.id"
        :call="c"
        @on-speech-click="$emit('on-speech-click', c)" />
</template>

<style scoped>
.parent {
    border-left: 5px solid rgba(0, 0, 0, 0.7);
}

.child {
    border-left: 5px solid rgba(0, 0, 0, 0.3);
}

.related {
    background: rgba(0, 0, 0, 0.1);
}
</style>
