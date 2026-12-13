<script>
import axios from 'axios'
import PageActions from '../chunks/PageActions.vue'
import { createErrorNotification } from '../../js/helpers/notificationHelper.js'

export default {
    name: 'WorkersPage',
    components: { PageActions },
    data() {
        return {
            workers: [],
            selected: null,
            logs: [],
            files: [],
            loading: false,
            auto: true,
            interval: 10,
            handler: null
        }
    },
    computed: {
        workerOptions() {
            return this.workers.map(worker => ({
                title: this.$t(worker.title_key),
                value: worker.key
            }))
        }
    },
    async created() {
        this.$store.commit('setTitle', this.$t('Workers'))
        await this.load()
        this.startTimer()
    },
    unmounted() {
        this.stopTimer()
    },
    watch: {
        interval() {
            this.startTimer()
        },
        auto(value) {
            if (value) this.startTimer()
            else this.stopTimer()
        },
        selected() {
            this.loadLogs()
        }
    },
    methods: {
        startTimer() {
            this.stopTimer()
            if (this.auto) {
                this.handler = setInterval(this.load, this.interval * 1000)
            }
        },
        stopTimer() {
            if (this.handler) {
                clearInterval(this.handler)
                this.handler = null
            }
        },
        async load() {
            this.loading = true
            try {
                const res = await axios.get('/admin/workers')
                this.workers = res.data || []
                if (!this.selected && this.workers.length) {
                    this.selected = this.workers[0].key
                }
                await this.loadLogs()
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(e.response?.data?.message || this.$t('Error')))
            } finally {
                this.loading = false
            }
        },
        async loadLogs() {
            if (!this.selected) {
                this.logs = []
                this.files = []
                return
            }
            try {
                const res = await axios.get(`/admin/workers/${this.selected}/logs`, {
                    params: { limit: 500 }
                })
                this.logs = res.data.items || []
                this.files = res.data.files || []
            } catch (e) {
                this.logs = []
                this.files = []
            }
        },
        formatDate(value) {
            if (!value) return '—'
            const d = new Date(value)
            return isNaN(d.getTime()) ? value : d.toLocaleString('ru-RU')
        },
        fileSize(value) {
            if (!value) return '0 B'
            if (value > 1024 * 1024) return `${(value / 1024 / 1024).toFixed(1)} MB`
            if (value > 1024) return `${(value / 1024).toFixed(1)} KB`
            return `${value} B`
        },
        statusColor(worker) {
            if (!worker.available) return 'grey'
            return worker.running ? 'success' : 'warning'
        }
    }
}
</script>

<template>
    <VSheet>
        <PageActions>
            <VBtn
                prepend-icon="mdi-refresh"
                :text="$t('Refresh')"
                :loading="loading"
                @click="load" />
            <VBtn
                class="ml-2"
                :prepend-icon="auto ? 'mdi-pause' : 'mdi-play'"
                :text="auto ? $t('Pause') : $t('Auto refresh')"
                variant="tonal"
                @click="auto = !auto" />
        </PageActions>

        <VRow class="mb-3" align="center">
            <VCol cols="12" md="4">
                <VSelect
                    v-model="interval"
                    :items="[10, 30, 60, 300]"
                    :label="$t('Interval, sec')"
                    density="compact" />
            </VCol>
            <VCol cols="12" md="8">
                <VSelect
                    v-model="selected"
                    :items="workerOptions"
                    :label="$t('Select worker')"
                    density="compact" />
            </VCol>
        </VRow>

        <VAlert
            v-if="workers.length === 0"
            type="info"
            variant="tonal"
            class="mb-4">
            {{ $t('No workers') }}
        </VAlert>

        <VRow v-else class="mb-4">
            <VCol
                v-for="worker in workers"
                :key="worker.key"
                cols="12"
                md="6">
                <VCard variant="tonal">
                    <VCardTitle class="d-flex align-center">
                        <VIcon
                            :color="statusColor(worker)"
                            :icon="worker.running ? 'mdi-cog-play' : 'mdi-cog-off'"
                            class="mr-2" />
                        {{ $t(worker.title_key) }}
                        <VSpacer />
                        <VChip
                            size="small"
                            :color="statusColor(worker)"
                            variant="tonal">
                            {{ worker.available ? (worker.running ? $t('Running') : $t('Stopped')) : $t('Unavailable') }}
                        </VChip>
                    </VCardTitle>
                    <VCardText>
                        <div class="text-body-2 mb-2">{{ $t(worker.description_key) }}</div>
                        <div class="d-flex flex-wrap ga-2">
                            <VChip size="small" prepend-icon="mdi-tray-full">
                                {{ $t('Queue') }}: {{ worker.queue ?? 0 }}
                            </VChip>
                            <VChip size="small" prepend-icon="mdi-account-multiple">
                                {{ $t('Active') }}: {{ worker.active ?? 0 }} / {{ worker.max_workers ?? 0 }}
                            </VChip>
                            <VChip size="small" prepend-icon="mdi-check-circle">
                                {{ $t('Processed') }}: {{ worker.processed ?? 0 }}
                            </VChip>
                            <VChip size="small" prepend-icon="mdi-alert-circle" color="error" variant="tonal">
                                {{ $t('Failed') }}: {{ worker.failed ?? 0 }}
                            </VChip>
                        </div>
                        <div class="text-caption mt-2">
                            {{ $t('Last activity') }}: {{ formatDate(worker.last_activity) }}
                        </div>
                        <VAlert
                            v-if="worker.last_error"
                            type="error"
                            variant="tonal"
                            density="compact"
                            class="mt-2">
                            {{ worker.last_error }}
                        </VAlert>
                    </VCardText>
                </VCard>
            </VCol>
        </VRow>

        <VCard v-if="selected" variant="outlined">
            <VCardTitle>{{ $t('Worker logs') }}</VCardTitle>
            <VCardText>
                <pre class="worker-log">{{ logs.length ? logs.join('\n') : $t('No log records') }}</pre>
                <div v-if="files.length" class="text-caption mt-2">
                    {{ $t('Files') }}:
                    <span v-for="file in files" :key="file.name" class="mr-3">
                        {{ file.name }} ({{ fileSize(file.size) }})
                    </span>
                </div>
            </VCardText>
        </VCard>
    </VSheet>
</template>

<style scoped>
.worker-log {
    white-space: pre-wrap;
    word-break: break-word;
    font-size: 12px;
    max-height: 500px;
    overflow: auto;
    margin: 0;
}
</style>
