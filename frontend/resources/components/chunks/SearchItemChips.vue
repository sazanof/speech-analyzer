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
