<script>
import { convertSeconds } from '@/helpers/convertSeconds.js'
import { createSuccessNotification } from '@/helpers/notificationHelper.js'

export default {
    name: 'CallInfo',
    props: {
        call: {
            type: Object,
            required: true
        }
    },
    data() {
        return {
            short: true,
            comment: null,
            callData: null
        }
    },
    computed: {
        loading() {
            return this.$store.getters['isLoading']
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
    watch: {
        call: {
            deep: true,
            handler(v) {
                this.callData = v
                this.comment = v.comment
            }
        }
    },
    created() {
        this.comment = this.call.comment
        this.callData = this.call
    },
    methods: {
        toHMS(sec) {
            const hms = convertSeconds(sec)
            return `${hms.h.toString().padStart(2, '0')}:${hms.m.toString().padStart(2, '0')}:${hms.s.toString().padStart(2, '0')}`
        },
        async saveCall() {
            const res = await this.$store.dispatch('saveCall', {
                id: this.call.id,
                comment: this.comment
            })
            if (Object.hasOwn(res, 'id')) {
                this.callData = res
                this.$store.commit('addNotification', createSuccessNotification(this.$t('Saved successfully')))
            }
        }
    }
}
</script>

<template>
    <VSheet>
        <VSheet class="text-right">
            <VBtn
                class="mt-2"
                density="comfortable"
                color="default"
                variant="text"
                :text="$t('More')"
                icon="mdi-comment-edit"
                @click="short = !short" />
        </VSheet>
        <VSheet
            v-if="short">
            <div class="text-subtitle-2">
                {{ callData.comment }}
            </div>
        </VSheet>
        <VSheet v-else>
            <VList>
                <VListItem :title=" $t('Contact phone number')">
                    <template #append>
                        {{ callData.contact_phone_number }}
                    </template>
                </VListItem>
                <VListItem :title=" $t('Start time')">
                    <template #append>
                        {{ callData.start_time }}
                    </template>
                </VListItem>
                <VListItem :title=" $t('Finish time')">
                    <template #append>
                        {{ callData.finish_time }}
                    </template>
                </VListItem>
                <VListItem :title=" $t('Call status')">
                    <template #append>
                        {{ callStatus }}
                    </template>
                </VListItem>
            </VList>
            <VTextarea
                v-model="comment"
                :label="$t('Comment')" />
            <VBtn
                :disabled="loading"
                :loading="loading"
                class="mt-4"
                :text="$t('Save')"
                prepend-icon="mdi-content-save"
                @click="saveCall" />
        </VSheet>
    </VSheet>
</template>

<style scoped>

</style>
