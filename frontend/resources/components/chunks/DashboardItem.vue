<script>
import ConfirmationDialog from './ConfirmationDialog.vue'
import DashboardPanel from './DashboardPanel.vue'

export default {
    name: 'DashboardItem',
    components: { DashboardPanel, ConfirmationDialog },
    props: {
        active: {
            type: Boolean,
            default: false
        },
        dashboard: {
            type: Object,
            required: true
        }
    },
    emits: [ 'on-edit', 'on-delete', 'on-add-panel' ],
    methods: {
        async deleteDashboard() {
            const ok = await this.$refs.del.show({
                title: this.$t('Delete dashboard'),
                message: this.$t('Dashboard and panels will be deleted'),
                okText: this.$t('Delete'),
                okIcon: 'mdi-trash-can',
                okColor: 'error'
            })
            if (ok) {
                await this.$store.dispatch('deleteDashboard', this.dashboard.id)
                this.$emit('on-delete', this.dashboard.id)
            }

        },
        onAddPanel() {

        }
    }
}
</script>

<template>
    <VWindowItem :value="dashboard.id">
        <div class="text-right">
            <VBtn
                rounded
                variant="text"
                density="compact"
                color="default"
                icon="mdi-pencil"
                class="ml-2"
                @click="$emit('on-edit', dashboard)" />
            <VBtn
                variant="text"
                rounded
                class="ml-2"
                density="compact"
                color="error"
                icon="mdi-trash-can"
                @click="deleteDashboard()" />
        </div>
        <VContainer
            v-if="dashboard.panels.length > 0"
            fluid>
            <VRow v-if="active">
                <DashboardPanel
                    v-for="panel in dashboard.panels"
                    :key="panel.id"
                    :panel="panel" />
            </VRow>
        </VContainer>
        <VEmptyState
            v-else
            :text="$t('You haven not added any information tiles')" />
        <ConfirmationDialog ref="del" />
    </VWindowItem>
</template>

<style scoped>

</style>
