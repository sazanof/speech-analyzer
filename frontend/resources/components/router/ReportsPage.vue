<script>
import NoSearches from '../chunks/NoSearches.vue'
import PageWrapper from '../chunks/PageWrapper.vue'
import ReportFilter from '../chunks/ReportFilter.vue'
import QualityReport from '../chunks/reports/QualityReport.vue'
import StandardsReport from '../chunks/reports/StandardsReport.vue'
import WorkloadReport from '../chunks/reports/WorkloadReport.vue'
import LostReport from '../chunks/reports/LostReport.vue'
import CoverageReport from '../chunks/reports/CoverageReport.vue'

export default {
    name: 'ReportsPage',
    components: {
        CoverageReport,
        LostReport,
        NoSearches,
        PageWrapper,
        QualityReport,
        ReportFilter,
        StandardsReport,
        WorkloadReport
    },
    data() {
        return {
            tab: 'quality',
            filter: null
        }
    },
    computed: {
        searches() {
            return this.$store.getters['getSearches']
        }
    },
    created() {
        this.$store.commit('setTitle', this.$t('Reports'))
    },
    methods: {
        applyFilter(filter) {
            this.filter = { ...filter }
        }
    }
}
</script>

<template>
    <PageWrapper>
        <NoSearches v-if="searches.length === 0" />
        <template v-else>
            <ReportFilter @apply="applyFilter" />

            <VCard class="mt-4">
                <VTabs
                    v-model="tab"
                    color="yellow-darken-2"
                    density="compact"
                    show-arrows>
                    <VTab
                        value="quality"
                        :text="$t('Quality report')"
                        prepend-icon="mdi-star-circle-outline" />
                    <VTab
                        value="standards"
                        :text="$t('Standards report')"
                        prepend-icon="mdi-clipboard-check-outline" />
                    <VTab
                        value="workload"
                        :text="$t('Workload report')"
                        prepend-icon="mdi-phone-log-outline" />
                    <VTab
                        value="lost"
                        :text="$t('Lost report')"
                        prepend-icon="mdi-phone-missed" />
                    <VTab
                        value="coverage"
                        :text="$t('Coverage report')"
                        prepend-icon="mdi-database-check-outline" />
                </VTabs>

                <VWindow v-model="tab" class="pa-4">
                    <VWindowItem value="quality">
                        <QualityReport
                            v-if="filter && tab === 'quality'"
                            :filter="filter" />
                    </VWindowItem>
                    <VWindowItem value="standards">
                        <StandardsReport
                            v-if="filter && tab === 'standards'"
                            :filter="filter" />
                    </VWindowItem>
                    <VWindowItem value="workload">
                        <WorkloadReport
                            v-if="filter && tab === 'workload'"
                            :filter="filter" />
                    </VWindowItem>
                    <VWindowItem value="lost">
                        <LostReport
                            v-if="filter && tab === 'lost'"
                            :filter="filter" />
                    </VWindowItem>
                    <VWindowItem value="coverage">
                        <CoverageReport
                            v-if="filter && tab === 'coverage'"
                            :filter="filter" />
                    </VWindowItem>
                </VWindow>
            </VCard>
        </template>
    </PageWrapper>
</template>

<style scoped>

</style>
