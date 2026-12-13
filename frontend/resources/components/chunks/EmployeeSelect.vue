<script>
import debounce from '../../js/helpers/debounce.js'
import SimpleBar from 'simplebar-vue'

export default {
    name: 'EmployeeSelect',
    components: {
        SimpleBar
    },
    props: {
        max: {
            type: Number,
            default: 9999
        },
        filters: {
            type: Object,
            default: {}
        },
        modelValue: {
            type: Object,
            default: null
        },
        searchModel: {
            type: Boolean,
            default: false
        }
    },
    emits: [ 'on-selected-ids-changed', 'update:model-value' ],
    data() {
        return {
            items: [],
            selected: [],
            term: null,
            debounceFn: debounce(this.getEmployees, 500)
        }
    },
    computed: {
        activeSearch() {
            return this.$store.getters['getActiveSearch']
        },
        selectedIds() {
            return this.selected.map(s => {
                return s.id
            })
        }
    },
    async created() {
        this.selected = this.modelValue
        await this.getEmployees()
    },
    methods: {
        async getEmployees() {
            this.items = await this.$store.dispatch('searchEmployees', { ...this.filters, ...{ term: this.term } })
        },
        async updateSearch(term) {
            //if (term.length > 0) {
            this.term = term
            this.debounceFn()
            // }
        },
        onSelect(item) {
            const existing = this.selected.findIndex(s => {
                console.log(s.id, item.id.id)
                return s.id === item.id.id
            })

            if (existing === -1) {
                this.selected.push(item.id)
            } else {
                this.selected = this.selected.filter(s => s.id !== item.id.id)
            }
            this.$emit('update:model-value', this.selected)
            this.$emit('on-selected-ids-changed', this.selectedIds)
        },
        deleteSelected(id) {
            this.selected = this.selected.filter(s => s.id !== id)
            this.$emit('update:model-value', this.selected)
            this.$emit('on-selected-ids-changed', this.selectedIds)
        }
    }
}
</script>

<template>
    <VMenu :close-on-content-click="false">
        <template #activator="{props, isActive}">
            <VTextField
                v-bind="props"
                v-model="term"
                autocomplete="off"
                clearable
                :label="$t('Employees')"
                :append-inner-icon="isActive ? 'mdi-chevron-up':'mdi-chevron-down'"
                @update:model-value="updateSearch" />
        </template>
        <VSheet>
            <SimpleBar style="max-height:300px">
                <VList
                    model-value:selected="selected"
                    selectable
                    select-strategy="leaf"
                    :selected="selected"
                    @click:select="onSelect($event)">
                    <VListItem
                        v-for="item in items"
                        :key="item"
                        :disabled="selectedIds.length >= max && selectedIds.indexOf(item.id) === -1"
                        :active="selectedIds.indexOf(item.id) > -1"
                        :value="item">
                        <template #append>
                            <VChip
                                prepend-icon="mdi-phone"
                                :text="item.extension_number"
                                variant="tonal"
                                readonly />
                        </template>
                        <template
                            v-if="item.user"
                            #title>
                            {{ item.user.firstname }} {{ item.user.lastname }}
                        </template>
                        <template
                            v-else
                            #title>
                            {{ item.full_name }}
                        </template>
                        <template
                            v-if="item.user"
                            #subtitle>
                            {{ item.user.position }}
                        </template>
                    </VListItem>
                </VList>
            </SimpleBar>
        </VSheet>
    </VMenu>
    <VSheet
        v-if="selected.length > 0"
        class="mt-4">
        <VChip
            v-for="sel in selected"
            :key="sel.id"
            class="mr-2 mb-2"
            :text="`${sel.extension_number} (${sel.full_name})`"
            closable
            prepend-icon="mdi-phone"
            @click:close="deleteSelected(sel.id)" />
    </VSheet>
</template>

<style scoped>

</style>
