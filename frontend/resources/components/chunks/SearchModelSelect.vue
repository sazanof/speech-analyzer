<script>
export default {
    name: 'SearchModelSelect',
    emits: [ 'on-search-updated' ],
    computed: {
        searches() {
            return this.$store.getters['getSearches']
        },
        activeSearch() {
            return this.$store.getters['getActiveSearch']
        }
    },
    watch: {
        searches() {
            if (this.searches.length > 0 && this.activeSearch === null) {
                this.$store.commit('setActiveSearch', this.searches[0])
            }
        }
    },
    mounted() {
        if (this.searches.length > 0 && this.activeSearch === null) {
            this.$store.commit('setActiveSearch', this.searches[0])
        }
    },
    methods: {
        setActiveSearch(search) {
            this.$nextTick(() => {
                this.$store.commit('setActiveSearch', search)
                this.$emit('on-search-updated', search)
            })
        }
    }
}
</script>

<template>
    <VMenu>
        <template #activator="{props, isActive}">
            <VBtn
                size="small"
                rounded="pill"
                prepend-icon="mdi-account-multiple"
                :text="activeSearch?.name"
                v-bind="props"
                :append-icon="isActive ? 'mdi-chevron-up':'mdi-chevron-down'" />
        </template>
        <VList density="compact">
            <VListItem
                v-for="s in searches"
                :key="s.id"
                :title="s.name"
                @click="setActiveSearch(s)" />
        </VList>
    </VMenu>
</template>

<style scoped>

</style>
