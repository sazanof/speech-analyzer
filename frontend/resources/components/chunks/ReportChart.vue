<script>
import * as echarts from 'echarts'
import { markRaw } from 'vue'

export default {
    name: 'ReportChart',
    props: {
        option: {
            type: Object,
            required: true
        },
        height: {
            type: [ Number, String ],
            default: 320
        }
    },
    data() {
        return {
            chart: null,
            resizeObserver: null,
            resizeFrame: null
        }
    },
    computed: {
        onSurface() {
            return this.$vuetify.theme.current.colors['on-surface'] || '#333333'
        },
        heightStyle() {
            return typeof this.height === 'number' ? `${this.height}px` : this.height
        }
    },
    watch: {
        option: {
            deep: true,
            handler() {
                this.render()
            }
        },
        onSurface() {
            this.render()
        }
    },
    mounted() {
        this.$nextTick(() => {
            this.chart = markRaw(echarts.init(this.$refs.chart))
            this.render()
            window.addEventListener('resize', this.scheduleResize)
            if (typeof ResizeObserver !== 'undefined') {
                this.resizeObserver = new ResizeObserver(() => this.scheduleResize())
                this.resizeObserver.observe(this.$refs.chart)
            }
        })
    },
    beforeUnmount() {
        window.removeEventListener('resize', this.scheduleResize)
        if (this.resizeFrame !== null) {
            window.cancelAnimationFrame(this.resizeFrame)
            this.resizeFrame = null
        }
        if (this.resizeObserver !== null) {
            this.resizeObserver.disconnect()
            this.resizeObserver = null
        }
        if (this.chart !== null) {
            this.chart.dispose()
            this.chart = null
        }
    },
    methods: {
        resize() {
            this.chart?.resize()
        },
        scheduleResize() {
            if (this.resizeFrame !== null) {
                return
            }
            this.resizeFrame = window.requestAnimationFrame(() => {
                this.resizeFrame = null
                this.chart?.resize()
            })
        },
        render() {
            if (this.chart === null) {
                return
            }
            this.chart.setOption({
                backgroundColor: 'transparent',
                textStyle: {
                    color: this.onSurface,
                    fontFamily: 'inherit'
                },
                ...this.option
            }, true)
        }
    }
}
</script>

<template>
    <div
        ref="chart"
        :style="{ height: heightStyle, width: '100%' }" />
</template>

<style scoped>

</style>
