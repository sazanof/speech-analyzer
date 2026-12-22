<script>
import axios from 'axios'
import ModalDialog from './ModalDialog.vue'
import ReportChart from './ReportChart.vue'
import ReportKpi from './ReportKpi.vue'
import { buildAnalyticsOption, formatKpiValue, kpiColor } from '@/helpers/analyticsHelpers.js'
import { createErrorNotification, createSuccessNotification } from '@/helpers/notificationHelper.js'

export default {
    name: 'AnalyticsWidgetDialog',
    components: { ModalDialog, ReportChart, ReportKpi },
    props: {
        modelValue: {
            type: Boolean,
            default: false
        },
        widget: {
            type: Object,
            default: null
        },
        dashboardId: {
            type: Number,
            default: null
        },
        searches: {
            type: Array,
            default: () => []
        },
        catalog: {
            type: Array,
            default: () => []
        }
    },
    emits: [ 'update:model-value', 'saved' ],
    data() {
        return {
            form: this.emptyForm(),
            saving: false,
            previewLoading: false,
            previewResult: null,
            previewError: null
        }
    },
    computed: {
        opened: {
            get() {
                return this.modelValue
            },
            set(value) {
                this.$emit('update:model-value', value)
            }
        },
        groupItems() {
            return this.catalog.map(group => ({
                title: this.translateToken(group.title_key),
                value: group.key
            }))
        },
        selectedGroup() {
            return this.catalog.find(group => group.key === this.form.group) || null
        },
        typeItems() {
            return (this.selectedGroup?.types || []).map(type => ({
                title: this.translateToken(type.title_key),
                value: type.key
            }))
        },
        selectedType() {
            return this.selectedGroup?.types?.find(type => type.key === this.form.widget_type) || null
        },
        typeDescription() {
            return this.selectedType ? this.translateToken(this.selectedType.description_key) : ''
        },
        periodItems() {
            return [
                { title: this.$t('Last hour'), value: 'hour' },
                { title: this.$t('Last 24 hours'), value: 'day' },
                { title: this.$t('Last 7 days'), value: 'week' },
                { title: this.$t('Last X days'), value: 'days' }
            ]
        },
        previewOption() {
            if (!this.previewResult || this.previewResult.chart === 'kpi') {
                return null
            }
            return buildAnalyticsOption(this.previewResult, this.translateToken)
        },
        previewIsKpi() {
            return this.previewResult?.chart === 'kpi'
        },
        canSave() {
            if (!this.form.search_id || !this.form.widget_type || this.saving) {
                return false
            }
            if (this.form.period_preset === 'days') {
                const days = Number(this.form.period_days)
                return Number.isInteger(days) && days >= 1 && days <= 365
            }
            return true
        }
    },
    watch: {
        modelValue(value) {
            if (value) {
                this.initForm()
            }
        },
        'form.group'() {
            const types = this.selectedGroup?.types || []
            if (!types.some(type => type.key === this.form.widget_type)) {
                this.form.widget_type = types[0]?.key || null
            }
            this.clearPreview()
        },
        'form.widget_type'() {
            this.clearPreview()
        },
        'form.period_preset'() {
            this.clearPreview()
        },
        'form.period_days'() {
            this.clearPreview()
        },
        'form.search_id'() {
            this.clearPreview()
        }
    },
    created() {
        if (this.modelValue) {
            this.initForm()
        }
    },
    methods: {
        formatKpiValue,
        kpiColor,
        emptyForm() {
            return {
                id: null,
                search_id: null,
                group: null,
                widget_type: null,
                title: '',
                period_preset: 'day',
                period_days: 30,
                cols: 6,
                order: 0
            }
        },
        initForm() {
            const widget = this.widget
            const catalog = this.catalog || []
            const group = widget
                ? catalog.find(item => item.types.some(type => type.key === widget.widget_type))
                : catalog[0]
            const type = widget
                ? group?.types.find(item => item.key === widget.widget_type)
                : group?.types[0]
            this.form = {
                id: widget?.id || null,
                search_id: widget?.search_id || this.searches[0]?.id || null,
                group: group?.key || null,
                widget_type: type?.key || null,
                title: widget?.title || '',
                period_preset: widget?.period_preset || 'day',
                period_days: widget?.period_days || 30,
                cols: widget?.cols || 6,
                order: widget?.order || 0
            }
            this.clearPreview()
        },
        clearPreview() {
            this.previewResult = null
            this.previewError = null
        },
        translateToken(value) {
            if (value === null || value === undefined) {
                return ''
            }
            const text = String(value)
            return this.$te(text) ? this.$t(text) : text
        },
        payload() {
            const days = Number(this.form.period_days)
            return {
                dashboard_id: this.dashboardId,
                search_id: this.form.search_id,
                widget_type: this.form.widget_type,
                title: this.form.title || null,
                period_preset: this.form.period_preset,
                period_days: this.form.period_preset === 'days' && Number.isInteger(days) ? days : 1,
                cols: this.form.cols,
                order: this.form.order
            }
        },
        async preview() {
            if (!this.form.search_id || !this.form.widget_type) {
                return
            }
            this.previewLoading = true
            this.previewError = null
            try {
                const response = await axios.post('/admin/analytics/preview', this.payload())
                this.previewResult = response.data
            } catch (error) {
                this.previewResult = null
                this.previewError = error?.response?.data?.message || this.$t('Failed to build chart')
            } finally {
                this.previewLoading = false
            }
        },
        async save() {
            if (!this.canSave) {
                return
            }
            this.saving = true
            try {
                const data = this.payload()
                if (this.form.id) {
                    await axios.put(`/admin/analytics/widgets/${this.form.id}`, data)
                } else {
                    await axios.post('/admin/analytics/widgets', data)
                }
                this.$store.commit('addNotification', createSuccessNotification(this.$t('Widget saved')))
                this.$emit('saved')
                this.opened = false
            } catch (error) {
                this.$store.commit(
                    'addNotification',
                    createErrorNotification(
                        error?.response?.data?.message || this.$t('Failed to save widget')
                    )
                )
            } finally {
                this.saving = false
            }
        }
    }
}
</script>

