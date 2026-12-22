<script>
import axios from 'axios'
import PageActions from '../chunks/PageActions.vue'
import PageWrapper from '../chunks/PageWrapper.vue'
import {
    createErrorNotification,
    createSuccessNotification
} from '../../js/helpers/notificationHelper.js'

export default {
    name: 'WebhooksPage',
    components: { PageActions, PageWrapper },
    data() {
        return {
            settings: {
                url: '',
                events: [],
                is_active: false
            },
            availableEvents: [],
            items: [],
            stats: {},
            total: 0,
            loading: false,
            saving: false,
            status: null,
            eventType: null,
            statuses: [ 'pending', 'sending', 'sent', 'failed' ],
            expanded: null,
            details: {}
        }
    },
    computed: {
        eventTypes() {
            return this.availableEvents.length
                ? this.availableEvents
                : [ 'incoming', 'outgoing', 'start', 'end', 'finish', 'lost', 'record' ]
        }
    },
    async created() {
        this.$store.commit('setTitle', this.$t('Webhooks'))
        await this.loadAll()
    },
    methods: {
        async loadAll() {
            await Promise.all([ this.loadSettings(), this.loadDeliveries() ])
        },
        async loadSettings() {
            try {
                const res = await axios.get('/webhooks/settings')
                this.availableEvents = res.data.available_events || []
                this.settings = {
                    url: res.data.url || '',
                    events: Array.isArray(res.data.events) ? [ ...res.data.events ] : [],
                    is_active: Boolean(res.data.is_active)
                }
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(
                    e.response?.data?.detail || e.response?.data?.message || this.$t('Failed to load webhooks')
                ))
            }
        },
        async loadDeliveries() {
            this.loading = true
            try {
                const res = await axios.get('/webhooks/deliveries', {
                    params: {
                        limit: 200,
                        status: this.status || undefined,
                        event_type: this.eventType || undefined
                    }
                })
                this.items = res.data.items || []
                this.stats = res.data.stats || {}
                this.total = res.data.total || 0
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(
                    e.response?.data?.detail || e.response?.data?.message || this.$t('Failed to load webhooks')
                ))
            } finally {
                this.loading = false
            }
        },
        async saveSettings() {
            this.saving = true
            try {
                const res = await axios.put('/webhooks/settings', {
                    url: (this.settings.url || '').trim(),
                    events: this.settings.events,
                    is_active: Boolean(this.settings.is_active)
                })
                this.settings = {
                    url: res.data.url || '',
                    events: Array.isArray(res.data.events) ? [ ...res.data.events ] : [],
                    is_active: Boolean(res.data.is_active)
                }
                this.$store.commit('addNotification', createSuccessNotification(this.$t('Settings saved')))
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(
                    e.response?.data?.detail || e.response?.data?.message || this.$t('Failed to save webhook settings')
                ))
            } finally {
                this.saving = false
            }
        },
        async toggle(item) {
            if (this.expanded === item.id) {
                this.expanded = null
                return
            }
            this.expanded = item.id
            if (this.details[item.id]) {
                return
            }
            try {
                const res = await axios.get(`/webhooks/deliveries/${item.id}`)
                this.details = { ...this.details, [ item.id ]: res.data }
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(
                    e.response?.data?.detail || e.response?.data?.message || this.$t('Error')
                ))
            }
        },
        async retry(item) {
            try {
                await axios.post(`/webhooks/deliveries/${item.id}/retry`)
                this.$store.commit('addNotification', createSuccessNotification(this.$t('Queued for retry')))
                this.details = { ...this.details, [ item.id ]: null }
                await this.loadDeliveries()
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(
                    e.response?.data?.detail || e.response?.data?.message || this.$t('Error')
                ))
            }
        },
        canRetry(item) {
            return item.status === 'failed' || item.status === 'pending'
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
        pretty(value) {
            return JSON.stringify(value, null, 2)
        }
    }
}
</script>

