<script>
export default {
    name: 'SearchItemChips',
    props: {
        item: {
            type: Object,
            required: true
        }
    }
}
</script>

<template>
    <VSheet>
        <slot name="prepend" />
        <VChip
            v-if="item.direction"
            class="mr-2 mb-2"
            density="comfortable"
            rounded="pill"
            prepend-icon="mdi-phone"
            :text="item.direction === 'in' ? $t('Incoming') : $t('Outgoing')" />
        <VChip
            v-if="item.is_internal === false"
            class="mr-2 mb-2"
            density="comfortable"
            rounded="pill"
            prepend-icon="mdi-domain"
            :text="$t('External')" />
        <VChip
            v-if="item.departments && item.departments.length"
            class="mr-2 mb-2"
            density="comfortable"
            rounded="pill"
            prepend-icon="mdi-office-building"
            :text="`${$t('Departments')}: ${item.departments.join(', ')}`" />
        <VMenu max-height="400">
            <template #activator="{props}">
                <VChip
                    prepend-icon="mdi-phone"
                    class="mr-2 mb-2 pr-0"
                    density="comfortable"
                    rounded="pill"
                    v-bind="props"
                    :text="$t('Virtual number')">
                    <template #append>
                        <VBadge
                            rounded="pill"
                            size="small"
                            :content="item.selectedNumbers.length"
                            color="error"
                            inline />
                    </template>
                </VChip>
            </template>
            <VList>
                <VListItem
                    v-for="sel in item.selectedNumbers"
                    :key="sel.id"
                    :title="sel.number"
                    prepend-icon="mdi-phone" />
            </VList>
        </VMenu>
        <VMenu max-height="400">
            <template #activator="{props}">
                <VChip
                    prepend-icon="mdi-pen"
                    class="mr-2 mb-2 pr-0"
                    density="comfortable"
                    rounded="pill"
                    v-bind="props"
                    :text="$t('Scenario')">
                    <template #append>
                        <VBadge
                            rounded="pill"
                            size="small"
                            :content="item.selectedScenarios.length"
                            color="error"
                            inline />
                    </template>
                </VChip>
            </template>
            <VList>
                <VListItem
                    v-for="sel in item.selectedScenarios"
                    :key="sel.id"
                    :title="sel.name"
                    prepend-icon="mdi-pen" />
            </VList>
        </VMenu>
        <VMenu max-height="400">
            <template #activator="{props}">
                <VChip
                    prepend-icon="mdi-phone-dial"
                    class="mr-2 mb-2 pr-0"
                    density="comfortable"
                    rounded="pill"
                    v-bind="props"
                    :text="$t('Scenario operation')">
                    <template #append>
                        <VBadge
                            rounded="pill"
                            size="small"
                            :content="item.selectedOperations.length"
                            color="error"
                            inline />
                    </template>
                </VChip>
            </template>
            <VList>
                <VListItem
                    v-for="sel in item.selectedOperations"
                    :key="sel.id"
                    :title="sel.name"
                    prepend-icon="mdi-phone-dial" />
            </VList>
        </VMenu>
        <VMenu max-height="400">
            <template #activator="{props}">
                <VChip
                    class="mr-2 mb-2 pr-0"
                    density="comfortable"
                    prepend-icon="mdi-account"
                    rounded="pill"
                    v-bind="props"
                    :text="$t('Employees')">
                    <template #append>
                        <VBadge
                            rounded="pill"
                            size="small"
                            :content="item.selectedEmployees.length"
                            color="error"
                            inline />
                    </template>
                </VChip>
            </template>
            <VList>
                <VListItem
                    v-for="sel in item.selectedEmployees"
                    :key="sel.id"
                    :title="`${sel.extension_number} (${sel.full_name})`"
                    prepend-icon="mdi-account" />
            </VList>
        </VMenu>
    </VSheet>
</template>

<style scoped>

</style>
