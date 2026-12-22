<script>
import SearchModelSelect from './SearchModelSelect.vue'
import { VDateInput } from 'vuetify/components'
import moment from 'moment'
import { SearchType } from '../../js/helpers/SearchTypes.js'
import FinishReasonSelect from './FinishReasonSelect.vue'
import ModalDialog from './ModalDialog.vue'
import DashboardSelect from './DashboardSelect.vue'
import { createErrorNotification, createSuccessNotification } from '@/helpers/notificationHelper.js'
import SpeechDictionaries from './SpeechDictionaries.vue'


export default {
    name: 'CallsFilter',
    components: {
        SpeechDictionaries,
        DashboardSelect,
        ModalDialog,
        FinishReasonSelect,
        SearchModelSelect,
        VDateInput
    },
    props: {
        mode: {
            type: String,
            default: SearchType.Chart
        }
    },
    emits: [ 'update-filter', 'on-apply-filter', 'on-screenshot-click', 'on-refresh-filter', 'on-contacts-updated' ],
    data() {
        return {
            search: {
                name: null,
                dashboard: null,
                options: {
                    cols: 12
                },
                order: 0
            },
            contact: null,
            contacts: [],
            tags: [],
            showDashBoards: false,
            save: false,
            record: 2, // 2-all, 1-only record,0-no record
            chartType: 'line',
            type: 'call_status',
            employees: [],
            employeesIds: [],
            duration: [ 0, 100 ],
            opened: false,
            format: 'DD.MM.YYYY',
            range: [
                moment().subtract(2, 'days').toDate(),
                moment().toDate()
            ],
            interval: 60,
            direction: null,
            status: null,
            is_internal: null,
            reason: [],
            operation: [],
            stacked: false,
            comment: null,
            directions: [
                {
                    value: 'in',
                    title: this.$t('Incoming')
                },
                {
                    value: 'out',
                    title: this.$t('Outgoing')
                }
            ],
            statuses: [
                {
                    value: 'received',
                    title: this.$t('Received')
                },
                {
                    value: 'lost',
                    title: this.$t('Lost')
                }
            ],
            statType: [
                {
                    value: 'call_status',
                    title: this.$t('By status')
                },
                {
                    value: 'finish_reason',
                    title: this.$t('By reason')
                },
                {
                    value: 'last_scenario_operation_id',
                    title: this.$t('By button')
                },
                {
                    value: 'employee_id',
                    title: this.$t('By employee')
                }
            ]
        }
    },
    computed: {
        objectToSave() {
            return {
                ...this.filter,
                ...{
                    range: [ null, null ]
                }
            }
        },
        activeSearch() {
            return this.$store.getters['getActiveSearch']
        },
        filter() {
            return {
                mode: this.mode,
                active_search_id: this.activeSearch?.id,
                range: [
                    this.range !== null ? moment(this.range[0]).format(this.format) : null,
                    this.range !== null ? moment(this.range[this.range.length - 1]).format(this.format) : null
                ],
                contacts: this.contacts,
                tags: this.tags,
                record: this.record,
                reason: this.reason,
                operation: this.operation,
                interval: this.interval,
                direction: this.direction,
                status: this.status,
                is_internal: this.is_internal,
                employees_ids: this.employeesIds,
                duration: this.duration,
                type: this.type,
                chartType: this.chartType,
                stacked: this.stacked,
                comment: this.comment
            }
        }
    },
    watch: {
        activeSearch() {
            if (this.activeSearch !== null) {
                this.applySearchDefaults()
                this.$emit('update-filter', this.filter)
            }
        }
    },
    created() {
        if (this.mode === 'paginate') {
            this.range[0] = moment().subtract(10, 'days').toDate()
        }
    },
    mounted() {
        if (this.activeSearch !== null) {
            this.applySearchDefaults()
            this.$emit('update-filter', this.filter)
            this.$emit('on-apply-filter', this.filter)
        }
    },
    methods: {
        applySearchDefaults() {
            const search = this.activeSearch
            if (!search) return
            this.direction = search.direction ?? null
            this.status = search.call_status ?? null
            this.is_internal = search.is_internal ?? null
            if (Array.isArray(search.employees) && search.employees.length) {
                this.employeesIds = [ ...search.employees ]
            }
            if (search.only_recorded) {
                this.record = 1
            }
        },
        async download() {
            await this.$store.dispatch('downloadStat', this.filter)
        },
        onUpdateEmployees(e) {
            this.employeesIds = e
            this.employees = this.employees.filter(employee => {
                return this.employeesIds.indexOf(employee.id) > -1
            })
            this.$emit('update-filter', this.filter)
        },
        openDashboards() {
            this.showDashBoards = true
        },
        addContactToSearch(e) {
            if (this.contacts.indexOf(e) === -1) {
                this.contacts.push(e)
                this.$nextTick(() => {
                    this.contact = null
                    this.$emit('on-contacts-updated', this.contacts)
                })
            }
        },
        deleteContactFromSearch(e) {
            this.contacts = this.contacts.filter(c => c !== e)
            this.$emit('on-contacts-updated', this.contacts)
        },
        onSearchUpdated(e) {
            this.active_search_id = e.id
            this.$emit('on-apply-filter', this.filter)
        },
        takeScreenshot() {
            this.$emit('on-screenshot-click')
        },
        saveSearch() {
            this.save = true
        },
        async saveSearchToFavourites() {
            const data = {
                ...this.search,
                ...{
                    filter: this.objectToSave
                }
            }
            if (await this.$store.dispatch('addPanel', data)) {
                this.save = false
                this.$store.commit('addNotification', createSuccessNotification(this.$t('Saved successfully')))
            } else {
                this.$store.commit('addNotification', createErrorNotification(this.$t('Error')))
            }
        }
    }
}
</script>

