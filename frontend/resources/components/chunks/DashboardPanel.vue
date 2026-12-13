<script>
import ChartItem from './ChartItem.vue'
import CallsTable from './CallsTable.vue'
import SimpleBar from 'simplebar-vue'
import ModalDialog from './ModalDialog.vue'
import ConfirmationDialog from './ConfirmationDialog.vue'
import SearchPageItem from './SearchPageItem.vue'
import SearchItemChips from './SearchItemChips.vue'

export default {
    name: 'DashboardPanel',
    components: { SearchItemChips, SearchPageItem, ConfirmationDialog, ModalDialog, CallsTable, ChartItem, SimpleBar },
    props: {
        panel: {
            type: Object,
            required: true
        }
    },
    emits: [ 'on-panel-updated', 'on-panel-delete' ],
    data() {
        return {
            edit: false,
            calls: [],
            page: 1,
            fullscreen: false,
            autoHeight: false,
            handler: null,
            loading: false,
            model: {},
            details: false
        }
    },
    computed: {
        offset() {
            return this.mode === 'paginate' ? 120 : 50
        },
        name() {
            return this.panel.name !== null ? this.panel.name : this.$t('No name')
        },
        options() {
            return this.panel.options
        },
        filter() {
            return this.panel.filter
        },
        height() {
            return this.options?.height !== null && this.options?.height !== undefined ? this.options.height : 500
        },
        mode() {
            return this.filter.mode
        }
    },
    watch: {
        model: {
            deep: true,
            handler() {
                this.$refs.chart?.resize()
            }
        },
        fullscreen() {
            this.$nextTick(() => {
                console.log(this.fullscreen)
                if (this.fullscreen) {

                    this.$refs.fullscreen.$el.style.height = `${window.innerHeight - 110}px`

                } else {
                    this.$refs.fullscreen.$el.style.height = `${this.height}px`
                    // this.$refs.dynamic.$el.style.height = `${this.height}px`
                    //console.log(this.$refs.dynamic.$el)
                }
            })
        }
    },
    created() {
        this.model = Object.create({})
        Object.assign(this.model, this.panel)
    },
    async mounted() {
        await this.updateChart()
    },
    unmounted() {
    },
    methods: {
        async updateChart() {
            this.loading = true
            if (this.mode === 'chart') {
                // await this.$refs.chart.refresh().finally(() => {
                //     this.loading = false
                // })
            } else {
                await this.loadCalls()
            }
            this.loading = false
        },
        toggleFullscreen() {
            this.fullscreen = !this.fullscreen
        },
        async loadCalls() {
            this.calls = await this.$store.dispatch('loadCalls', {
                ...this.filter,
                ...{
                    page: this.page
                }
            })
        },
        openModal() {
            this.edit = true
        },
        async savePanel() {
            await this.$store.dispatch('updatePanel', this.model)
            this.$emit('on-panel-updated', this.panel)
            await this.$store.dispatch('getDashboards')
            this.edit = false
        },
        async deletePanel() {
            const ok = await this.$refs.conf.show({
                title: this.$t('Delete dashboard panel'),
                message: this.$t('Panel will be deleted'),
                okText: this.$t('Delete'),
                okIcon: 'mdi-trash-can',
                okColor: 'error'
            })
            if (ok) {
                await this.$store.dispatch('deletePanel', this.model.id)
                this.$emit('on-panel-delete', this.panel)
                await this.$store.dispatch('getDashboards')
            }
        }
    }
}
</script>

<template>
    <VCol
        cols="12"
        :sm="options.cols">
        <Component
            :is="fullscreen ? 'ModalDialog' : 'VSheet'"
            ref="dynamic"
            v-model="fullscreen"
            :fullscreen="fullscreen"
            :title="name">
            <VCard
                ref="fullscreen"
                :min-height="500"
                :loading="loading"
                :hover="!fullscreen"
                :variant="fullscreen ? 'text' : 'elevated'"
                width="100%">
                <template
                    v-if="!fullscreen"
                    #title>
                    {{ panel.search?.name }}
                    <VIcon
                        icon="mdi-chevron-right"
                        :size="16" />
                    {{ name }}
                </template>
                <template #append>
                    <VMenu
                        v-model="details"
                        :close-on-content-click="false">
                        <template #activator="{props}">
                            <VBtn
                                v-bind="props"
                                :icon="details ? 'mdi-chevron-up' : 'mdi-chevron-down'"
                                density="comfortable"
                                variant="plain"
                                color="default" />
                        </template>
                        <SearchItemChips
                            class="pa-6"
                            :show-actions="false"
                            :item="panel.search" />
                    </VMenu>

                    <VBtn
                        icon="mdi-fullscreen"
                        density="comfortable"
                        variant="plain"
                        color="default"
                        @click="toggleFullscreen" />
                    <VBtn
                        icon="mdi-refresh"
                        density="comfortable"
                        variant="plain"
                        color="default"
                        @click="$refs.chart.refresh()" />
                    <VBtn
                        icon="mdi-pencil"
                        density="comfortable"
                        variant="plain"
                        color="default"
                        @click="openModal" />
                    <VBtn
                        icon="mdi-trash-can"
                        density="comfortable"
                        variant="plain"
                        color="error"
                        @click="deletePanel" />
                </template>
                <template #text>
                    <ChartItem
                        v-if="mode === 'chart'"
                        ref="chart"
                        :watch-filter="false"
                        :auto-height="fullscreen"
                        :height="height - offset"
                        :filter="filter" />
                    <VSheet v-else>
                        <SimpleBar
                            ref="simplebar"
                            :style="`height: ${height - offset}px`">
                            <CallsTable :calls="calls.data" />
                        </SimpleBar>
                        <VPagination
                            v-if="calls"
                            v-model="page"
                            color="default"
                            class="mt-4"
                            density="compact"
                            :total-visible="10"
                            :length="calls.last_page"
                            @update:model-value="loadCalls" />
                    </VSheet>
                </template>
            </VCard>
            <ModalDialog
                v-model="edit"
                :title="model.name">
                <VTextField
                    v-model="model.name"
                    :label="$t('Name')"
                    class="mb-4" />
                <VTextField
                    v-model.number="model.order"
                    type="number"
                    min="0"
                    :label="$t('Order')"
                    class="mb-4" />
                <VBtnToggle v-model.number="model.options.cols">
                    <VBtn
                        :value="3"
                        text="25%" />
                    <VBtn
                        :value="6"
                        text="50%" />
                    <VBtn
                        :value="12"
                        text="100%" />
                </VBtnToggle>
                <template #actions>
                    <VBtn
                        :text="$t('Save')"
                        color="default"
                        prepend-icon="mdi-content-save"
                        @click="savePanel" />
                </template>
            </ModalDialog>
            <ConfirmationDialog ref="conf" />
        </Component>
    </VCol>
</template>

<style scoped>

</style>
