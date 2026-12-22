<script>
import CallsTable from '../chunks/CallsTable.vue'
import CallsFilter from '../chunks/CallsFilter.vue'
import NoSearches from '../chunks/NoSearches.vue'
import PageWrapper from '../chunks/PageWrapper.vue'

export default {
    name: 'CallsPage',
    components: { NoSearches, CallsFilter, CallsTable, PageWrapper },
    data() {
        return {
            page: 1,
            limit: 25,
            filter: {}
        }
    },
    computed: {
        searches() {
            return this.$store.getters['getSearches']
        },
        noSearches() {
            return this.searches.length < 1
        },
        calls() {
            return this.$store.getters['getCalls']
        },
        activeSearch() {
            return this.$store.getters['getActiveSearch']
        }
    },
    watch: {
        async activeSearch() {
            if (this.activeSearch !== null) {
                //await this.loadCalls()
                this.page = 1
            }
        }
    },
    async created() {
        this.$store.commit('setTitle', this.$t('Calls statistics'))
        //await this.loadCalls()
    },
    methods: {
        async loadCalls() {
            await this.$store.dispatch('loadCalls', {
                ...this.filter,
                ...{
                    page: this.page,
                    limit: this.limit
                }
            })
        },
        async onApplyFilterChart(e) {
            this.page = 1
            if (this.noSearches) return false
            this.filter = e
            await this.loadCalls()
        },
        async onRefreshFilter(e) {
            if (this.noSearches) return false
            this.filter = e
            await this.loadCalls()
        },
        onFilterUpdate(e) {
            this.filter = e
        },
        onContactClick(e) {
            if (this.$refs.filter.contacts.indexOf(e) === -1) {
                this.$refs.filter.addContactToSearch(e)
            } else {
                this.$refs.filter.deleteContactFromSearch(e)
            }
        },
        onContactsUpdated(contacts) {
            if (this.calls && Object.hasOwn(this.calls, 'data')) {
                const calls = this.calls.data.map(c => {
                    c.in_ = contacts.indexOf(c.contact_phone_number) > -1
                    return c
                })
                this.$store.commit('setCalls', {
                    ...this.calls,
                    ...{ data: calls }
                })
                console.log(this.calls)
            }
        }
    }
}
</script>

<template>
    <PageWrapper>
        <NoSearches v-if="noSearches" />
        <template v-else>
            <VSheet
                color="transparent"
                class="d-flex align-center justify-space-between mb-4">
                <!--            <SearchModelSelect class="mb-2" />-->
                <CallsFilter
                    ref="filter"
                    mode="paginate"
                    @on-contacts-updated="onContactsUpdated"
                    @on-refresh-filter="onRefreshFilter"
                    @on-apply-filter="onApplyFilterChart"
                    @update-filter="onFilterUpdate" />
                <VSheet class="pagination" color="transparent">
                    <VPagination
                        v-if="calls"
                        v-model="page"
                        size="small"
                        color="default"
                        class="mt-4"
                        density="compact"
                        :total-visible="10"
                        :length="calls.last_page"
                        @update:model-value="loadCalls" />
                </VSheet>
            </VSheet>
            <VSheet
                v-if="calls"
                class="pb-2">
                <CallsTable
                    :calls="calls.data"
                    @on-contact-click="onContactClick" />
            </VSheet>
            <VSheet class="pagination" color="transparent">
                <VPagination
                    v-if="calls"
                    v-model="page"
                    size="small"
                    color="default"
                    class="mt-4"
                    density="compact"
                    :total-visible="10"
                    :length="calls.last_page"
                    @update:model-value="loadCalls" />
            </VSheet>
        </template>
    </PageWrapper>
</template>

<style scoped lang="scss">
.pagination {
    position: sticky;
    bottom: 0
}
</style>