<template>
    <VSheet color="transparent" class="d-flex align-center justify-center">
        <SearchModelSelect @on-search-updated="onSearchUpdated" />
        <VBtn
            size="small"
            density="comfortable"
            class="mx-2"
            variant="text"
            color="default"
            icon="mdi-reload"
            @click="$emit('on-refresh-filter', filter)" />
        <VBtn
            variant="text"
            color="default"
            size="small"
            density="comfortable"
            icon="mdi-filter"
            @click="opened = true" />
        <VBtnToggle
            v-if="mode === 'chart'"
            v-model="chartType"
            variant="outlined"
            rounded="md"
            density="compact"
            class="mx-2"
            @update:model-value="$emit('update-filter', filter); $emit('on-apply-filter', filter)">
            <VBtn
                size="small"
                density="comfortable"
                value="line"
                icon="mdi-chart-line"
                @click="stacked = false;$emit('update-filter', filter);" />
            <VBtn
                size="small"
                density="comfortable"
                value="bar"
                icon="mdi-chart-bar" />
            <VBtn
                size="small"
                density="comfortable"
                value="scatter"
                icon="mdi-dots-grid" />
        </VBtnToggle>
        <VBtn
            v-if="mode === 'chart' && chartType !== 'line'"
            :variant="stacked ? 'elevated' : 'text'"
            density="comfortable"
            class="ml-4"
            rounded="pill"
            :active="stacked"
            icon="mdi-chart-bar-stacked"
            @click="stacked = !stacked; $emit('update-filter', filter); $emit('on-apply-filter', filter)" />
        <VBtn
            v-if="mode==='chart'"
            size="small"
            variant="text"
            color="default"
            density="comfortable"
            class="ml-4"
            icon="mdi-camera"
            @click.stop="takeScreenshot" />
        <!--        <VBtn-->
        <!--            size="small"-->
        <!--            class="ml-4"-->
        <!--            variant="text"-->
        <!--            color="default"-->
        <!--            density="comfortable"-->
        <!--            icon="mdi-content-save"-->
        <!--            @click="saveSearch" />-->
        <VBtn
            v-if="mode==='paginate'"
            class="ml-4"
            variant="text"
            color="default"
            density="comfortable"
            icon="mdi-download"
            target="_blank"
            @click="download" />

        <VBottomSheet v-model="opened">
            <VCard rounded="0">
                <template #text>
                    <VContainer>
                        <VRow>
                            <VCol
                                v-if="mode === 'chart'"
                                cols="12"
                                md="12">
                                <VSelect
                                    v-model="type"
                                    :items="statType"
                                    @update:model-value="$emit('update-filter', filter)" />
                            </VCol>
                            <VCol
                                v-if="mode === 'chart'"
                                cols="12"
                                md="6">
                                <VBtnToggle
                                    v-model="interval"
                                    class="w-100"
                                    density="compact">
                                    <VBtn
                                        :value="5"
                                        text="5M" />
                                    <VBtn
                                        :value="15"
                                        text="15M" />
                                    <VBtn
                                        :value="30"
                                        text="30M" />
                                    <VBtn
                                        :value="60"
                                        text="1H" />
                                    <VBtn
                                        :value="60*24"
                                        text="1D" />
                                </VBtnToggle>
                            </VCol>
                            <VCol
                                cols="12"
                                md="6">
                                <VDateInput
                                    v-model="range"
                                    density="compact"
                                    :placeholder="$t('dd.mm.YYYY')"
                                    prepend-icon=""
                                    prepend-inner-icon="mdi-calendar"
                                    variant="outlined"
                                    :label="$t('Choose date')"
                                    multiple="range"
                                    clearable
                                    @update:model-value="$emit('update-filter', filter)" />
                            </VCol>
                            <VCol
                                cols="12"
                                md="6">
                                <VSelect
                                    v-model="direction"
                                    clearable
                                    :items="directions"
                                    :label="$t('Direction')"
                                    @update:model-value="$emit('update-filter', filter)" />
                            </VCol>
                            <VCol
                                cols="12"
                                md="6">
                                <VSelect
                                    v-model="is_internal"
                                    clearable
                                    :items="[
                                        { title: $t('All'), value: null },
                                        { title: $t('External'), value: false },
                                        { title: $t('Internal'), value: true }
                                    ]"
                                    item-title="title"
                                    item-value="value"
                                    :label="$t('Is internal')"
                                    @update:model-value="$emit('update-filter', filter)" />
                            </VCol>
                            <VCol
                                cols="12"
                                md="6">
                                <VSelect
                                    v-model="status"
                                    clearable
                                    :items="statuses"
                                    :label="$t('Status')"
                                    @update:model-value="$emit('update-filter', filter)" />
                            </VCol>
                            <VCol
                                cols="12"
                                md="6">
                                <FinishReasonSelect
                                    v-model="reason"
                                    @update:model-value="$emit('update-filter', filter)" />
                            </VCol>
                            <VCol
                                cols="12"
                                md="6">
                                <VSelect
                                    v-model="operation"
                                    multiple
                                    clearable
                                    :items="activeSearch.selectedOperations"
                                    item-title="name"
                                    item-value="id"
                                    :label="$t('Scenario operation')"
                                    @update:model-value="$emit('update-filter', filter)" />
                            </VCol>
                            <VCol
                                cols="12"
                                md="6">
                                <VAutocomplete
                                    v-model="employeesIds"
                                    :label="$t('Employees')"
                                    chips
                                    closable-chips
                                    clearable
                                    multiple
                                    :items="activeSearch.selectedEmployees"
                                    item-value="id"
                                    item-title="full_name">
                                    <template #item="{item, props}">
                                        <VListItem
                                            v-if="item.raw.user !== null"
                                            v-bind="props"
                                            lines="three">
                                            <template #title>
                                                {{ item.raw.user.firstname }} {{ item.raw.user.lastname }}
                                            </template>
                                            <template #subtitle>
                                                {{ item.raw.user.department }}<br>
                                                {{ item.raw.user.position }}<br>
                                                {{ item.raw.user.email }}
                                            </template>
                                            <template #append>
                                                <VBtn
                                                    density="comfortable"
                                                    readonly
                                                    color="default"
                                                    variant="tonal"
                                                    rounded="pill"
                                                    :text="item.raw.extension_number"
                                                    prepend-icon="mdi-phone" />
                                            </template>
                                        </VListItem>
                                        <VListItem
                                            v-else
                                            v-bind="props">
                                            <template #title>
                                                {{ item.raw.full_name }}
                                            </template>
                                            <template #append>
                                                <VBtn
                                                    density="comfortable"
                                                    readonly
                                                    color="default"
                                                    variant="tonal"
                                                    rounded="pill"
                                                    :text="item.raw.extension_number"
                                                    prepend-icon="mdi-phone" />
                                            </template>
                                        </VListItem>
                                    </template>
                                </VAutocomplete>
                                <!--                                <EmployeeSelect-->
                                <!--                                    v-model="employees"-->
                                <!--                                    @on-selected-ids-changed="onUpdateEmployees" />-->
                            </VCol>
                            <VCol
                                cols="12"
                                md="6">
                                <SpeechDictionaries v-model="tags" />
                            </VCol>
                            <VCol
                                cols="12"
                                md="6">
                                <VTextField
                                    v-model.number="contact"
                                    :label="$t('Contact phone number')">
                                    <template #append-inner>
                                        <VBtn
                                            density="comfortable"
                                            color="default"
                                            variant="plain"
                                            icon="mdi-account-plus"
                                            @click="addContactToSearch(contact)" />
                                    </template>
                                </VTextField>
                                <VChip
                                    v-for="c in contacts"
                                    :key="c"
                                    size="small"
                                    class="mt-2 mr-2"
                                    :text="c"
                                    closable
                                    @click:close="deleteContactFromSearch(c)" />
                            </VCol>
                            <VCol
                                cols="12"
                                md="6">
                                <VRangeSlider
                                    v-model="duration"
                                    :thumb-label="true"
                                    strict
                                    hide-details
                                    step="1"
                                    :min="0"
                                    :max="500"
                                    :label="$t('Duration')"
                                    @update:model-value="$emit('update-filter', filter)">
                                    <template #prepend>
                                        <VBtn
                                            color="default"
                                            variant="text"
                                            readonly
                                            icon
                                            :text="duration[0]" />
                                    </template>
                                    <template #append>
                                        <VBtn
                                            color="default"
                                            variant="text"
                                            readonly
                                            icon
                                            :text="duration[1]" />
                                    </template>
                                </VRangeSlider>
                            </VCol>
                            <VCol
                                cols="12"
                                md="6">
                                <VBtnToggle
                                    v-model="record"
                                    variant="outlined"
                                    density="comfortable"
                                    rounded="pill"
                                    @update:model-value="$emit('update-filter', filter)">
                                    <VBtn
                                        :value="2"
                                        :text="$t('All')" />
                                    <VBtn
                                        :value="1"
                                        :text="$t('With record')" />
                                    <VBtn
                                        :value="0"
                                        :text="$t('Without record')" />
                                </VBtnToggle>
                            </VCol>
                        </VRow>
                        <VRow>
                            <VCol
                                cols="12"
                                md="6">
                                <VTextField
                                    v-model="comment"
                                    clearable
                                    :label="$t('Comment')" />
                            </VCol>
                        </VRow>
                    </VContainer>
                </template>
                <template #actions>
                    <VBtn
                        size="x-large"
                        variant="flat"
                        color="yellow-darken-2"
                        :text="$t('Apply filter')"
                        prepend-icon="mdi-magnify"
                        block
                        @click="$emit('on-apply-filter', filter)" />
                </template>
            </VCard>
        </VBottomSheet>
        <ModalDialog
            v-model="save"
            :title="$t('Save search')">
            <VAlert
                icon="mdi-information"
                color="info"
                variant="tonal">
                {{
                    $t('In order to reuse and quickly access the search parameters, the date information will be deleted')
                }}
            </VAlert>
            <VTextField
                v-model="search.name"
                class="mt-4"
                :label="$t('Name')" />
            <DashboardSelect
                v-model="search.dashboard"
                class="mt-4" />
            <template #actions>
                <VBtn
                    :disabled="search.dashboard === null || search.dashboard === undefined"
                    prepend-icon="mdi-content-save"
                    :text="$t('Save')"
                    @click="saveSearchToFavourites" />
            </template>
        </ModalDialog>
    </VSheet>
</template>

<style scoped>

</style>
