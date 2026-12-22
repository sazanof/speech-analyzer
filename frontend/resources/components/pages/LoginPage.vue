<script>
import { createErrorNotification } from '@/helpers/notificationHelper.js'

export default {
    name: 'LoginPage',
    data() {
        return {
            username: null,
            password: null,
            authMode: 'auto'
        }
    },
    computed: {
        loading() {
            return this.$store.getters['isLoading']
        },
        authModes() {
            return [
                { title: this.$t('Automatic'), value: 'auto' },
                { title: this.$t('Local'), value: 'local' },
                { title: 'LDAP', value: 'ldap' }
            ]
        }
    },
    methods: {
        async login() {
            await this.$store.dispatch('logIn', {
                username: this.username,
                password: this.password,
                authMode: this.authMode
            }).catch((e) => {
                this.$store.commit('addNotification', createErrorNotification(e.response.data.message))
            })
        }
    }
}
</script>

<template>
    <VMain
        full-height
        width="100%"
        class="d-flex justify-center align-center">
        <VCard
            :loading="loading"
            :title="$t('Login')"
            hover
            width="400"
            class="pa-6"
            @keyup.enter="login">
            <template #text>
                <VTextField
                    v-model="username"
                    prepend-inner-icon="mdi-account"
                    class="mt-4"
                    :label="$t('Username')" />

                <VTextField
                    v-model="password"
                    prepend-inner-icon="mdi-key"
                    class="mt-4"
                    :label="$t('Password')"
                    type="password" />
                <VSelect
                    v-model="authMode"
                    prepend-inner-icon="mdi-shield-account"
                    class="mt-4"
                    :label="$t('Authentication')"
                    :items="authModes"
                    item-title="title"
                    item-value="value" />
                <VBtn
                    :disabled="loading"
                    width="100%"
                    class="mt-4"
                    prepend-icon="mdi-send"
                    color="yellow-darken-2"
                    :text="$t('Login')"
                    @keyup.enter="login"
                    @click="login" />
            </template>
        </VCard>
    </VMain>
</template>

<style scoped>

</style>
