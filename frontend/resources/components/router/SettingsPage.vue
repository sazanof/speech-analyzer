<script>
import PageWrapper from '../chunks/PageWrapper.vue'

export default {
    name: 'SettingsPage',
    components: { PageWrapper },
    created() {
        this.$store.commit('setTitle', this.$t('Settings'))
    }
}
</script>

<template>
    <PageWrapper>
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
            <VTab
                :to="{ name: 'settings.notifications' }"
                :text="$t('Email notifications')" />
            <VTab
                :to="{ name: 'settings.users' }"
                :text="$t('Users')" />
        </VTabs>
        <VDivider class="mb-4" />
        <VSheet class="pa-4">
            <RouterView />
        </VSheet>
    </PageWrapper>
</template>
