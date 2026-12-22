<script>

import CallsTableItem from './CallsTableItem.vue'
import RecordPlayer from './RecordPlayer.vue'
import CallSpeech from './CallSpeech.vue'

export default {
    name: 'CallsTable',
    components: { CallSpeech, RecordPlayer, CallsTableItem },
    props: {
        calls: {
            type: Object,
            default: null
        }
    },
    emits: [ 'on-contact-click' ],
    data() {
        return {
            bounds: null,
            showSpeech: false,
            speech: null
        }
    },

    methods: {
        scrollRight() {
            this.$refs.table.$el.querySelector('.v-table__wrapper').scrollLeft += 200
        },
        scrollLeft() {
            this.$refs.table.$el.querySelector('.v-table__wrapper').scrollLeft -= 200
        },
        onSpeechClick(e) {
            this.showSpeech = true
            this.speech = e
        }
    }
}
</script>

<template>
    <VSheet>
        <VSheet ref="sheet">
            <VBtn
                density="comfortable"
                color="yellow-darken-2"
                class="arrow left ml-4"
                icon="mdi-chevron-left"
                @click="scrollLeft" />
            <VBtn
                density="comfortable"
                color="yellow-darken-2"
                class="arrow right mr-4"
                icon="mdi-chevron-right"
                @click="scrollRight" />
            <VTable ref="table">
                <thead>
                    <tr>
                        <th />
                        <th>{{ $t('Phone number') }}</th>
                        <th>{{ $t('Scenario') }}</th>
                        <th>{{ $t('Last scenario operation') }}</th>
                        <th>{{ $t('User') }}</th>
                        <th>{{ $t('Contact phone number') }}</th>
                        <th>{{ $t('Tags') }}</th>
                        <th>{{ $t('Speech status') }}</th>
                        <th>{{ $t('Direction') }}</th>
                        <th>{{ $t('Is internal') }}</th>
                        <th>{{ $t('Start time') }}</th>
                        <th>{{ $t('Answered time') }}</th>
                        <th>{{ $t('Finish time') }}</th>
                        <th>{{ $t('Finish reason') }}</th>
                        <th>{{ $t('Talk time duration') }}</th>
                        <th>{{ $t('Wait time duration') }}</th>
                        <th>{{ $t('Total time duration') }}</th>
                    </tr>
                </thead>
                <tbody>
                    <CallsTableItem
                        v-for="call in calls"
                        :key="call.id"
                        :call="call"
                        @on-contact-click="$emit('on-contact-click', $event)"
                        @on-speech-click="onSpeechClick" />
                </tbody>
            </VTable>
            <RecordPlayer />
        </VSheet>
        <Teleport
            to="body">
            <CallSpeech
                v-model="showSpeech"
                :call="speech" />
        </Teleport>
    </VSheet>
</template>

<style scoped lang="scss">
.arrow {
    position: absolute;
    right: 0;
    top: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: #ddd;
    z-index: 100;

    &.left {
        right: auto;
        left: 0
    }
}
</style>
