<script>
export default {
    name: 'NoSearches'
}
</script>

<template>
    <VEmptyState
        :title="$t('No search models found')"
        :text="$t('Create at least one search model to analyze statistics')">
        <template #media>
            <VIcon
                :size="180"
                icon="mdi-robot-dead-outline"
                class="opacity-50" />
        </template>
        <template #actions>
            <VBtn
                :to="{name:'search'}"
                size="x-large"
                color="yellow-darken-2"
                prepend-icon="mdi-plus"
                :text="$t('Add search model')" />
        </template>
    </VEmptyState>
</template>

<style scoped>

</style>
