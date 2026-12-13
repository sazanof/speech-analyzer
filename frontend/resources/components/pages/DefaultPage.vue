<script>
import LogoItem from '../chunks/LogoItem.vue'
import ThemeSwitcher from '../chunks/ThemeSwitcher.vue'
import SimpleBar from 'simplebar-vue'
import SpeechHealth from '../chunks/SpeechHealth.vue'

export default {
    name: 'DefaultPage',
    components: {
        SpeechHealth,
        ThemeSwitcher,
        LogoItem,
        SimpleBar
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
    <VLayout full-height>
        <VNavigationDrawer
            v-model="drawer"
            rail
            rail-width="56"
            border="0"
            elevation="0"
            permanent
            color="yellow-darken-2">
            <template #prepend>
                <LogoItem
                    :size="56"
                    fill="#313131"
                    class="pa-1" />
            </template>
            <template #default>
                <VListItem
                    :to="{name:'dashboard'}"
                    class="py-4"
                    variant="text"
                    rounded
                    prepend-icon="mdi-view-dashboard" />
                <VListItem
                    :to="{name:'calls'}"
                    class="py-4"
                    variant="text"
                    rounded
                    prepend-icon="mdi-phone" />
                <VListItem
                    :to="{name:'charts'}"
                    class="py-4"
                    variant="text"
                    rounded
                    prepend-icon="mdi-chart-bar" />
                <VListItem
                    :to="{name:'numbers'}"
                    class="py-4"
                    variant="text"
                    rounded
                    prepend-icon="mdi-dialpad" />
            </template>
            <template #append>
                <VListGroup v-if="isAdmin" value="settings">
                    <template #activator="{ props }">
                        <VListItem
                            v-bind="props"
                            class="py-4"
                            variant="text"
                            rounded
                            prepend-icon="mdi-cog"
                            title="Настройки" />
                    </template>
                    <VListItem
                        :to="{name:'scheduler'}"
                        class="py-2"
                        variant="text"
                        rounded
                        prepend-icon="mdi-calendar-clock"
                        title="Планировщик" />
                    <VListItem
                        :to="{name:'logs'}"
                        class="py-2"
                        variant="text"
                        rounded
                        prepend-icon="mdi-text-box-search"
                        title="Логи вебхуков" />
                </VListGroup>
                <VListItem
                    :to="{name:'dictionaries'}"
                    class="py-4"
                    variant="text"
                    rounded
                    prepend-icon="mdi-book-multiple" />
                <VListItem
                    :to="{name:'search'}"
                    class="py-4"
                    variant="text"
                    rounded
                    prepend-icon="mdi-heart-search" />
            </template>
        </VNavigationDrawer>
        <VAppBar color="transparent">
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
            <VSheet class="fill-height position-relative">
                <SimpleBar class="position-absolute top-0 left-0 right-0 bottom-0">
                    <RouterView />
                </SimpleBar>
            </VSheet>
        </VMain>
    </VLayout>
</template>

<style scoped>

</style>
