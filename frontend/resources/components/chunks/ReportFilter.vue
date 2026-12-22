<script>
import moment from 'moment'
import { VDateInput } from 'vuetify/components'
import SearchModelSelect from './SearchModelSelect.vue'

export default {
    name: 'ReportFilter',
    components: {
        SearchModelSelect,
        VDateInput
    },
    emits: [ 'apply' ],
    data() {
        return {
            range: [ moment().subtract(29, 'days').toDate(), moment().toDate() ],
            direction: null,
            status: null,
            is_internal: null,
            employeesIds: [],
            granularity: 'day'
        }
    },
    computed: {
        activeSearch() {
            return this.$store.getters['getActiveSearch']
        },
        employees() {
            return this.activeSearch?.selectedEmployees || []
        },
        directions() {
            return [
                { value: 'in', title: this.$t('Incoming') },
                { value: 'out', title: this.$t('Outgoing') }
            ]
        },
        statuses() {
            return [
                { value: 'received', title: this.$t('Received') },
                { value: 'lost', title: this.$t('Lost') }
            ]
        },
        internalItems() {
            return [
                { title: this.$t('All'), value: null },
                { title: this.$t('External'), value: false },
                { title: this.$t('Internal'), value: true }
            ]
        },
        filter() {
            const first = this.range?.[0]
            const last = this.range?.[this.range.length - 1]
            return {
                active_search_id: this.activeSearch?.id,
                range: [
                    first ? moment(first).format('DD.MM.YYYY') : null,
                    last ? moment(last).format('DD.MM.YYYY') : null
                ],
                direction: this.direction,
                status: this.status,
                is_internal: this.is_internal,
                employees_ids: this.employeesIds,
                granularity: this.granularity
            }
        }
    },
    watch: {
        activeSearch() {
            this.applySearchDefaults()
            this.apply()
        }
    },
    mounted() {
        if (this.activeSearch !== null) {
            this.applySearchDefaults()
            this.apply()
        }
    },
    methods: {
        applySearchDefaults() {
            const search = this.activeSearch
            if (!search) {
                return
            }
            this.direction = search.direction ?? null
            this.status = search.call_status ?? null
            this.is_internal = search.is_internal ?? null
            this.employeesIds = Array.isArray(search.employees)
                ? search.employees.map(value => Number(value)).filter(value => !Number.isNaN(value))
                : []
        },
        setPreset(days) {
            this.range = [ moment().subtract(days - 1, 'days').toDate(), moment().toDate() ]
            this.apply()
        },
        apply() {
            this.$emit('apply', this.filter)
        }
    }
}
</script>

<template>
    <VSheet
        color="transparent"
        class="d-flex flex-wrap align-center ga-2">
        <SearchModelSelect />

        <VBtnToggle
            density="compact"
            variant="outlined"
            rounded="pill">
            <VBtn
                size="small"
                text="7"
                @click="setPreset(7)" />
            <VBtn
                size="small"
                text="30"
                @click="setPreset(30)" />
            <VBtn
                size="small"
                text="90"
                @click="setPreset(90)" />
        </VBtnToggle>

        <VDateInput
            v-model="range"
            density="compact"
            variant="outlined"
            multiple="range"
            clearable
            prepend-inner-icon="mdi-calendar"
            :label="$t('Period')"
            :placeholder="$t('dd.mm.YYYY')"
            class="report-date" />

        <VSelect
            v-model="direction"
            clearable
            density="compact"
            variant="outlined"
            :items="directions"
            :label="$t('Direction')"
            class="report-select" />

        <VSelect
            v-model="status"
            clearable
            density="compact"
            variant="outlined"
            :items="statuses"
            :label="$t('Status')"
            class="report-select" />

        <VSelect
            v-model="is_internal"
            clearable
            density="compact"
            variant="outlined"
            :items="internalItems"
            item-title="title"
            item-value="value"
            :label="$t('Is internal')"
            class="report-select" />

        <VAutocomplete
            v-model="employeesIds"
            chips
            closable-chips
            clearable
            multiple
            density="compact"
            variant="outlined"
            :items="employees"
            item-value="id"
            item-title="full_name"
            :label="$t('Employees')"
            class="report-employees" />

        <VSelect
            v-model="granularity"
            density="compact"
            variant="outlined"
            :items="[
                { title: $t('Day'), value: 'day' },
                { title: $t('Week'), value: 'week' }
            ]"
            :label="$t('Group by')"
            class="report-select" />

        <VBtn
            color="yellow-darken-2"
            variant="flat"
            prepend-icon="mdi-magnify"
            :text="$t('Apply filter')"
            @click="apply" />
    </VSheet>
</template>

<style scoped>
.report-date {
    max-width: 300px;
    min-width: 240px;
}
.report-select {
    max-width: 180px;
    min-width: 150px;
}
.report-employees {
    max-width: 280px;
    min-width: 220px;
}
</style>