<template>
    <ModalDialog
        v-model="opened"
        :title="form.id ? $t('Edit widget') : $t('Add widget')">
        <VSelect
            v-model="form.search_id"
            :items="searches"
            item-title="name"
            item-value="id"
            :label="$t('Search model')"
            class="mb-3" />
        <VSelect
            v-model="form.group"
            :items="groupItems"
            :label="$t('Chart group')"
            class="mb-3" />
        <VSelect
            v-model="form.widget_type"
            :items="typeItems"
            :label="$t('Chart type')"
            class="mb-3" />
        <VAlert
            v-if="typeDescription"
            type="info"
            variant="tonal"
            density="compact"
            class="mb-3"
            :text="typeDescription" />
        <div class="text-caption text-medium-emphasis mb-1">
            {{ $t('Period') }}
        </div>
        <VBtnToggle
            v-model="form.period_preset"
            density="compact"
            variant="outlined"
            class="mb-3">
            <VBtn
                v-for="item in periodItems"
                :key="item.value"
                :value="item.value"
                :text="item.title" />
        </VBtnToggle>
        <VTextField
            v-if="form.period_preset === 'days'"
            v-model.number="form.period_days"
            type="number"
            min="1"
            max="365"
            :label="$t('Days count')"
            class="mb-3" />
        <VTextField
            v-model="form.title"
            :label="$t('Title')"
            class="mb-3" />
        <div class="text-caption text-medium-emphasis mb-1">
            {{ $t('Width') }}
        </div>
        <VBtnToggle
            v-model.number="form.cols"
            density="compact"
            variant="outlined"
            class="mb-4">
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

        <VSheet
            v-if="previewResult || previewError"
            color="transparent"
            class="mb-4">
            <VAlert
                v-if="previewError"
                type="error"
                variant="tonal"
                density="compact"
                :text="previewError" />
            <template v-else-if="previewIsKpi">
                <VRow dense>
                    <VCol
                        v-for="(item, index) in previewResult.data.items"
                        :key="item.key || index"
                        cols="6"
                        md="4">
                        <ReportKpi
                            :label="$te(item.key) ? $t(item.key) : item.label"
                            :value="formatKpiValue(item)"
                            :color="kpiColor(index)" />
                    </VCol>
                </VRow>
            </template>
            <ReportChart
                v-else-if="previewOption"
                :option="previewOption"
                :height="240" />
        </VSheet>

        <template #actions>
            <VBtn
                variant="tonal"
                color="default"
                prepend-icon="mdi-eye-outline"
                :loading="previewLoading"
                :disabled="!form.search_id || !form.widget_type"
                :text="$t('Preview')"
                @click="preview" />
            <VBtn
                prepend-icon="mdi-content-save"
                :loading="saving"
                :disabled="!canSave"
                :text="$t('Save')"
                @click="save" />
        </template>
    </ModalDialog>
</template>

<style scoped>

</style>
