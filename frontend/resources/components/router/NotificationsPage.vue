<script>
import axios from 'axios'
import PageActions from '../chunks/PageActions.vue'
import { createErrorNotification, createSuccessNotification } from '../../js/helpers/notificationHelper.js'

export default {
    name: 'NotificationsPage',
    components: { PageActions },
    data() {
        return {
            items: [],
            stats: {},
            smtp: null,
            loading: false,
            auto: true,
            interval: 10,
            handler: null,
            status: null,
            eventType: null,
            query: '',
            expanded: null,
            statuses: [ 'pending', 'sending', 'sent', 'failed' ],
            eventTypes: [ 'lost_call', 'search_report', 'operator_workload' ]
        }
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
    async created() {
        this.$store.commit('setTitle', this.$t('Email notifications'))
        await this.load()
        this.startTimer()
    },
    unmounted() {
        this.stopTimer()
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
                const res = await axios.get('/admin/notifications', {
                    params: {
                        limit: 300,
                        status: this.status || undefined,
                        event_type: this.eventType || undefined,
                        q: this.query || undefined
                    }
                })
                this.items = res.data.items || []
                this.stats = res.data.stats || {}
                this.smtp = res.data.smtp || null
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(e.response?.data?.message || this.$t('Failed to load notifications')))
            } finally {
                this.loading = false
            }
        },
        async retry(item) {
            try {
                await axios.post(`/admin/notifications/${item.id}/retry`)
                this.$store.commit('addNotification', createSuccessNotification(this.$t('Queued for retry')))
                await this.load()
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(e.response?.data?.message || this.$t('Error')))
            }
        },
        async retryFailed() {
            try {
                const res = await axios.post('/admin/notifications/retry-failed')
                const count = res.data.queued || 0
                this.$store.commit('addNotification', createSuccessNotification(`${this.$t('Queued for retry')}: ${count}`))
                await this.load()
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(e.response?.data?.message || this.$t('Error')))
            }
        },
        async processNow() {
            try {
                await axios.post('/admin/notifications/process')
                this.$store.commit('addNotification', createSuccessNotification(this.$t('Queue processing started')))
                await this.load()
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(e.response?.data?.message || this.$t('Error')))
            }
        },
        formatDate(value) {
            if (!value) return '—'
            const d = new Date(value)
            return isNaN(d.getTime()) ? value : d.toLocaleString('ru-RU')
        },
        statusColor(status) {
            if (status === 'sent') return 'success'
            if (status === 'failed') return 'error'
            if (status === 'sending') return 'warning'
            return 'info'
        },
        canRetry(item) {
            return item.status === 'failed' || item.status === 'pending'
        },
        toggle(item) {
            this.expanded = this.expanded === item.id ? null : item.id
        },
        pretty(value) {
            return JSON.stringify(value, null, 2)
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
            <VBtn
                class="ml-2"
                prepend-icon="mdi-send-clock"
                :text="$t('Process queue')"
                variant="tonal"
                @click="processNow" />
            <VBtn
                class="ml-2"
                prepend-icon="mdi-refresh-auto"
                :text="$t('Retry all failed')"
                color="warning"
                variant="tonal"
                @click="retryFailed" />
        </PageActions>

        <VAlert
            v-if="smtp && !smtp.configured"
            type="warning"
            variant="tonal"
            density="compact"
            class="mb-3">
            {{ $t('SMTP is not configured. Set CALLS_SMTP_HOST in environment variables.') }}
        </VAlert>
        <VAlert
            v-else-if="smtp"
            type="info"
            variant="tonal"
            density="compact"
            class="mb-3">
            {{ $t('SMTP server') }}: <code>{{ smtp.host }}:{{ smtp.port }}</code>
            · {{ $t('From') }}: <code>{{ smtp.from }}</code>
            · TLS: {{ smtp.tls ? $t('Yes') : $t('No') }}
            · {{ $t('Auth') }}: {{ smtp.auth ? $t('Yes') : $t('No') }}
        </VAlert>

        <div class="d-flex flex-wrap ga-2 mb-3">
            <VChip color="info" variant="tonal">{{ $t('pending') }}: {{ stats.pending ?? 0 }}</VChip>
            <VChip color="warning" variant="tonal">{{ $t('sending') }}: {{ stats.sending ?? 0 }}</VChip>
            <VChip color="success" variant="tonal">{{ $t('sent') }}: {{ stats.sent ?? 0 }}</VChip>
            <VChip color="error" variant="tonal">{{ $t('failed') }}: {{ stats.failed ?? 0 }}</VChip>
        </div>

        <VRow class="mb-3" align="center">
            <VCol cols="12" md="3">
                <VSelect
                    v-model="interval"
                    :items="[ 10, 30, 60, 300 ]"
                    :label="$t('Interval, sec')"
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
                <VSelect
                    v-model="eventType"
                    :items="eventTypes"
                    :label="$t('Event')"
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

        <VTable density="compact" class="elevation-1">
            <thead>
                <tr>
                    <th>{{ $t('Created') }}</th>
                    <th>{{ $t('Recipient') }}</th>
                    <th>{{ $t('Subject') }}</th>
                    <th>{{ $t('Type') }}</th>
                    <th>{{ $t('Status') }}</th>
                    <th>{{ $t('Attempts') }}</th>
                    <th>{{ $t('Next attempt') }}</th>
                    <th>{{ $t('Sent at') }}</th>
                    <th />
                </tr>
            </thead>
            <tbody>
                <template v-for="item in items" :key="item.id">
                    <tr @click="toggle(item)">
                        <td>{{ formatDate(item.created_at) }}</td>
                        <td>{{ item.recipient }}</td>
                        <td>
                            {{ item.subject }}
                            <VIcon
                                v-if="item.has_attachments"
                                icon="mdi-paperclip"
                                size="small" />
                            <div v-if="item.last_error" class="text-error text-caption">
                                {{ item.last_error }}
                            </div>
                        </td>
                        <td>
                            <VChip size="small" variant="tonal">{{ item.event_type }}</VChip>
                        </td>
                        <td>
                            <VChip
                                size="small"
                                :color="statusColor(item.status)"
                                variant="tonal">
                                {{ $t(item.status) }}
                            </VChip>
                        </td>
                        <td>{{ item.attempts }} / {{ item.max_attempts }}</td>
                        <td>{{ formatDate(item.next_attempt_at) }}</td>
                        <td>{{ formatDate(item.sent_at) }}</td>
                        <td class="text-no-wrap">
                            <VBtn
                                v-if="canRetry(item)"
                                size="x-small"
                                variant="tonal"
                                color="warning"
                                :text="$t('Retry')"
                                @click.stop="retry(item)" />
                            <VIcon
                                class="ml-2"
                                :icon="expanded === item.id ? 'mdi-chevron-up' : 'mdi-chevron-down'" />
                        </td>
                    </tr>
                    <tr v-if="expanded === item.id">
                        <td colspan="9">
                            <VSheet class="pa-2">
                                <div v-if="item.attachment_names.length" class="mb-2">
                                    {{ $t('Attachments') }}:
                                    <VChip
                                        v-for="name in item.attachment_names"
                                        :key="name"
                                        size="small"
                                        variant="tonal"
                                        class="mr-1">
                                        {{ name }}
                                    </VChip>
                                </div>
                                <div v-if="item.last_error" class="text-error mb-2">
                                    {{ $t('Error') }}: {{ item.last_error }}
                                </div>
                                <div class="text-caption mb-1">{{ $t('Body') }}</div>
                                <pre class="notification-body">{{ item.body }}</pre>
                                <template v-if="item.payload">
                                    <div class="text-caption mt-2 mb-1">{{ $t('Payload') }}</div>
                                    <pre class="notification-body">{{ pretty(item.payload) }}</pre>
                                </template>
                            </VSheet>
                        </td>
                    </tr>
                </template>
                <tr v-if="items.length === 0">
                    <td colspan="9" class="text-center text-medium-emphasis py-6">
                        {{ $t('No records') }}
                    </td>
                </tr>
            </tbody>
        </VTable>
    </VSheet>
</template>

<style scoped>
.notification-body {
    white-space: pre-wrap;
    word-break: break-word;
    font-size: 12px;
    max-height: 300px;
    overflow: auto;
    margin: 0;
}
</style>
