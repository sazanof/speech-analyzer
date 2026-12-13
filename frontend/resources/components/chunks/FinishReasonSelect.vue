<script>
export default {
    name: 'FinishReasonSelect',
    props: {
        modelValue: {
            type: Object,
            required: true
        }
    },
    emits: [ 'update:model-value' ],
    data() {
        return {
            reason: [],
            items: [
                {
                    title: this.$t('internal_error'),
                    value: 'internal_error'
                },
                {
                    title: this.$t('no_operation'),
                    value: 'no_operation'
                },
                {
                    title: this.$t('no_success_subscriber_call'),
                    value: 'no_success_subscriber_call'
                },
                {
                    title: this.$t('no_success_operator_call'),
                    value: 'no_success_operator_call'
                },
                {
                    title: this.$t('operator_busy'),
                    value: 'operator_busy'
                },
                {
                    title: this.$t('operator_not_responsible'),
                    value: 'operator_not_responsible'
                },
                {
                    title: this.$t('operator_disconnects'),
                    value: 'operator_disconnects'
                },
                {
                    title: this.$t('operator_number_problems'),
                    value: 'operator_number_problems'
                },
                {
                    title: this.$t('sip_offline'),
                    value: 'sip_offline'
                },
                {
                    title: this.$t('subscriber_disconnects'),
                    value: 'subscriber_disconnects'
                },
                {
                    title: this.$t('timeout'),
                    value: 'timeout'
                }
            ]
        }
    },
    watch: {
        reason() {
            this.$emit('update:model-value', this.reason)
        }
    },
    created() {
        this.reason = this.modelValue
    }
}
</script>

<template>
    <VAutocomplete
        v-model="reason"
        multiple
        chips
        closable-chips
        clearable
        :label="$t('Finish reason')"
        :items="items" />
</template>

<style scoped>

</style>
