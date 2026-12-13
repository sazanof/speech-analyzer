<script>
import { createErrorNotification } from '@/helpers/notificationHelper.js'

export default {
    name: 'LoginPage',
    data() {
        return {
            username: null,
            password: null
        }
    },
    computed: {
        loading() {
            return this.$store.getters['isLoading']
        }
    },
    methods: {
        async login() {
            await this.$store.dispatch('logIn', {
                username: this.username,
                password: this.password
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
        class="bg-grey-lighten-4 d-flex justify-center align-center">
        <VCard
            :loading="loading"
            :title="$t('Login')"
            hover
            width="400"
            class="pa-6">
            <template #text>
                <VTextField
                    v-model="username"
                    prepend-inner-icon="mdi-account"
                    class="mt-4"
                    :label="$t('User')" />
                <VTextField
                    v-model="password"
                    prepend-inner-icon="mdi-key"
                    class="mt-4"
                    :label="$t('Password')"
                    type="password" />
                <VBtn
                    :disabled="loading"
                    width="100%"
                    class="mt-4"
                    prepend-icon="mdi-send"
                    color="yellow-darken-2"
                    :text="$t('Login')"
                    @click="login" />
            </template>
        </VCard>
    </VMain>
</template>

<style scoped>

</style>
