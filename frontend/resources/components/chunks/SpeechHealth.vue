<script>
export default {
    name: 'SpeechHealth',
    data() {
        return {
            handler: null
        }
    },
    computed: {
        isOk() {
            return this.$store.state.speech.health
        }
    },
    mounted() {
        this.getHealth()
        this.handler = setInterval(this.getHealth, 10000)
    },
    unmounted() {
        clearInterval(this.handler)
    },
    methods: {
        getHealth() {
            this.$store.dispatch('getSpeechHealth')
        }
    }
}
</script>

<template>
    <VBtn
        v-tooltip="isOk ? $t('Speech recognition engine running') :$t('Speech recognition engine not running')"
        density="comfortable"
        variant="text"
        :color="isOk ? 'success' :'error'"
        :icon="isOk ? 'mdi-check-circle' : 'mdi-close-circle'" />
</template>

<style scoped>

</style>
