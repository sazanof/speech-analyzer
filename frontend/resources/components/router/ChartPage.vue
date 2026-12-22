<script>
import CallsFilter from '../chunks/CallsFilter.vue'
import 'chartjs-adapter-moment'
import ChartItem from '../chunks/ChartItem.vue'
import PageWrapper from '../chunks/PageWrapper.vue'

export default {
    name: 'ChartPage',
    components: {
        PageWrapper,
        ChartItem,
        CallsFilter
    },
    data() {
        return {
            filter: {},
            chart: null,
            chartData: {}
        }
    },
    computed: {
        searches() {
            return this.$store.getters['getSearches']
        },
        noSearches() {
            return this.searches.length === 0
        }
    },
    mounted() {
        this.$store.commit('setTitle', this.$t('Calls visualization'))
    },
    methods: {
        onFilterUpdate(filter) {
            this.filter = filter
        },
        async onApplyFilterChart(e) {
            if (!this.noSearches) {
                this.filter = e
                //await this.$refs.chart.refresh()
            }
        },
        takeScreenshot() {
            this.$refs.chart.takeScreenshot()
        }
    }
}
</script>

<template>
    <PageWrapper>
        <VEmptyState
            v-if="noSearches"
            :title="$t('No search models found')"
            :text="$t('Create at least one search model to analyze statistics')">
            <template #media>
                <VIcon
                    :size="180"
                    icon="mdi-robot-dead-outline"
                    class="opacity-50" />
            </template>
            <template #actions>
                <VBtn
                    :to="{name:'search'}"
                    size="x-large"
                    color="yellow-darken-2"
                    prepend-icon="mdi-plus"
                    :text="$t('Add search model')" />
            </template>
        </VEmptyState>
        <VSheet
            v-else
            color="transparent"
            width="100%">
            <CallsFilter
                mode="chart"
                @on-refresh-filter="$refs.chart?.refresh()"
                @on-screenshot-click="takeScreenshot"
                @on-apply-filter="onApplyFilterChart"
                @update-filter="onFilterUpdate" />
            <ChartItem
                ref="chart"
                :filter="filter" />
        </VSheet>
    </PageWrapper>
</template>

<style scoped>

</style>
