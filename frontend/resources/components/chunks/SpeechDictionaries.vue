<script>
export default {
    name: 'SpeechDictionaries',
    props: {
        modelValue: {
            type: Array,
            required: true
        }
    },
    emits: [ 'update:model-value' ],
    data() {
        return {
            value: []
        }
    },
    computed: {
        dictionaries() {
            return this.$store.getters['getDictionaries']
        }
    },
    watch: {
        value(v) {
            this.$emit('update:model-value', v)
        }
    },
    created() {
        this.value = this.modelValue
    }
}
</script>

<template>
    <VAutocomplete
        v-model="value"
        :label="$t('Tags')"
        autocomplete="false"
        :items="dictionaries"
        chips
        closable-chips
        multiple
        item-value="id"
        @update:model-value="value = $event">
        <template #item="{item, props}">
            <VListItem
                v-bind="props"
                :title="item.raw.name">
                <template #prepend>
                    <VIcon
                        :color="item.raw.color"
                        :icon="item.raw.problem_score !== null && item.raw.problem_score > 0 ? 'mdi-alert-circle' : 'mdi-check-circle'" />
                </template>
            </VListItem>
        </template>
        <template #chip="{item,props}">
            <VChip
                v-bind="props"
                :text="item.raw.name">
                <template #prepend>
                    <VIcon
                        :color="item.raw.color"
                        :icon="item.raw.problem_score !== null && item.raw.problem_score > 0 ? 'mdi-alert-circle' : 'mdi-check-circle'" />
                </template>
            </VChip>
        </template>
    </VAutocomplete>
</template>

<style scoped>

</style>
