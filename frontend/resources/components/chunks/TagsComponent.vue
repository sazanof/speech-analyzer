<script>
export default {
    name: 'TagsComponent',
    props: {
        modelValue: {
            type: Array,
            required: true
        }
    },
    data() {
        return {
            activeItem: null,
            list: []
        }
    },
    watch: {
        modelValue() {
            this.list = this.modelValue
        }
    },
    created() {
        this.list = this.modelValue
    },
    methods: {
        addTag() {
            if (typeof this.activeItem === 'string' && this.activeItem.length > 0) {
                const tag = this.activeItem.trim().toLowerCase()
                const lowerAr = this.list.map(item => item.toLowerCase())
                if (!lowerAr.includes(tag)) {
                    this.list.push(tag)
                    this.activeItem = null
                }
            }
        },
        removeTag(i, v) {
            this.list = this.list.filter((val, ind) => ind !== i)
        }
    }
}
</script>

<template>
    <VSheet>
        <VTextField
            v-model="activeItem"
            class="mb-3"
            clearable
            single-line
            density="compact"
            :label="$t('Type a text')">
            <template #append-inner>
                <VBtn
                    v-if="activeItem !== null"
                    icon="mdi-plus-circle"
                    variant="text"
                    color="default"
                    density="comfortable"
                    @click="addTag" />
            </template>
        </VTextField>
        <VChip
            v-for="(item, index) in list"
            :key="item"
            size="small"
            closable
            :text="item"
            class="mb-2 mr-2"
            @click:close="removeTag(index,item)" />
    </VSheet>
</template>

<style scoped>

</style>
