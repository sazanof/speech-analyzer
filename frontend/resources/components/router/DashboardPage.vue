<script>
import NoSearches from '../chunks/NoSearches.vue'
import ModalDialog from '../chunks/ModalDialog.vue'
import { createSuccessNotification } from '@/helpers/notificationHelper.js'
import DashboardItem from '../chunks/DashboardItem.vue'
import PageWrapper from '../chunks/PageWrapper.vue'

export default {
    name: 'DashboardPage',
    components: { DashboardItem, ModalDialog, NoSearches, PageWrapper },
    data() {
        return {
            open: false,
            panels: [],
            model: {},
            db: null
        }
    },
    computed: {
        searches() {
            return this.$store.getters['getSearches']
        },
        dashboards() {
            return this.$store.getters['getDashboards']
        }
    },
    async created() {
        this.$store.commit('setTitle', this.$t('Dashboard'))
        await this.getDashboards()
    },
    methods: {
        async getDashboards() {
            this.db = null
            await this.$store.dispatch('getDashboards')
        },
        emptyModel() {
            this.model = {
                id: null,
                name: null,
                default: false,
                order: this.dashboards.length
            }
        },
        openModal() {
            this.emptyModel()
            this.open = true
        },
        editDashboard(d) {
            this.openModal()
            this.model = d
        },
        async addDashboard() {
            const method = this.model.id === null ? 'addDashboard' : 'updateDashboard'
            if (await this.$store.dispatch(method, this.model)) {
                this.$store.commit('addNotification', createSuccessNotification(this.$t('Dashboard saved')))
                this.emptyModel()
                this.open = false
            }
        }
    }
}
</script>

<template>
    <PageWrapper>
        <NoSearches v-if="searches.length===0" />
        <template v-else>
            <VEmptyState
                v-if="dashboards.length === 0"
                :title="$t('Empty dashboard panel list')"
                :text="$t('You don\'t have any saved quick access dashboards. Create a panel and you can attach search models to it')">
                <template #actions>
                    <VBtn
                        size="x-large"
                        color="yellow-darken-2"
                        :text="$t('Create dashboard panel')"
                        prepend-icon="mdi-plus"
                        @click="openModal" />
                </template>
                <template #media>
                    <VIcon
                        :size="180"
                        icon="mdi-playlist-remove"
                        class="opacity-50" />
                </template>
            </VEmptyState>
            <VCard
                v-else>
                <template #append>
                    <VBtn
                        prepend-icon="mdi-plus"
                        :text="$t('Add')"
                        @click="openModal" />
                </template>
                <template #text>
                    <VTabs
                        v-model="db"
                        align-tabs="center"
                        show-arrows
                        class="my-0"
                        color="default"
                        density="compact">
                        <VTab
                            v-for="d in dashboards"
                            :key="d.id"
                            :text="d.name"
                            :value="d.id"
                            :dashboard="d" />
                    </VTabs>
                    <VWindow v-model="db">
                        <DashboardItem
                            v-for="d in dashboards"
                            :key="d.id"
                            :dashboard="d"
                            :active="db === d.id"
                            @on-delete="getDashboards"
                            @on-edit="editDashboard(d)" />
                    </VWindow>
                </template>
            </VCard>
        </template>
        <ModalDialog
            v-model="open"
            :title="model.name ? model.name : $t('No name')">
            <VTextField
                v-model="model.name"
                :label="$t('Name')" />
            <VSwitch
                v-model="model.default"
                :label="$t('By default')" />
            <template #actions>
                <VBtn
                    prepend-icon="mdi-content-save"
                    :text="$t('Save')"
                    @click="addDashboard" />
            </template>
        </ModalDialog>
    </PageWrapper>
</template>

<style scoped>

</style>
