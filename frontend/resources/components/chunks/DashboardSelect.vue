<script>
export default {
    name: 'DashboardSelect',
    modelValue: {
        type: Number,
        required: true
    },
    emits: [ 'update:model-value' ],
    data() {
        return {
            db: null
        }
    },
    computed: {
        dashboards() {
            return this.$store.getters['getDashboards']
        }
    },
    watch: {
        db() {
            this.$emit('update:model-value', this.db)
        }
    },
    async created() {
        await this.getDashboards()
        this.db = this.modelValue
    },
    methods: {
        async getDashboards() {
            await this.$store.dispatch('getDashboards')
        }
    }
}
</script>

<template>
    <VSelect
        v-model="db"
        :label="$t('Dashboard')"
        clearable
        :items="dashboards"
        item-value="id"
        item-title="name" />
</template>

<style scoped>

</style>
