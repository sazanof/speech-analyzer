<script>
import ModalDialog from '../chunks/ModalDialog.vue'
import PageActions from '../chunks/PageActions.vue'
import PageWrapper from '../chunks/PageWrapper.vue'
import ConfirmationDialog from '../chunks/ConfirmationDialog.vue'
import {
    createErrorNotification,
    createSuccessNotification
} from '../../js/helpers/notificationHelper.js'

export default {
    name: 'TermsPage',
    components: { ConfirmationDialog, PageActions, ModalDialog, PageWrapper },
    data() {
        return {
            model: {},
            open: false,
            previewText: '',
            previewResult: null,
            previewLoading: false
        }
    },
    computed: {
        isSpeechRunning() {
            return this.$store.getters['isSpeechRunning']
        },
        terms() {
            return this.$store.getters['getTerms']
        }
    },
    async created() {
        this.$store.commit('setTitle', this.$t('Terms'))
        this.getEmpty()
        await this.$store.dispatch('getTerms')
    },
    methods: {
        getEmpty() {
            this.model = {
                id: null,
                canonical: '',
                description: '',
                aliasesText: '',
                auto_match: true,
                is_active: true
            }
        },
        openNew() {
            this.getEmpty()
            this.open = true
        },
        openEdit(term) {
            this.model = {
                ...term,
                aliasesText: (term.aliases || []).join('\n')
            }
            this.open = true
        },
        parseAliases() {
            return (this.model.aliasesText || '')
                .split('\n')
                .map(value => value.trim())
                .filter(value => value.length > 0)
        },
        getError(error) {
            return error?.response?.data?.detail
                || error?.response?.data?.message
                || error?.message
                || this.$t('Error')
        },
        async saveTerm() {
            const payload = {
                canonical: (this.model.canonical || '').trim(),
                description: this.model.description || null,
                aliases: this.parseAliases(),
                auto_match: Boolean(this.model.auto_match),
                is_active: Boolean(this.model.is_active)
            }
            if (!payload.canonical) {
                this.$store.commit('addNotification', createErrorNotification(this.$t('Canonical term is required')))
                return
            }
            const method = typeof this.model?.id === 'number' && this.model.id > 0
                ? 'patchTerm'
                : 'addTerm'
            try {
                const res = await this.$store.dispatch(method, { ...payload, id: this.model.id })
                if (res) {
                    this.$store.commit('addNotification', createSuccessNotification(this.$t('Saved successfully')))
                    this.open = false
                    this.getEmpty()
                }
            } catch (error) {
                this.$store.commit('addNotification', createErrorNotification(this.getError(error)))
            }
        },
        async deleteTerm(term) {
            const ok = await this.$refs.del.show({
                title: this.$t('Delete term'),
                message: this.$t('Delete term'),
                okText: this.$t('Delete'),
                okIcon: 'mdi-trash-can',
                okColor: 'error'
            }).catch(() => false)
            if (!ok) {
                return
            }
            try {
                await this.$store.dispatch('deleteTerm', term.id)
                this.$store.commit('addNotification', createSuccessNotification(this.$t('Saved successfully')))
            } catch (error) {
                this.$store.commit('addNotification', createErrorNotification(this.getError(error)))
            }
        },
        async preview() {
            if (!this.previewText.trim()) {
                return
            }
            this.previewLoading = true
            try {
                this.previewResult = await this.$store.dispatch('previewTerms', this.previewText)
            } catch (error) {
                this.previewResult = null
                this.$store.commit('addNotification', createErrorNotification(this.getError(error)))
            } finally {
                this.previewLoading = false
            }
        },
        async reanalyze() {
            const ok = await this.$refs.reanalyze.show({
                title: this.$t('Reanalyze calls'),
                message: this.$t('Reanalyze calls question'),
                okText: this.$t('Reanalyze calls'),
                okIcon: 'mdi-restore',
                okColor: 'warning'
            }).catch(() => false)
            if (!ok) {
                return
            }
            try {
                const result = await this.$store.dispatch('reanalyzeTerms')
                const count = result?.updated ?? 0
                this.$store.commit('addNotification', createSuccessNotification(
                    this.$t('Terms applied', { count })
                ))
            } catch (error) {
                this.$store.commit('addNotification', createErrorNotification(this.getError(error)))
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
                    :text="$t('Add term')"
                    class="mr-2"
                    @click="openNew" />
                <VBtn
                    density="comfortable"
                    variant="tonal"
                    prepend-icon="mdi-restore"
                    :text="$t('Reanalyze calls')"
                    @click="reanalyze" />
            </PageActions>

            <VCard
                class="ma-2"
                variant="tonal">
                <VCardText>
                    <div class="text-subtitle-1 mb-2">
                        {{ $t('Preview') }}
                    </div>
                    <VTextarea
                        v-model="previewText"
                        :label="$t('Preview text')"
                        rows="2"
                        auto-grow
                        hide-details
                        class="mb-2" />
                    <VBtn
                        density="comfortable"
                        variant="flat"
                        prepend-icon="mdi-text-search"
                        :text="$t('Preview')"
                        :loading="previewLoading"
                        @click="preview" />
                    <template v-if="previewResult">
                        <VDivider class="my-3" />
                        <div class="text-subtitle-2 mb-1">
                            {{ $t('Corrected text') }}
                        </div>
                        <VSheet class="mb-3">
                            {{ previewResult.corrected_text }}
                        </VSheet>
                        <div class="text-subtitle-2 mb-1">
                            {{ $t('Corrections') }}
                        </div>
                        <VChip
                            v-for="(correction, index) in previewResult.corrections"
                            :key="index"
                            size="small"
                            class="mr-2 mb-2"
                            prepend-icon="mdi-swap-horizontal">
                            {{ correction.alias }} → {{ correction.canonical }}
                            <VTooltip activator="parent">
                                {{ correction.match_type }}
                            </VTooltip>
                        </VChip>
                        <div v-if="previewResult.corrections.length === 0">
                            {{ $t('No corrections') }}
                        </div>
                    </template>
                </VCardText>
            </VCard>

            <div class="text-caption mx-2 mb-2">
                {{ $t('Terms help') }}
            </div>

            <VExpansionPanels
                variant="accordion"
                multiple>
                <VExpansionPanel
                    v-for="term in terms"
                    :key="term.id">
                    <VExpansionPanelTitle>
                        <template #actions="{expanded}">
                            <VBtn
                                v-if="expanded"
                                density="comfortable"
                                variant="text"
                                color="default"
                                size="small"
                                icon="mdi-pencil"
                                @click.stop="openEdit(term)" />
                            <VBtn
                                v-if="expanded"
                                density="comfortable"
                                variant="text"
                                color="default"
                                size="small"
                                icon="mdi-trash-can"
                                @click.stop="deleteTerm(term)" />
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
                                    :icon="term.is_active ? 'mdi-check-circle' : 'mdi-pause-circle'"
                                    :color="term.is_active ? 'success' : 'grey'" />
                                {{ term.canonical }}
                                <VChip
                                    class="ml-2"
                                    size="small"
                                    prepend-icon="mdi-tag-text"
                                    :text="term.aliases.length" />
                            </VSheet>
                        </VSheet>
                    </VExpansionPanelTitle>

                    <VExpansionPanelText>
                        <div v-if="term.description" class="mb-2">
                            {{ term.description }}
                        </div>
                        <VChip
                            v-for="alias in term.aliases"
                            :key="alias"
                            prepend-icon="mdi-swap-horizontal"
                            size="small"
                            :text="alias"
                            class="mb-2 mr-2" />
                        <div v-if="term.aliases.length === 0" class="text-caption">
                            {{ $t('No aliases') }}
                        </div>
                        <div class="text-caption mt-2">
                            {{ $t('Auto match') }}:
                            {{ term.auto_match ? $t('Yes') : $t('No') }}
                        </div>
                    </VExpansionPanelText>
                </VExpansionPanel>
            </VExpansionPanels>

            <VEmptyState
                v-if="terms.length === 0"
                icon="mdi-swap-horizontal"
                :title="$t('No terms')" />

            <ModalDialog
                v-model="open"
                :title="typeof model.id === 'number' ? $t('Edit term') : $t('Add term')">
                <VTextField
                    v-model="model.canonical"
                    :label="$t('Canonical term')" />
                <VTextarea
                    v-model="model.aliasesText"
                    class="mt-4"
                    :label="$t('Aliases')"
                    :hint="$t('Aliases help')"
                    persistent-hint
                    rows="5"
                    auto-grow />
                <VTextarea
                    v-model="model.description"
                    class="mt-4"
                    :label="$t('Description')" />
                <VSwitch
                    v-model="model.auto_match"
                    class="mt-2"
                    :label="$t('Auto match')" />
                <VSwitch
                    v-model="model.is_active"
                    :label="$t('Is active')" />
                <template #actions>
                    <VBtn
                        variant="flat"
                        prepend-icon="mdi-content-save"
                        :text="$t('Save')"
                        @click="saveTerm" />
                </template>
            </ModalDialog>
        </template>
        <VEmptyState
            v-else
            icon="mdi-lan-disconnect"
            :title="$t('Speech recognition engine not running')" />
        <ConfirmationDialog ref="del" />
        <ConfirmationDialog ref="reanalyze" />
    </PageWrapper>
</template>

<style scoped>

</style>
