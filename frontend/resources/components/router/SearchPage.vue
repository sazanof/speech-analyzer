<script>
import axios from 'axios'
import ModalDialog from '../chunks/ModalDialog.vue'
import PageActions from '../chunks/PageActions.vue'
import EmployeeSelect from '../chunks/EmployeeSelect.vue'
import SearchPageItem from '../chunks/SearchPageItem.vue'
import PageWrapper from '../chunks/PageWrapper.vue'
import { createErrorNotification } from '../../js/helpers/notificationHelper.js'

export default {
    name: 'SearchPage',
    components: {
        PageWrapper,
        SearchPageItem,
        EmployeeSelect,
        PageActions,
        ModalDialog
    },
    data() {
        return {
            opened: false,
            model: {},
            selectedEmployees: [],
            departmentsList: [],
            virtualNumbers: []
        }
    },
    computed: {
        searches() {
            return this.$store.getters['getSearches']
        },
        config() {
            return this.$store.getters['getConfig']
        },
        numbers() {
            return this.config.map(number => ({
                value: number.id,
                title: number.number
            }))
        },
        selectedNumbers() {
            const selected = this.model.numbers || []
            return this.config.filter(number => selected.indexOf(number.id) > -1)
        },
        availableScenarios() {
            return this.selectedNumbers.flatMap(number =>
                number.scenarios.map(sc => ({
                    value: sc.id,
                    title: sc.name
                }))
            )
        },
        availableOperations() {
            return this.selectedNumbers.flatMap(number =>
                number.scenarios.flatMap(sc =>
                    sc.operations.map(op => ({
                        value: op.operation_id,
                        title: op.name
                    }))
                )
            )
        },
        hasId() {
            return this.model.id !== null
        }
    },
    async mounted() {
        this.model = { ...this.empty(), ...{} }
        this.$store.commit('setTitle', this.$t('Search models'))
        try {
            const response = await axios.get('/admin/departments')
            this.departmentsList = response.data || []
        } catch {
            this.departmentsList = []
        }
    },
    methods: {
        openModal() {
            this.opened = true
            this.model = this.empty()
            this.selectedEmployees = []
        },
        empty() {
            return {
                id: null,
                name: null,
                description: null,
                employees: [],
                departments: [],
                numbers: [],
                scenarios: [],
                operations: [],
                options: [],
                direction: null,
                is_internal: null,
                call_status: null,
                only_recorded: false,
                notifications: false
            }
        },
        updateModel(item) {
            this.model = {
                id: item.id,
                name: item.name,
                description: item.description,
                employees: item.employees,
                departments: item.departments,
                numbers: item.numbers,
                scenarios: item.scenarios,
                operations: item.operations,
                options: item.options,
                direction: item.direction,
                is_internal: item.is_internal === null || item.is_internal === undefined
                    ? null
                    : (item.is_internal ? 'internal' : 'external'),
                call_status: item.call_status,
                only_recorded: item.only_recorded,
                notifications: item.notifications
            }
            this.selectedEmployees = item.selectedEmployees
            this.opened = true
        },
        async saveSearch() {
            const method = this.hasId ? 'updateSearch' : 'addSearch'
            const data = { ...this.model }
            data.is_internal = data.is_internal === 'internal'
                ? true
                : (data.is_internal === 'external' ? false : null)
            const ok = await this.$store.dispatch(method, data).catch(e => {
                this.$store.commit('addNotification', createErrorNotification(e.response.data.message))
            })
            if (ok) {
                this.opened = false
            }
        }
    }
}
</script>

<template>
    <PageWrapper>
        <PageActions>
            <VBtn
                prepend-icon="mdi-plus"
                :text="$t('Add')"
                @click="openModal" />
        </PageActions>
        <ModalDialog
            v-model="opened"
            :title="!hasId ? $t('Add new search model') : $t('Edit search model')">
            <VAlert
                color="primary"
                variant="tonal"
                class="mb-4">
                {{ $t('All search filters are optional. Select employees, departments, numbers or a direction.') }}
            </VAlert>

            <div class="text-body-small mb-2 opacity-70">
                {{ $t('Base information') }}
            </div>
            <VDivider class="mb-4" />

            <VTextField
                v-model="model.name"
                class="mb-2"
                :label="$t('Name')" />
            <VTextField
                v-model="model.description"
                class="mb-2"
                :label="$t('Description')" />
            <div class="text-body-small mt-4 mb-2 opacity-70">
                {{ $t('Call information') }}
            </div>
            <VDivider class="mb-4" />
            <VAutocomplete
                v-model="model.numbers"
                autocomplete="off"
                :label="$t('Virtual number')"
                class="mb-2"
                chips
                clearable
                closable-chips
                multiple
                :items="numbers"
                @update:model-value="model.scenarios = [];model.operations = []" />
            <VAutocomplete
                v-if="availableScenarios.length>0"
                v-model="model.scenarios"
                autocomplete="off"
                :label="$t('Scenario')"
                class="mb-2"
                chips
                clearable
                closable-chips
                multiple
                :items="availableScenarios"
                @update:model-value="model.operations = []" />
            <VAutocomplete
                v-if="model.scenarios.length>0"
                v-model="model.operations"
                autocomplete="off"
                :label="$t('Scenario operation')"
                class="mb-2"
                chips
                clearable
                closable-chips
                multiple
                :items="availableOperations" />
            <VAutocomplete
                v-model="model.departments"
                autocomplete="off"
                :label="$t('Departments')"
                class="mb-2"
                chips
                clearable
                closable-chips
                multiple
                :items="departmentsList" />
            <EmployeeSelect
                v-model="selectedEmployees"
                :search-model="true"
                @on-selected-ids-changed="model.employees = $event" />
            <div class="text-body-small mt-4 mb-2 opacity-70">
                {{ $t('Details') }}
            </div>
            <VDivider class="mb-4" />
            <VSelect
                v-model="model.direction"
                class="my-2"
                :label="$t('Direction')"
                clearable
                :items="[
                    { title: $t('All'), value: null },
                    { title: $t('Incoming'), value: 'in' },
                    { title: $t('Outgoing'), value: 'out' }
                ]"
                item-title="title"
                item-value="value" />
            <VSelect
                v-model="model.is_internal"
                class="mb-2"
                :label="$t('Is internal')"
                clearable
                :items="[
                    { title: $t('All'), value: null },
                    { title: $t('External'), value: 'external' },
                    { title: $t('Internal'), value: 'internal' }
                ]"
                item-title="title"
                item-value="value" />
            <VSelect
                v-model="model.call_status"
                class="mb-2"
                :label="$t('Call status')"
                clearable
                :items="[
                    { title: $t('All'), value: null },
                    { title: $t('Lost'), value: 'lost' },
                    { title: $t('Received'), value: 'received' }
                ]"
                item-title="title"
                item-value="value" />
            <VSwitch
                v-model="model.only_recorded"
                :prepend-icon="model.only_recorded ? 'mdi-record' : 'mdi-record-circle-outline'"
                :label="$t('Only recorded')"
                class="mb-2" />
            <VSwitch
                v-model="model.notifications"
                :prepend-icon="model.notifications ? 'mdi-bell' : 'mdi-bell-off'"
                :label="$t('Notifications')" />
            <template #actions>
                <VBtn
                    prepend-icon="mdi-content-save"
                    :text="$t('Save')"
                    @click="saveSearch" />
            </template>
        </ModalDialog>
        <VList>
            <SearchPageItem
                v-for="item in searches"
                :key="item.id"
                :item="item"
                @on-search-edit-click="updateModel" />
        </VList>
    </PageWrapper>
</template>

<style scoped>

</style>
