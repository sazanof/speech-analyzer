<script>
export default {
    name: 'SettingsPage',
    created() {
        this.$store.commit('setTitle', this.$t('Settings'))
    }
}
</script>

<template>
    <VSheet class="pa-4">
        <VTabs
            color="yellow-darken-2"
            density="comfortable"
            show-arrows>
            <VTab
                :to="{ name: 'settings.scheduler' }"
                :text="$t('Scheduler')" />
            <VTab
                :to="{ name: 'settings.logs' }"
                :text="$t('Webhook logs')" />
            <VTab
                :to="{ name: 'settings.workers' }"
                :text="$t('Workers')" />
        </VTabs>
        <VDivider class="mb-4" />
        <RouterView />
    </VSheet>
</template>
