<script>
import ModalDialog from '../chunks/ModalDialog.vue'
import EmployeeSelect from '../chunks/EmployeeSelect.vue'
import PageWrapper from '../chunks/PageWrapper.vue'
import { createSuccessNotification } from '@/helpers/notificationHelper.js'

export default {
    name: 'VirtualNumbersPage',
    components: { EmployeeSelect, ModalDialog, PageWrapper },
    data() {
        return {
            numbers: [],
            operation: null,
            open: false,
            createdBy: [],
            responsibleId: []
        }
    },
    async mounted() {
        this.$store.commit('setTitle', this.$t('Virtual numbers'))
        await this.getNumbers()
    },
    methods: {
        async getNumbers() {
            this.numbers = await this.$store.dispatch('getVirtualNumbers')
        },
        openOperation(operation) {
            this.operation = operation
            this.responsibleId = this.operation.responsible_by !== null ? [ this.operation.responsible_by ] : []
            this.createdBy = this.operation.created_by !== null ? [ this.operation.created_by ] : []
            this.open = true
        },
        async saveOperation() {
            const res = await this.$store.dispatch('updateScenarioOperation', {
                id: this.operation.id,
                b24_created_by: this.createdBy[0]?.id,
                b24_responsible_id: this.responsibleId[0]?.id
            })
            if (res) {
                this.$store.commit('addNotification', createSuccessNotification(this.$t('Saved successfully')))
                this.open = false
                await this.getNumbers()
                this.operation = null
            }
        }
    }
}
</script>

<template>
    <PageWrapper>
        <div class="text-h5">
            {{ $t('Virtual numbers and scenarios') }}
        </div>
        <VExpansionPanels class="mt-4">
            <VExpansionPanel
                v-for="number in numbers"
                :key="number.id">
                <template #title>
                    <VIcon
                        size="small"
                        icon="mdi-phone"
                        class="mr-2" />
                    {{ number.number }}
                </template>
                <template #text>
                    <VExpansionPanels>
                        <VExpansionPanel
                            v-for="scenario in number.scenarios"
                            :key="scenario.id">
                            <template #title>
                                <VIcon
                                    size="small"
                                    icon="mdi-file-tree-outline"
                                    class="mr-2" />
                                {{ scenario.name }}
                            </template>
                            <template #text>
                                <VList slim>
                                    <VListItem
                                        v-for="_operation in scenario.operations"
                                        :key="_operation.id"
                                        :value="_operation.id">
                                        <template
                                            v-if="_operation.created_by && _operation.responsible_by"
                                            #subtitle>
                                            <VChip
                                                v-if="_operation.created_by"
                                                size="small"
                                                density="comfortable"
                                                prepend-icon="mdi-account"
                                                :text="_operation.created_by?.last_name" />
                                            <VIcon icon="mdi-chevron-right" />
                                            <VChip
                                                v-if="_operation.responsible_by"
                                                size="small"
                                                density="comfortable"
                                                prepend-icon="mdi-account"
                                                :text="_operation.responsible_by?.last_name" />
                                        </template>
                                        <template #prepend>
                                            <VIcon
                                                size="small"
                                                icon="mdi-dialpad" />
                                        </template>
                                        <template #title>
                                            {{ _operation.name }}
                                        </template>
                                        <template #append>
                                            <VBtn
                                                density="comfortable"
                                                variant="text"
                                                color="default"
                                                icon="mdi-account-edit"
                                                @click="openOperation(_operation)" />
                                        </template>
                                    </VListItem>
                                </VList>
                            </template>
                        </VExpansionPanel>
                    </VExpansionPanels>
                </template>
            </VExpansionPanel>
        </VExpansionPanels>
        <ModalDialog
            v-model="open"
            :title="operation?.name">
            <VContainer class="pa-0">
                <VRow>
                    <VCol>
                        <div class="text-subtitle-1 mb-2">
                            {{ $t('Creator') }}
                        </div>
                        <EmployeeSelect
                            v-model="createdBy"
                            :max="1"
                            :filters="{'bitrix_id':['!=', null]}" />
                    </VCol>
                    <VCol>
                        <div class="text-subtitle-1 mb-2">
                            {{ $t('Responsible') }}
                        </div>
                        <EmployeeSelect
                            v-model="responsibleId"
                            :max="1"
                            :filters="{'bitrix_id':['!=', null]}" />
                    </VCol>
                </VRow>
            </VContainer>
            <template #actions>
                <VBtn
                    color="default"
                    prepend-icon="mdi-content-save"
                    :text="$t('Save')"
                    @click="saveOperation" />
            </template>
        </ModalDialog>
    </PageWrapper>
</template>

<style scoped>

</style>
