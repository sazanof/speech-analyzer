<script>
import LogoItem from '../chunks/LogoItem.vue'
import ThemeSwitcher from '../chunks/ThemeSwitcher.vue'
import SpeechHealth from '../chunks/SpeechHealth.vue'

export default {
    name: 'DefaultPage',
    components: {
        SpeechHealth,
        ThemeSwitcher,
        LogoItem
    },
    data() {
        return {
            drawer: true
        }
    },
    computed: {
        user() {
            return this.$store.getters['getUser']
        },
        title() {
            return this.$store.getters['getTitle']
        },
        isModerator() {
            return this.user?.is_moderator
        },
        isAdmin() {
            return this.user?.is_admin
        },
        fullName() {
            return `${this.user.firstname} ${this.user.lastname}`
        }
    },
    async created() {
        await this.getConfig()
        await this.getUserSearches()
        await this.$store.dispatch('getDictionaries')
    },
    methods: {
        async logout() {
            await this.$store.dispatch('logout')
        },
        async getConfig() {
            await this.$store.dispatch('getConfig')
        },
        async getUserSearches() {
            await this.$store.dispatch('getUserSearches')
        }
    }
}
</script>

<template>
    <VNavigationDrawer
        v-model="drawer"
        border="e-md"
        rounded="0"
        rail
        class="pa-2"
        rail-width="64"
        elevation="0"
        permanent>
        <template #prepend>
            <LogoItem
                :fill="$vuetify.theme.name === 'dark' ? 'rgba(255,255,255,0.6)' : 'rgb(53,53,53)'"
                :size="46"
                class="pa-0" />
        </template>
        <template #default>
            <VList
                class="px-1" density="compact"
                nav>
                <VListItem
                    :to="{name:'analytics'}"
                    variant="text"
                    rounded
                    prepend-icon="mdi-view-dashboard" />
                <VListItem
                    :to="{name:'calls'}"
                    variant="text"
                    rounded
                    prepend-icon="mdi-phone" />
                <VListItem
                    :to="{name:'charts'}"
                    variant="text"
                    rounded
                    prepend-icon="mdi-chart-bar" />
                <VListItem
                    :to="{name:'reports'}"
                    variant="text"
                    rounded
                    prepend-icon="mdi-chart-areaspline"
                    :title="$t('Reports')" />
                <VListItem
                    :to="{name:'numbers'}"
                    variant="text"
                    rounded
                    prepend-icon="mdi-dialpad" />
            </VList>
        </template>
        <template #append>
            <VList
                class="px-1" density="compact"
                nav>
                <VListItem
                    v-if="isAdmin"
                    :to="{name:'settings'}"
                    variant="text"
                    rounded
                    prepend-icon="mdi-cog"
                    :title="$t('Settings')" />
                <VListItem
                    :to="{name:'dictionaries'}"
                    variant="text"
                    rounded
                    prepend-icon="mdi-book-multiple" />
                <VListItem
                    :to="{name:'terms'}"
                    variant="text"
                    rounded
                    prepend-icon="mdi-swap-horizontal" />
                <VListItem
                    :to="{name:'webhooks'}"
                    variant="text"
                    rounded
                    prepend-icon="mdi-webhook"
                    :title="$t('Webhooks')" />
                <VListItem
                    :to="{name:'search'}"
                    variant="text"
                    rounded
                    prepend-icon="mdi-heart-search" />
            </VList>
        </template>
    </VNavigationDrawer>
    <VAppBar color="default">
        <template #title>
            {{ title }}
        </template>
        <template #append>
            <SpeechHealth class="mr-2" />
            <ThemeSwitcher class="mr-2" />
            <VMenu>
                <template #activator="{props, isActive}">
                    <VChip
                        class="mr-2"
                        :text="fullName"
                        v-bind="props"
                        :append-icon="isActive ? 'mdi-chevron-up' : 'mdi-chevron-down'" />
                </template>
                <VList
                    class="pa-0"
                    rounded0>
                    <VListItem
                        prepend-icon="mdi-logout"
                        :title="$t('Logout')"
                        @click="logout" />
                </VList>
            </VMenu>
        </template>
    </VAppBar>
    <VMain>
        <RouterView />
    </VMain>
</template>

<style scoped>

</style>
