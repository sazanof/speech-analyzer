<script>
import 'chartjs-adapter-moment'
import * as echarts from 'echarts'
import { markRaw } from 'vue'

export default {
    name: 'ChartItem',
    components: {},
    props: {
        watchFilter: {
            type: Boolean,
            default: true
        },
        autoHeight: {
            type: Boolean,
            default: false
        },
        height: {
            type: Number,
            default: 500
        },
        filter: {
            type: Object,
            required: true
        }
    },
    emits: [ 'on-height-calculate' ],
    data() {
        return {
            firstLoad: true,
            chart: null,
            chartData: {},
            resizeObserver: null,
            resizeFrame: null
        }
    },
    computed: {
        searches() {
            return this.$store.getters['getSearches']
        }
    },
    watch: {
        autoHeight() {
            this.$nextTick(() => {
                this.updateHeight()
            })
        },
        filter: {
            deep: true,
            async handler() {
                if (this.watchFilter) {
                    await this.getCharts()
                }
            }
        }
    },
    mounted() {
        this.$nextTick(async () => {
            await this.createChart()
        })
    },
    beforeUnmount() {
        window.removeEventListener('resize', this.onWindowResize)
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
        async refresh() {
            await this.getCharts()
        },
        resize() {
            this.scheduleResize()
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
        onWindowResize() {
            if (this.autoHeight) {
                this.updateHeight()
            } else {
                this.scheduleResize()
            }
        },
        takeScreenshot() {
            if (this.chart === null) return false
            try {
                const link = document.createElement('a')
                link.download = 'Graph'
                link.href = this.chart.getDataURL({
                    pixelRatio: 2,
                    backgroundColor: '#fff'
                })
                link.click()
            } catch {
                // Silent
            }
        },
        async createChart() {
            if (this.$refs.chart !== undefined) {
                if (this.chart === null) {
                    this.chart = markRaw(echarts.init(this.$refs.chart.$el))
                    window.addEventListener('resize', this.onWindowResize)
                    if (typeof ResizeObserver !== 'undefined') {
                        this.resizeObserver = new ResizeObserver(() => this.scheduleResize())
                        this.resizeObserver.observe(this.$refs.chart.$el)
                    }
                }
                await this.getCharts()
                this.updateHeight()
            }
        },
        updateHeight() {
            if (this.$refs.chart?.$el === undefined || this.$refs.chart?.$el === null) {
                return
            }
            if (this.autoHeight) {
                const bounds = this.$refs.chart.$el.getBoundingClientRect()
                const height = Math.max(200, window.innerHeight - bounds.top - 40)
                this.$refs.chart.$el.style.height = `${height}px`
                this.$emit('on-height-calculate', parseInt(height))
            } else {
                this.$refs.chart.$el.style.height = `${this.height}px`
            }
            this.scheduleResize()
        },
        async getCharts() {
            if (Object.hasOwn(this.filter, 'active_search_id'))
                this.chartData = await this.$store.dispatch('getChartData', this.filter)
            if (this.chartData && this.chart !== null) {
                this.chart.setOption(this.chartData, true)
            }
        }
    }
}
</script>

<template>
    <VSheet
        ref="chart"
        class="pa-4"
        :height="height" />
</template>

<style scoped>

</style>
