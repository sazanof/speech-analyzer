<script>
import ModalDialog from '../chunks/ModalDialog.vue'
import TagsComponent from '../chunks/TagsComponent.vue'
import {
    createErrorNotification,
    createSuccessNotification
} from '../../js/helpers/notificationHelper.js'
import PageActions from '../chunks/PageActions.vue'
import PageWrapper from '../chunks/PageWrapper.vue'
import ConfirmationDialog from '../chunks/ConfirmationDialog.vue'

export default {
    name: 'DictionariesPage',
    components: { ConfirmationDialog, PageActions, TagsComponent, ModalDialog, PageWrapper },
    data() {
        return {
            model: {},
            open: false,
            types: [
                {
                    key: 'client',
                    label: this.$t('Client')
                }, {
                    key: 'operator',
                    label: this.$t('Operator')
                }, {
                    key: 'both',
                    label: this.$t('Both')
                }
            ]
        }
    },
    computed: {
        isSpeechRunning() {
            return this.$store.getters['isSpeechRunning']
        },
        dictionaries() {
            return this.$store.getters['getDictionaries']
        }
    },
    async created() {
        this.$store.commit('setTitle', this.$t('Dictionaries'))
        this.getEmpty()
    },
    methods: {
        getEmpty() {
            this.model = {
                id: null,
                name: null,
                description: null,
                type: 'both',
                phrases: [],
                color: '#dddddd'
            }
        },
        openEdit(d) {
            this.model = d
            this.open = true
        },
        openNew() {
            this.getEmpty()
            this.open = true
        },
        async saveDictionary() {
            const method = typeof this.model?.id === 'number' && this.model?.id > 0 ? 'patchDictionary' : 'addDictionary'
            const res = await this.$store.dispatch(method, this.model)
            if (res) {
                this.$store.commit('addNotification', createSuccessNotification(this.$t('Saved successfully')))
                this.open = false
                this.getEmpty()
            }
        },
        async deleteDictionary(d) {
            const ok = await this.$refs.del.show({
                title: this.$t('Delete dictionary'),
                message: this.$t('Delete dictionary'),
                okText: this.$t('Delete'),
                okIcon: 'mdi-trash-can',
                okColor: 'error'
            })
            if (ok) {
                const res = await this.$store.dispatch('deleteDictionary', d.id)
                if (res) {
                    //
                }
            }
        },
        getError(error) {
            return error?.response?.data?.detail
                || error?.response?.data?.message
                || error?.message
                || this.$t('Error')
        },
        async exportDictionaries() {
            try {
                const data = await this.$store.dispatch('exportDictionaries')
                const blob = new Blob(
                    [ JSON.stringify(data, null, 2) ],
                    { type: 'application/json;charset=utf-8' }
                )
                const href = URL.createObjectURL(blob)
                const link = document.createElement('a')
                link.href = href
                link.setAttribute('download', 'dictionaries.json')
                document.body.appendChild(link)
                link.click()
                document.body.removeChild(link)
                URL.revokeObjectURL(href)
            } catch (error) {
                this.$store.commit('addNotification', createErrorNotification(this.getError(error)))
            }
        },
        selectImportFile() {
            this.$refs.importInput.click()
        },
        async importDictionaries(event) {
            const input = event.target
            const file = input.files && input.files[0]
            if (!file) {
                return
            }
            try {
                let payload
                try {
                    payload = JSON.parse(await file.text())
                } catch {
                    throw new Error(this.$t('Invalid JSON file'))
                }
                if (!Array.isArray(payload)) {
                    throw new Error(this.$t('Invalid dictionaries file'))
                }
                const result = await this.$store.dispatch('importDictionaries', payload)
                await this.$store.dispatch('getDictionaries')
                this.$store.commit('addNotification', createSuccessNotification(
                    this.$t('Dictionaries imported', {
                        created: result?.created ?? 0,
                        updated: result?.updated ?? 0
                    })
                ))
            } catch (error) {
                this.$store.commit('addNotification', createErrorNotification(this.getError(error)))
            } finally {
                input.value = ''
            }
        }
    }
}
</script>

