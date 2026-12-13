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
            default: true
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
            chartData: {}
        }
    },
    computed: {
        searches() {
            return this.$store.getters['getSearches']
        }
    },
    watch: {
        autoHeight() {
            // this.$nextTick(() => {
            //     if (this.autoHeight) {
            //         this.updateHeight()
            //     } else {
            //         this.$refs.chart.$el.style.height = `${this.height}px`
            //     }
            // })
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
    methods: {
        async refresh() {
            await this.getCharts()
        },
        resize() {
            this.$nextTick(() => {
                this.chart.resize()
            })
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
            } catch (e) {
                // Silent
            }
        },
        async createChart() {
            if (this.$refs.chart !== undefined) {
                if (this.chart === null) {
                    this.chart = markRaw(echarts.init(this.$refs.chart.$el))
                    window.addEventListener('resize', () => {
                        // this.updateHeight()
                        this.chart.resize()
                    })
                }
                await this.getCharts()
                this.updateHeight()
            }
        },
        updateHeight() {
            if (this.$refs.chart?.$el !== undefined && this.$refs.chart?.$el !== null) {
                console.log(`AH is ${this.autoHeight}`)
                if (this.autoHeight) {
                    const bounds = this.$refs.chart.$el.getBoundingClientRect()
                    const height = window.innerHeight - bounds.top - 40
                    this.$refs.chart.$el.style.height = `${height}px`
                    this.$emit('on-height-calculate', parseInt(height))
                    this.chart.resize()
                } else {
                    this.$refs.chart.$el.style.height = `${this.height}px`
                }
            }
        },
        async getCharts() {
            if (this.filter.hasOwnProperty('active_search_id'))
                this.chartData = await this.$store.dispatch('getChartData', this.filter)
            if (this.chartData && this.chart !== null) {
                this.chart.setOption(this.chartData, true)
                console.log(this.chartData.series)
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
