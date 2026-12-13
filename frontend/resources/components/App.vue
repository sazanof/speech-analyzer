<script>
import LoginPage from './pages/LoginPage.vue'
import DefaultPage from './pages/DefaultPage.vue'
import AppNotifications from './chunks/AppNotifications.vue'
import PageLoader from './chunks/PageLoader.vue'

export default {
    name: 'App',
    components: { PageLoader, AppNotifications, DefaultPage, LoginPage },
    computed: {
        theme() {
            return this.$store.getters['getTheme']
        },
        authenticated() {
            return this.$store.getters['isAuthenticated']
        },
        loading() {
            return this.$store.getters['isLoading']
        }
    },
    async created() {
        await this.checkAuth()
    },
    methods: {
        async checkAuth() {
            await this.$store.dispatch('checkAuth')
        }
    }
}
</script>

<template>
    <VApp
        full-height
        :theme="theme">
        <DefaultPage
            v-if="authenticated" />
        <LoginPage
            v-else />
        <AppNotifications />
        <PageLoader />
    </VApp>
</template>

<style scoped>

</style>