<template>
    <PageWrapper>
        <template v-if="isSpeechRunning">
            <PageActions>
                <VBtn
                    density="comfortable"
                    variant="flat"
                    prepend-icon="mdi-plus"
                    :text="$t('Add')"
                    class="mr-2"
                    @click="openNew" />
                <VBtn
                    density="comfortable"
                    variant="tonal"
                    prepend-icon="mdi-upload"
                    :text="$t('Import dictionaries')"
                    class="mr-2"
                    @click="selectImportFile" />
                <VBtn
                    density="comfortable"
                    variant="tonal"
                    prepend-icon="mdi-download"
                    :text="$t('Export dictionaries')"
                    @click="exportDictionaries" />
                <input
                    ref="importInput"
                    type="file"
                    accept=".json,application/json"
                    class="d-none"
                    @change="importDictionaries">
            </PageActions>
            <VExpansionPanels
                variant="accordion"
                multiple>
                <VExpansionPanel
                    v-for="d in dictionaries"
                    :key="d.id">
                    <VExpansionPanelTitle>
                        <template #actions="{expanded }">
                            <VBtn
                                v-if="expanded"
                                density="comfortable"
                                variant="text"
                                color="default"
                                size="small"
                                icon="mdi-pencil"
                                @click.stop="openEdit(d)" />
                            <VBtn
                                v-if="expanded"
                                density="comfortable"
                                variant="text"
                                color="default"
                                size="small"
                                icon="mdi-trash-can"
                                @click.stop="deleteDictionary(d)" />

                            <VBtn
                                density="comfortable"
                                readonly
                                variant="text"
                                color="default"
                                size="small"
                                :icon="expanded ? 'mdi-chevron-up' : 'mdi-chevron-down'" />
                        </template>
                        <VSheet>
                            <VSheet class="text-subtitle-1">
                                <VIcon
                                    v-if="d.problem_score !== null && d.problem_score > 0"
                                    v-tooltip="$t('Problem tag')"
                                    icon="mdi-alert-circle"
                                    color="red" />
                                <VIcon
                                    v-else
                                    icon="mdi-check-circle"
                                    color="success" />
                                {{ d.name }}
                                <VChip
                                    class="ml-2"
                                    size="small"
                                    prepend-icon="mdi-tag-text"
                                    :color="d.color"
                                    :text="d.phrases.length" />
                            </VSheet>
                        </VSheet>
                    </VExpansionPanelTitle>

                    <VExpansionPanelText>
                        <VChip
                            v-for="p in d.phrases"
                            :key="p"
                            prepend-icon="mdi-tag-text"
                            size="small"
                            :text="p"
                            class="mb-2 mr-2" />
                    </VExpansionPanelText>
                </VExpansionPanel>
            </VExpansionPanels>
            <ModalDialog
                v-model="open"
                :title="typeof model.id === 'number' ? $t('Edit dictionary') : $t('Create dictionary')">
                <VTextField
                    v-model="model.name"
                    :label="$t('Name')" />
                <VSelect
                    v-model="model.type"
                    class="mt-4"
                    :items="types"
                    item-value="key"
                    item-title="label"
                    :label="$t('Type')" />
                <VSlider
                    v-model="model.problem_score"
                    thumb-label
                    class="mt-4"
                    :length="10"
                    :label="$t('Problem level')"
                    :min="0"
                    :max="10"
                    :step="1" />
                <VTextarea
                    v-model="model.description"
                    class="mt-4"
                    :label="$t('Description')" />
                <VMenu :close-on-content-click="false">
                    <template #activator="{props}">
                        <VBtn
                            class="mt-4"
                            v-bind="props"
                            :color="model.color"
                            prepend-icon="mdi-brush"
                            :text="$t('Color')" />
                    </template>
                    <VColorPicker
                        v-model="model.color"
                        hide-inputs />
                </VMenu>
                <TagsComponent
                    v-model="model.phrases"
                    class="mt-4" />
                <template #actions>
                    <VBtn
                        variant="flat"
                        prepend-icon="mdi-content-save"
                        :text="$t('Save')"
                        @click="saveDictionary" />
                </template>
            </ModalDialog>
        </template>
        <VEmptyState
            v-else
            icon="mdi-lan-disconnect"
            :title="$t('Speech recognition engine not running')" />
        <ConfirmationDialog ref="del" />
    </PageWrapper>
</template>

<style scoped>

</style>
