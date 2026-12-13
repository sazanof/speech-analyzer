<script>
import axios from 'axios'
import PageActions from '../chunks/PageActions.vue'
import { createErrorNotification } from '../../js/helpers/notificationHelper.js'

export default {
    name: 'LogsPage',
    components: { PageActions },
    data() {
        return {
            items: [],
            files: [],
            logFile: null,
            rotation: null,
            loading: false,
            auto: true,
            interval: 30,
            event: null,
            status: null,
            query: '',
            expanded: null,
            handler: null,
            events: [
                'incoming', 'outgoing', 'start', 'end', 'finish', 'lost', 'record'
            ],
            statuses: ['received', 'success', 'duplicate', 'failed']
        }
    },
    async created() {
        this.$store.commit('setTitle', this.$t('Webhook logs'))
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
                const res = await axios.get('/admin/logs/webhooks', {
                    params: {
                        limit: 300,
                        event: this.event || undefined,
                        status: this.status || undefined,
                        q: this.query || undefined
                    }
                })
                this.items = (res.data.items || []).slice().reverse()
                this.files = res.data.files || []
                this.logFile = res.data.log_file
                this.rotation = res.data.rotation
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(e.response?.data?.message || this.$t('Failed to load logs')))
            } finally {
                this.loading = false
            }
        },
        formatDate(value) {
            if (!value) return '—'
            const d = new Date(value)
            return isNaN(d.getTime()) ? value : d.toLocaleString('ru-RU')
        },
        statusColor(status) {
            if (status === 'success') return 'success'
            if (status === 'failed') return 'error'
            if (status === 'duplicate') return 'warning'
            return 'info'
        },
        toggle(item) {
            const key = `${item.timestamp}-${item.call_session_id}-${item.status}`
            this.expanded = this.expanded === key ? null : key
        },
        pretty(value) {
            return JSON.stringify(value, null, 2)
        },
        fileSize(value) {
            if (!value) return '0 B'
            if (value > 1024 * 1024) return `${(value / 1024 / 1024).toFixed(1)} MB`
            if (value > 1024) return `${(value / 1024).toFixed(1)} KB`
            return `${value} B`
        }
    }
}
</script>

<template>
    <VSheet class="pa-4">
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
            <VCol cols="12" md="3">
                <VSelect
                    v-model="interval"
                    :items="[10, 30, 60, 300]"
                    :label="$t('Interval, sec')"
                    density="compact" />
            </VCol>
            <VCol cols="12" md="3">
                <VSelect
                    v-model="event"
                    :items="events"
                    :label="$t('Event')"
                    clearable
                    density="compact" />
            </VCol>
            <VCol cols="12" md="3">
                <VSelect
                    v-model="status"
                    :items="statuses"
                    :label="$t('Status')"
                    clearable
                    density="compact" />
            </VCol>
            <VCol cols="12" md="3">
                <VTextField
                    v-model="query"
                    :label="$t('Search')"
                    clearable
                    density="compact"
                    @keyup.enter="load" />
            </VCol>
        </VRow>

        <VAlert
            v-if="logFile"
            type="info"
            variant="tonal"
            density="compact"
            class="mb-3">
            {{ $t('File') }}: <code>{{ logFile }}</code>
            <span v-if="rotation"> · {{ $t('Rotation') }} {{ fileSize(rotation.max_bytes) }}, {{ $t('Kept files') }} {{ rotation.backups }}</span>
        </VAlert>

        <VTable density="compact" class="elevation-1">
            <thead>
                <tr>
                    <th>{{ $t('Time') }}</th>
                    <th>{{ $t('Event') }}</th>
                    <th>{{ $t('Status') }}</th>
                    <th>{{ $t('Call session') }}</th>
                    <th>IP</th>
                    <th />
                </tr>
            </thead>
            <tbody>
                <template v-for="item in items" :key="`${item.timestamp}-${item.call_session_id}-${item.status}`">
                    <tr @click="toggle(item)">
                        <td>{{ formatDate(item.timestamp) }}</td>
                        <td>
                            <VChip size="small" variant="tonal">{{ item.event }}</VChip>
                        </td>
                        <td>
                            <VChip
                                size="small"
                                :color="statusColor(item.status)"
                                variant="tonal">
                                {{ item.status }}
                            </VChip>
                        </td>
                        <td>{{ item.call_session_id }}</td>
                        <td>{{ item.ip }}</td>
                        <td>
                            <VIcon
                                :icon="expanded === `${item.timestamp}-${item.call_session_id}-${item.status}` ? 'mdi-chevron-up' : 'mdi-chevron-down'" />
                        </td>
                    </tr>
                    <tr v-if="expanded === `${item.timestamp}-${item.call_session_id}-${item.status}`">
                        <td colspan="6">
                            <VSheet class="pa-2">
                                <div v-if="item.error" class="text-error mb-2">{{ item.error }}</div>
                                <pre class="log-payload">{{ pretty(item.payload) }}</pre>
                            </VSheet>
                        </td>
                    </tr>
                </template>
                <tr v-if="items.length === 0">
                    <td colspan="6" class="text-center text-medium-emphasis py-6">
                        {{ $t('No records') }}
                    </td>
                </tr>
            </tbody>
        </VTable>

        <div v-if="files.length" class="mt-4 text-caption">
            {{ $t('Files') }}:
            <span v-for="file in files" :key="file.name" class="mr-3">
                {{ file.name }} ({{ fileSize(file.size) }})
            </span>
        </div>
    </VSheet>
</template>

<style scoped>
.log-payload {
    white-space: pre-wrap;
    word-break: break-word;
    font-size: 12px;
    max-height: 400px;
    overflow: auto;
    margin: 0;
}
</style>
