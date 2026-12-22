<script>
import axios from 'axios'
import draggable from 'vuedraggable'
import NoSearches from '../chunks/NoSearches.vue'
import ModalDialog from '../chunks/ModalDialog.vue'
import ConfirmationDialog from '../chunks/ConfirmationDialog.vue'
import PageWrapper from '../chunks/PageWrapper.vue'
import AnalyticsWidget from '../chunks/AnalyticsWidget.vue'
import AnalyticsWidgetDialog from '../chunks/AnalyticsWidgetDialog.vue'
import { createErrorNotification, createSuccessNotification } from '@/helpers/notificationHelper.js'

const AUTO_REFRESH_KEY = 'analytics.autoRefresh'

export default {
    name: 'AnalyticsPage',
    components: {
        AnalyticsWidget,
        AnalyticsWidgetDialog,
        ConfirmationDialog,
        draggable,
        ModalDialog,
        NoSearches,
        PageWrapper
    },
    data() {
        return {
            dashboards: [],
            activeDashboardId: null,
            catalog: [],
            widgetStates: {},
            lastUpdated: null,
            refreshing: false,
            controller: null,
            autoRefresh: 60,
            timer: null,
            dashboardDialog: {
                open: false,
                model: { id: null, name: '', is_default: false, order: 0 }
            },
            widgetDialog: {
                open: false,
                key: 0,
                widget: null
            }
        }
    },
    computed: {
        searches() {
            return this.$store.getters['getSearches']
        },
        activeDashboard() {
            return this.dashboards.find(item => item.id === this.activeDashboardId) || null
        },
        widgets: {
            get() {
                return this.activeDashboard?.widgets || []
            },
            set(value) {
                if (this.activeDashboard) {
                    this.activeDashboard.widgets = value
                }
            }
        },
        widgetTypeMeta() {
            const result = {}
            for (const group of this.catalog) {
                for (const type of group.types || []) {
                    result[type.key] = { ...type, icon: group.icon, group_title_key: group.title_key }
                }
            }
            return result
        },
        autoRefreshItems() {
            return [
                { title: this.$t('Off'), value: 0 },
                { title: this.$t('Every 30 seconds'), value: 30 },
                { title: this.$t('Every minute'), value: 60 },
                { title: this.$t('Every 5 minutes'), value: 300 },
                { title: this.$t('Every 15 minutes'), value: 900 }
            ]
        }
    },
    watch: {
        autoRefresh(value) {
            window.localStorage.setItem(AUTO_REFRESH_KEY, String(value))
            this.startTimer()
        },
        activeDashboardId(value, previous) {
            if (value !== previous) {
                this.widgetStates = {}
                this.lastUpdated = null
                this.refreshAll()
            }
        }
    },
    async created() {
        this.$store.commit('setTitle', this.$t('Analytics'))
        const stored = Number(window.localStorage.getItem(AUTO_REFRESH_KEY))
        if ([ 0, 30, 60, 300, 900 ].includes(stored)) {
            this.autoRefresh = stored
        }
        document.addEventListener('visibilitychange', this.onVisibilityChange)
        await Promise.all([ this.loadCatalog(), this.loadDashboards() ])
        this.startTimer()
    },
    beforeUnmount() {
        document.removeEventListener('visibilitychange', this.onVisibilityChange)
        this.stopTimer()
        this.controller?.abort()
    },
    methods: {
        async loadCatalog() {
            try {
                const response = await axios.get('/admin/analytics/catalog')
                this.catalog = response.data.groups || []
            } catch {
                this.catalog = []
            }
        },
        async loadDashboards(shouldRefresh = false) {
            try {
                const response = await axios.get('/admin/analytics/dashboards')
                this.dashboards = response.data || []
            } catch {
                this.dashboards = []
            }
            const exists = this.dashboards.some(item => item.id === this.activeDashboardId)
            if (!exists) {
                const preferred = this.dashboards.find(item => item.is_default) || this.dashboards[0]
                const previous = this.activeDashboardId
                this.activeDashboardId = preferred?.id || null
                if (this.activeDashboardId === previous && shouldRefresh) {
                    await this.refreshAll()
                }
            } else if (shouldRefresh) {
                await this.refreshAll()
            }
        },
        startTimer() {
            this.stopTimer()
            if (!this.autoRefresh) {
                return
            }
            this.timer = window.setInterval(() => {
                if (!document.hidden) {
                    this.refreshAll()
                }
            }, this.autoRefresh * 1000)
        },
        stopTimer() {
            if (this.timer !== null) {
                window.clearInterval(this.timer)
                this.timer = null
            }
        },
        onVisibilityChange() {
            if (!document.hidden && this.autoRefresh && this.activeDashboardId) {
                this.refreshAll()
            }
        },
        async refreshAll() {
            if (!this.activeDashboardId) {
                return
            }
            this.controller?.abort()
            const controller = new AbortController()
            this.controller = controller
            this.refreshing = true
            const widgets = this.activeDashboard?.widgets || []
            const pending = { ...this.widgetStates }
            for (const widget of widgets) {
                pending[widget.id] = {
                    ...(pending[widget.id] || {}),
                    loading: true,
                    error: null
                }
            }
            this.widgetStates = pending
            try {
                const response = await axios.post(
                    '/admin/analytics/render',
                    { dashboard_id: this.activeDashboardId },
                    { signal: controller.signal }
                )
                const states = {}
                for (const item of response.data.widgets || []) {
                    states[item.id] = {
                        loading: false,
                        error: item.error || null,
                        data: item.error ? null : {
                            chart: item.chart,
                            data: item.data,
                            meta: item.meta
                        }
                    }
                }
                this.widgetStates = states
                this.lastUpdated = response.data.generated_at || null
            } catch (error) {
                if (error?.code === 'ERR_CANCELED' || error?.name === 'CanceledError') {
                    return
                }
                const pending = { ...this.widgetStates }
                for (const widget of widgets) {
                    pending[widget.id] = {
                        ...(pending[widget.id] || {}),
                        loading: false,
                        error: this.$t('Failed to load analytics data')
                    }
                }
                this.widgetStates = pending
            } finally {
                if (this.controller === controller) {
                    this.refreshing = false
                }
            }
        },
        openDashboardDialog(dashboard = null) {
            this.dashboardDialog = {
                open: true,
                model: dashboard
                    ? {
                        id: dashboard.id,
                        name: dashboard.name,
                        is_default: dashboard.is_default,
                        order: dashboard.order
                    }
                    : {
                        id: null,
                        name: '',
                        is_default: this.dashboards.length === 0,
                        order: this.dashboards.length
                    }
            }
        },
        async saveDashboard() {
            const model = this.dashboardDialog.model
            if (!model.name?.trim()) {
                this.$store.commit(
                    'addNotification',
                    createErrorNotification(this.$t('Specify dashboard name'))
                )
                return
            }
            try {
                if (model.id) {
                    await axios.put(`/admin/analytics/dashboards/${model.id}`, model)
                } else {
                    const response = await axios.post('/admin/analytics/dashboards', model)
                    this.activeDashboardId = response.data.id
                }
                this.$store.commit(
                    'addNotification',
                    createSuccessNotification(this.$t('Dashboard saved'))
                )
                this.dashboardDialog.open = false
                await this.loadDashboards(true)
            } catch (error) {
                this.$store.commit(
                    'addNotification',
                    createErrorNotification(
                        error?.response?.data?.message || this.$t('Failed to save dashboard')
                    )
                )
            }
        },
        async deleteDashboard(dashboard) {
            const ok = await this.$refs.confirm.show({
                title: this.$t('Delete dashboard'),
                message: this.$t('Analytics dashboard and widgets will be deleted'),
                okText: this.$t('Delete'),
                okIcon: 'mdi-trash-can',
                okColor: 'error'
            })
            if (!ok) {
                return
            }
            try {
                await axios.delete(`/admin/analytics/dashboards/${dashboard.id}`)
                if (this.activeDashboardId === dashboard.id) {
                    this.activeDashboardId = null
                }
                await this.loadDashboards(true)
            } catch (error) {
                this.$store.commit(
                    'addNotification',
                    createErrorNotification(
                        error?.response?.data?.message || this.$t('Failed to delete dashboard')
                    )
                )
            }
        },
        openWidgetDialog(widget = null) {
            this.widgetDialog = {
                open: true,
                key: this.widgetDialog.key + 1,
                widget: widget ? { ...widget } : null
            }
        },
        async onWidgetSaved() {
            await this.loadDashboards(true)
        },
        async onWidgetResize(widget, size) {
            const previous = { cols: widget.cols, rows: widget.rows }
            widget.cols = size.cols
            widget.rows = size.rows
            try {
                await axios.put(`/admin/analytics/widgets/${widget.id}`, {
                    cols: size.cols,
                    rows: size.rows
                })
            } catch (error) {
                Object.assign(widget, previous)
                this.$store.commit(
                    'addNotification',
                    createErrorNotification(
                        error?.response?.data?.message || this.$t('Failed to save widget')
                    )
                )
            }
        },
        async onWidgetDragEnd(event) {
            if (!event || event.oldIndex === event.newIndex) {
                return
            }
            const dashboard = this.activeDashboard
            if (!dashboard) {
                return
            }
            dashboard.widgets.forEach((widget, index) => {
                widget.order = index
            })
            try {
                await axios.put(`/admin/analytics/dashboards/${dashboard.id}/layout`, {
                    widgets: dashboard.widgets.map((widget, index) => ({
                        id: widget.id,
                        order: index
                    }))
                })
            } catch (error) {
                this.$store.commit(
                    'addNotification',
                    createErrorNotification(
                        error?.response?.data?.message || this.$t('Failed to save widget order')
                    )
                )
                await this.loadDashboards(false)
            }
        },
        async deleteWidget(widget) {
            const ok = await this.$refs.confirm.show({
                title: this.$t('Delete widget'),
                message: this.$t('Widget will be deleted'),
                okText: this.$t('Delete'),
                okIcon: 'mdi-trash-can',
                okColor: 'error'
            })
            if (!ok) {
                return
            }
            try {
                await axios.delete(`/admin/analytics/widgets/${widget.id}`)
                const states = { ...this.widgetStates }
                delete states[widget.id]
                this.widgetStates = states
                await this.loadDashboards(true)
            } catch (error) {
                this.$store.commit(
                    'addNotification',
                    createErrorNotification(
                        error?.response?.data?.message || this.$t('Failed to delete widget')
                    )
                )
            }
        }
    }
}
</script>

