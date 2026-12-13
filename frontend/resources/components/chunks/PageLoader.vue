<script>
export default {
    name: 'PageLoader',
    computed: {
        loading() {
            return this.$store.getters['isLoading']
        }
    }
}
</script>

<template>
    <Teleport to="body">
        <div class="loader">
            <VProgressCircular
                v-if="loading"
                indeterminate
                :size="40" />
        </div>
    </Teleport>
</template>

<style lang="scss" scoped>
.loader {
    position: fixed;
    z-index: 9999;
    bottom: 20px;
    right: 20px
}
</style>
