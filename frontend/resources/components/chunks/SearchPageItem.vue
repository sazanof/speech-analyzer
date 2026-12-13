<script>
import SearchItemChips from './SearchItemChips.vue'

export default {
    name: 'SearchPageItem',
    components: { SearchItemChips },
    props: {
        item: {
            type: Object,
            required: true
        },
        showActions: {
            type: Boolean,
            default: true
        }
    },
    emits: [ 'on-search-edit-click' ],
    methods: {
        async deleteSearch(id) {
            await this.$store.dispatch('deleteSearch', id)
        }
    }
}
</script>

<template>
    <VListItem :value="item.id">
        <template #prepend>
            <VIcon
                :icon="item.notifications?'mdi-bell' :'mdi-bell-off'"
                :color="item.notifications ? 'orange' :'default'" />
        </template>
        <div class="text-h6">
            {{ item.name }}
        </div>
        <div
            v-if="item.description"
            class="text-subtitle-2">
            {{ item.description }}
        </div>
        <SearchItemChips :item="item" />


        <template
            v-if="showActions"
            #append>
            <VBtn
                color="default"
                variant="plain"
                density="comfortable"
                icon="mdi-pencil"
                @click="$emit('on-search-edit-click',item)" />
            <VBtn
                color="error"
                variant="plain"
                density="comfortable"
                icon="mdi-trash-can"
                @click="deleteSearch(item.id)" />
        </template>
    </VListItem>
</template>

<style scoped>

</style>