<template>
    <PageWrapper>
        <PageActions>
            <VBtn
                prepend-icon="mdi-refresh"
                :text="$t('Refresh')"
                :loading="loading"
                @click="loadAll" />
            <VBtn
                class="ml-2"
                color="primary"
                prepend-icon="mdi-content-save"
                :text="$t('Save')"
                :loading="saving"
                @click="saveSettings" />
        </PageActions>

        <VCard
            class="ma-2"
            variant="tonal">
            <VCardTitle class="text-subtitle-1">
                {{ $t('Webhook settings') }}
            </VCardTitle>
            <VCardText>
                <VTextField
                    v-model="settings.url"
                    :label="$t('Endpoint URL')"
                    placeholder="https://example.com/webhook"
                    density="compact"
                    class="mb-3"
                    hide-details="auto" />
                <div class="text-subtitle-2 mb-1">
                    {{ $t('Events') }}
                </div>
                <div class="d-flex flex-wrap ga-2 mb-2">
                    <VCheckbox
                        v-for="event in eventTypes"
                        :key="event"
                        v-model="settings.events"
                        :label="event"
                        :value="event"
                        density="compact"
                        hide-details />
                </div>
                <VSwitch
                    v-model="settings.is_active"
                    :label="$t('Enabled')"
                    color="primary"
                    density="compact"
                    hide-details />
                <VAlert
                    type="info"
                    variant="tonal"
                    density="compact"
                    class="mt-3">
                    {{ $t('Outbound webhook help') }}
                </VAlert>
            </VCardText>
        </VCard>

        <VCard
            class="ma-2"
            variant="tonal">
            <VCardTitle class="text-subtitle-1">
                {{ $t('Deliveries') }}
            </VCardTitle>
            <VCardText>
                <div class="d-flex flex-wrap ga-2 mb-3">
                    <VChip color="info" variant="tonal">{{ $t('pending') }}: {{ stats.pending ?? 0 }}</VChip>
                    <VChip color="warning" variant="tonal">{{ $t('sending') }}: {{ stats.sending ?? 0 }}</VChip>
                    <VChip color="success" variant="tonal">{{ $t('sent') }}: {{ stats.sent ?? 0 }}</VChip>
                    <VChip color="error" variant="tonal">{{ $t('failed') }}: {{ stats.failed ?? 0 }}</VChip>
                    <VChip variant="tonal">{{ $t('All') }}: {{ total }}</VChip>
                </div>

                <VRow class="mb-2" align="center">
                    <VCol cols="12" md="3">
                        <VSelect
                            v-model="status"
                            :items="statuses"
                            :label="$t('Status')"
                            clearable
                            density="compact"
                            @update:model-value="loadDeliveries" />
                    </VCol>
                    <VCol cols="12" md="3">
                        <VSelect
                            v-model="eventType"
                            :items="eventTypes"
                            :label="$t('Event')"
                            clearable
                            density="compact"
                            @update:model-value="loadDeliveries" />
                    </VCol>
                </VRow>

                <VTable density="compact" class="elevation-1">
                    <thead>
                        <tr>
                            <th>{{ $t('Created') }}</th>
                            <th>{{ $t('Event') }}</th>
                            <th>{{ $t('Call') }}</th>
                            <th>{{ $t('Status') }}</th>
                            <th>{{ $t('Attempts') }}</th>
                            <th>{{ $t('HTTP status') }}</th>
                            <th>{{ $t('Delivered') }}</th>
                            <th />
                        </tr>
                    </thead>
                    <tbody>
                        <template v-for="item in items" :key="item.id">
                            <tr @click="toggle(item)">
                                <td>{{ formatDate(item.created_at) }}</td>
                                <td>
                                    <VChip size="small" variant="tonal">{{ item.event_type }}</VChip>
                                </td>
                                <td>
                                    {{ item.call_id ?? '—' }}
                                    <div class="text-caption">{{ item.call_session_id }}</div>
                                </td>
                                <td>
                                    <VChip
                                        size="small"
                                        :color="statusColor(item.status)"
                                        variant="tonal">
                                        {{ $t(item.status) }}
                                    </VChip>
                                    <div v-if="item.last_error" class="text-error text-caption">
                                        {{ item.last_error }}
                                    </div>
                                </td>
                                <td>{{ item.attempts }} / {{ item.max_attempts }}</td>
                                <td>{{ item.http_status ?? '—' }}</td>
                                <td>{{ formatDate(item.delivered_at) }}</td>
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
                                <td colspan="8">
                                    <VSheet class="pa-2">
                                        <div class="text-caption mb-1">{{ $t('Endpoint URL') }}</div>
                                        <code>{{ item.url }}</code>
                                        <div v-if="item.last_error" class="text-error mt-2">
                                            {{ $t('Error') }}: {{ item.last_error }}
                                        </div>
                                        <template v-if="details[item.id]">
                                            <template v-if="details[item.id].response_excerpt">
                                                <div class="text-caption mt-2 mb-1">{{ $t('Response') }}</div>
                                                <pre class="webhook-json">{{ details[item.id].response_excerpt }}</pre>
                                            </template>
                                            <div class="text-caption mt-2 mb-1">{{ $t('Payload') }}</div>
                                            <pre class="webhook-json">{{ pretty(details[item.id].payload) }}</pre>
                                        </template>
                                        <div v-else class="text-caption mt-2">
                                            {{ $t('Loading') }}...
                                        </div>
                                    </VSheet>
                                </td>
                            </tr>
                        </template>
                    </tbody>
                </VTable>
                <div v-if="items.length === 0" class="text-caption mt-2">
                    {{ $t('No data') }}
                </div>
            </VCardText>
        </VCard>
    </PageWrapper>
</template>

<style scoped>
.webhook-json {
    max-height: 360px;
    overflow: auto;
    white-space: pre-wrap;
    word-break: break-word;
    font-size: 12px;
    margin: 0;
}
</style>