<template>
    <PageWrapper>
        <NoSearches v-if="searches.length === 0" />
        <template v-else>
            <VCard class="mb-4">
                <VCardTitle class="d-flex align-center flex-wrap ga-2">
                    <span>{{ $t('Analytics') }}</span>
                    <VSpacer />
                    <VBtn
                        prepend-icon="mdi-plus"
                        variant="tonal"
                        :text="$t('Add dashboard')"
                        @click="openDashboardDialog()" />
                </VCardTitle>
                <VCardText>
                    <VEmptyState
                        v-if="dashboards.length === 0"
                        :title="$t('No analytics dashboards')"
                        :text="$t('Create an analytics dashboard to place widgets on it')">
                        <template #actions>
                            <VBtn
                                size="large"
                                prepend-icon="mdi-plus"
                                :text="$t('Create dashboard')"
                                @click="openDashboardDialog()" />
                        </template>
                        <template #media>
                            <VIcon
                                :size="140"
                                icon="mdi-chart-timeline-variant"
                                class="opacity-50" />
                        </template>
                    </VEmptyState>
                    <template v-else>
                        <VTabs
                            v-model="activeDashboardId"
                            color="default"
                            density="compact"
                            show-arrows>
                            <VTab
                                v-for="dashboard in dashboards"
                                :key="dashboard.id"
                                :value="dashboard.id"
                                :text="dashboard.name" />
                        </VTabs>
                        <div class="d-flex flex-wrap align-center ga-2 mt-4">
                            <VBtn
                                v-if="activeDashboard"
                                prepend-icon="mdi-plus"
                                :text="$t('Add widget')"
                                @click="openWidgetDialog()" />
                            <VSpacer />
                            <span
                                v-if="lastUpdated"
                                class="text-caption text-medium-emphasis">
                                {{ $t('Updated at') }} {{ lastUpdated }}
                            </span>
                            <VSelect
                                v-model="autoRefresh"
                                :items="autoRefreshItems"
                                :label="$t('Auto refresh')"
                                style="max-width: 190px" />
                            <VBtn
                                icon="mdi-refresh"
                                variant="tonal"
                                color="default"
                                :loading="refreshing"
                                @click="refreshAll()" />
                            <template v-if="activeDashboard">
                                <VBtn
                                    icon="mdi-pencil"
                                    variant="tonal"
                                    color="default"
                                    @click="openDashboardDialog(activeDashboard)" />
                                <VBtn
                                    icon="mdi-trash-can"
                                    variant="tonal"
                                    color="error"
                                    @click="deleteDashboard(activeDashboard)" />
                            </template>
                        </div>
                    </template>
                </VCardText>
            </VCard>

            <template v-if="activeDashboard">
                <VRow v-if="activeDashboard.widgets.length === 0">
                    <VCol cols="12">
                        <VEmptyState
                            :title="$t('Dashboard has no widgets')"
                            :text="$t('Add a widget to build a chart from a search model')">
                            <template #actions>
                                <VBtn
                                    size="large"
                                    prepend-icon="mdi-plus"
                                    :text="$t('Add widget')"
                                    @click="openWidgetDialog()" />
                            </template>
                            <template #media>
                                <VIcon
                                    :size="140"
                                    icon="mdi-chart-box-plus-outline"
                                    class="opacity-50" />
                            </template>
                        </VEmptyState>
                    </VCol>
                </VRow>
                <draggable
                    v-else
                    v-model="widgets"
                    item-key="id"
                    tag="div"
                    class="analytics-grid"
                    handle=".widget-drag-handle"
                    :animation="180"
                    ghost-class="widget-ghost"
                    chosen-class="widget-chosen"
                    @end="onWidgetDragEnd">
                    <template #item="{ element: widget }">
                        <AnalyticsWidget
                            :key="widget.id"
                            :widget="widget"
                            :state="widgetStates[widget.id]"
                            :type-meta="widgetTypeMeta[widget.widget_type]"
                            @refresh="refreshAll()"
                            @edit="openWidgetDialog(widget)"
                            @delete="deleteWidget(widget)"
                            @resize="onWidgetResize(widget, $event)" />
                    </template>
                </draggable>
            </template>
        </template>

        <ModalDialog
            v-model="dashboardDialog.open"
            :title="dashboardDialog.model.id ? $t('Edit dashboard') : $t('Create dashboard')">
            <VTextField
                v-model="dashboardDialog.model.name"
                :label="$t('Name')"
                class="mb-3" />
            <VSwitch
                v-model="dashboardDialog.model.is_default"
                :label="$t('By default')" />
            <template #actions>
                <VBtn
                    prepend-icon="mdi-content-save"
                    :text="$t('Save')"
                    @click="saveDashboard" />
            </template>
        </ModalDialog>

        <AnalyticsWidgetDialog
            :key="widgetDialog.key"
            v-model="widgetDialog.open"
            :widget="widgetDialog.widget"
            :dashboard-id="activeDashboardId"
            :searches="searches"
            :catalog="catalog"
            @saved="onWidgetSaved" />
        <ConfirmationDialog ref="confirm" />
    </PageWrapper>
</template>

<style scoped>
.analytics-grid {
    display: grid;
    grid-template-columns: repeat(12, minmax(0, 1fr));
    grid-auto-rows: 40px;
    gap: 12px;
    align-items: stretch;
}

.analytics-grid :deep(.analytics-widget) {
    min-width: 0;
}

.analytics-grid :deep(.widget-ghost) {
    opacity: 0.35;
}

.analytics-grid :deep(.widget-chosen) {
    cursor: grabbing;
}

@media (max-width: 960px) {
    .analytics-grid :deep(.analytics-widget) {
        grid-column: 1 / -1 !important;
    }
}
</style>
