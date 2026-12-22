<script>
export default {
    name: 'PageWrapper',
    props: {
        /**
         * Отступ внутри страницы (шкала Vuetify: 0..16).
         * Для вложенных страниц настроек передавайте 0.
         */
        padding: {
            type: [ Number, String ],
            default: 4
        },
        /**
         * Переопределение фона. По умолчанию — общий фон рабочей области.
         */
        color: {
            type: String,
            default: null
        }
    },
    computed: {
        backgroundColor() {
            if (this.color) {
                return this.color
            }
            return this.$vuetify.theme.name === 'dark'
                ? 'rgba(0,0,0,0.1)'
                : 'rgba(0,0,0,0.1)'
        },
        classes() {
            return [ `pa-${this.padding}` ]
        }
    }
}
</script>

<template>
    <VSheet
        class="page-wrapper"
        :class="classes"
        :color="backgroundColor">
        <slot />
    </VSheet>
</template>

<style scoped>
.page-wrapper {
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    /* Фон страницы закрывает всю рабочую область под шапкой */
    min-height: calc(100dvh - var(--v-layout-top, 0px) - var(--v-layout-bottom, 0px));
}
</style>
