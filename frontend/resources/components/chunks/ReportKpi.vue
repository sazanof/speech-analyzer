<script>
export default {
    name: 'ReportKpi',
    props: {
        label: {
            type: String,
            required: true
        },
        value: {
            type: [ String, Number ],
            default: null
        },
        hint: {
            type: String,
            default: null
        },
        icon: {
            type: String,
            default: 'mdi-chart-box-outline'
        },
        color: {
            type: String,
            default: 'surface'
        }
    }
}
</script>

<template>
    <VCard
        :color="color"
        variant="tonal"
        height="100%">
        <VCardText class="d-flex align-start">
            <VIcon
                :icon="icon"
                size="32"
                class="mr-3 mt-1" />
            <div class="min-width-0">
                <div class="text-caption text-medium-emphasis">
                    {{ label }}
                </div>
                <div class="text-h5">
                    {{ value === null || value === undefined ? '—' : value }}
                </div>
                <div
                    v-if="hint"
                    class="text-caption text-medium-emphasis">
                    {{ hint }}
                </div>
            </div>
        </VCardText>
    </VCard>
</template>

<style scoped>
.min-width-0 {
    min-width: 0;
}
</style>
