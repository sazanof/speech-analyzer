<script>
import axios from 'axios'
import ModalDialog from '../chunks/ModalDialog.vue'
import PageActions from '../chunks/PageActions.vue'
import EmployeeSelect from '../chunks/EmployeeSelect.vue'
import SearchPageItem from '../chunks/SearchPageItem.vue'
import { createErrorNotification } from '../../js/helpers/notificationHelper.js'

export default {
    name: 'SearchPage',
    components: {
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
            virtualNumbers: [],
            availableScenarios: [],
            availableOperations: []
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
            this.availableScenarios = []
            this.availableOperations = []
            return this.config.map(number => {
                if (this.model.numbers.indexOf(number.id) > -1) {
                    number.scenarios.map(sc => {
                        this.availableScenarios.push({
                            value: sc.id,
                            title: sc.name
                        })
                        sc.operations.map(op => {
                            this.availableOperations.push({
                                value: op.operation_id,
                                title: op.name
                            })
                        })
                    })
                }
                return {
                    value: number.id,
                    title: number.number
                }
            })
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
        } catch (e) {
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
    <VSheet>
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
            <VTextField
                v-model="model.name"
                class="mb-2"
                :label="$t('Name')" />
            <VTextField
                v-model="model.description"
                class="mb-2"
                :label="$t('Description')" />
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
            <VSelect
                v-model="model.direction"
                class="mb-2"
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
    </VSheet>
</template>

<style scoped>

</style>
