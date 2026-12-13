<script>
import { convertSeconds } from '../../js/helpers/convertSeconds.js'
import CallInfo from './CallInfo.vue'

export default {
    name: 'CallSpeech',
    components: { CallInfo },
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
            connectionError: null
        }
    },
    watch: {
        async show(v) {
            this.$emit('update:model-value', this.show)
            if (this.show) {

            }
        },
        async call() {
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
    methods: {
        close() {
            this.show = false
            this.$emit('update:model-value', this.show)
        },
        async getConversation() {
            this.conversation = null
            this.hasConversation = undefined
            this.loading = true
            const res = await this.$store.dispatch('getSpeechConversation', this.call.id).catch(e => {
                if (e.response.status === 404) {
                    this.hasConversation = false
                }
            }).finally(() => {
                this.loading = false
            })
            if (res?.success) {
                this.conversation = res.data.data
                this.hasConversation = true
            } else {
                this.connectionError = res?.message
            }

        },
        toHMS(sec) {
            const hms = convertSeconds(sec)
            return `${hms.h.toString().padStart(2, '0')}:${hms.m.toString().padStart(2, '0')}:${hms.s.toString().padStart(2, '0')}`
        },
        async reanalyze() {
            await this.$store.dispatch('analyzeConversation', this.call.id)
        }
    }
}
</script>

<template>
    <VNavigationDrawer
        v-model="show"
        class="top-0 bottom-0 pt-10 fill-height border-s-lg"
        width="500"
        location="right">
        <VSheet class="position-absolute top-0 right-0 mr-4 mt-2">
            <VBtn
                icon="mdi-refresh"
                color="default"
                density="comfortable"
                variant="plain"
                :disabled="loading"
                :loading="loading"
                @click="getConversation" />
            <VBtn
                icon="mdi-close"
                color="default"
                density="comfortable"
                variant="plain"
                @click="close" />
        </VSheet>

        <VSheet
            v-if="call"
            class="pa-4">
            <VSheet
                v-if="call.tags !== null && call.tags.length > 0">
                <div class="text-h6 mb-2">
                    {{ $t('Tags') }}
                </div>
                <VChip
                    v-for="tag in call.tags"
                    :key="tag"
                    size="small"
                    prepend-icon="mdi-tag"
                    class="mr-3 mb-2"
                    :text="tag.dictionary_name"
                    :color="tag.dictionary_color" />

                <VDivider class="my-2" />
            </VSheet>
            <VBtn
                v-if="hasConversation === true"
                class="mb-4 mt-2"
                prepend-icon="mdi-restore"
                :text="$t('Reanalyze conversation')"
                density="comfortable"
                @click="reanalyze" />
            <VDivider />

            <VSheet>
                <CallInfo :call="call" />
            </VSheet>

            <VSheet v-if="hasConversation === true">
                <div class="text-h6 mb-2">
                    {{ $t('Conversation') }} ({{ toHMS(call.call_record_duration) }})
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
                            <VSheet
                                v-if="c.text_with_highlights"
                                v-html="c.text_with_highlights" />
                            <VSheet v-else>
                                {{ c.text }}
                            </VSheet>
                        </template>
                    </VCard>
                </VSheet>
            </VSheet>
        </VSheet>
    </VNavigationDrawer>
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
