<script>
import axios from 'axios'
import PageActions from '../chunks/PageActions.vue'
import ModalDialog from '../chunks/ModalDialog.vue'
import { createErrorNotification, createSuccessNotification } from '../../js/helpers/notificationHelper.js'

export default {
    name: 'SchedulerPage',
    components: { ModalDialog, PageActions },
    data() {
        return {
            jobs: [],
            health: null,
            loading: false,
            editOpen: false,
            historyOpen: false,
            historyJob: null,
            runs: [],
            model: {
                key: null,
                title: null,
                cron: '',
                timezone: 'Europe/Moscow',
                enabled: true,
                next_runs: []
            },
            presets: [
                { label: 'Every 10 minutes', cron: '*/10 * * * *' },
                { label: 'Every hour', cron: '0 * * * *' },
                { label: 'Every 4 hours', cron: '0 */4 * * *' },
                { label: 'Every day at 09:00', cron: '0 9 * * *' }
            ],
            handler: null
        }
    },
    computed: {
        schedulerRunning() {
            return this.health?.scheduler?.running === true
        }
    },
    async created() {
        this.$store.commit('setTitle', this.$t('Scheduler'))
        await this.load()
        this.handler = setInterval(this.load, 5000)
    },
    unmounted() {
        clearInterval(this.handler)
    },
    methods: {
        async load() {
            this.loading = true
            try {
                const [ jobs, health ] = await Promise.all([
                    axios.get('/admin/scheduler/jobs'),
                    axios.get('/admin/scheduler/health')
                ])
                this.jobs = jobs.data
                this.health = health.data
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(e.response?.data?.message || this.$t('Failed to load scheduler')))
            } finally {
                this.loading = false
            }
        },
        async runJob(job) {
            try {
                await axios.post(`/admin/scheduler/jobs/${job.key}/run`)
                this.$store.commit('addNotification', createSuccessNotification(`${this.$t('Started')}: ${job.title}`))
                await this.load()
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(e.response?.data?.message || this.$t('Run failed')))
            }
        },
        async toggleJob(job) {
            const action = job.enabled ? 'pause' : 'resume'
            try {
                await axios.post(`/admin/scheduler/jobs/${job.key}/${action}`)
                await this.load()
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(e.response?.data?.message || this.$t('Error')))
            }
        },
        openEdit(job) {
            this.model = {
                key: job.key,
                title: job.title,
                cron: job.cron,
                timezone: job.timezone,
                enabled: job.enabled,
                next_runs: job.next_runs || []
            }
            this.editOpen = true
        },
        applyPreset(cron) {
            this.model.cron = cron
        },
        async saveJob() {
            try {
                const res = await axios.put(`/admin/scheduler/jobs/${this.model.key}`, {
                    cron: this.model.cron,
                    timezone: this.model.timezone,
                    enabled: this.model.enabled
                })
                this.model.next_runs = res.data.next_runs || []
                this.editOpen = false
                this.$store.commit('addNotification', createSuccessNotification(this.$t('Schedule saved')))
                await this.load()
            } catch (e) {
                this.$store.commit('addNotification', createErrorNotification(e.response?.data?.message || this.$t('Check cron')))
            }
        },
        async openHistory(job) {
            this.historyJob = job
            try {
                const res = await axios.get(`/admin/scheduler/jobs/${job.key}/runs?limit=50`)
                this.runs = res.data
                this.historyOpen = true
            } catch {
                this.$store.commit('addNotification', createErrorNotification(this.$t('Failed to load history')))
            }
        },
        async pauseAll() {
            await axios.post('/admin/scheduler/pause-all')
            await this.load()
        },
        async resumeAll() {
            await axios.post('/admin/scheduler/resume-all')
            await this.load()
        },
        formatDate(value) {
            if (!value) return '—'
            const d = new Date(value)
            return isNaN(d.getTime()) ? value : d.toLocaleString('ru-RU')
        },
        statusColor(status) {
            if (status === 'success') return 'success'
            if (status === 'failed') return 'error'
            if (status === 'running') return 'info'
            return 'grey'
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
                prepend-icon="mdi-pause"
                :text="$t('Pause all')"
                variant="tonal"
                @click="pauseAll" />
            <VBtn
                class="ml-2"
                prepend-icon="mdi-play"
                :text="$t('Resume all')"
                variant="tonal"
                @click="resumeAll" />
        </PageActions>

        <VAlert
            v-if="health && !schedulerRunning"
            type="warning"
            variant="tonal"
            class="mb-4">
            {{ $t('Scheduler is not running. Check CALLS_ENABLE_SCHEDULER.') }}
        </VAlert>

        <VRow v-if="health" class="mb-4">
            <VCol cols="12" md="3">
                <VCard variant="tonal" class="fill-height">
                    <VCardText>
                        <div class="text-caption">{{ $t('Scheduler') }}</div>
                        <div class="text-h6">{{ schedulerRunning ? $t('Running') : $t('Stopped') }}</div>
                        <div class="text-caption">{{ $t('Jobs') }}: {{ health.scheduler?.jobs ?? 0 }}</div>
                    </VCardText>
                </VCard>
            </VCol>
            <VCol cols="12" md="3">
                <VCard variant="tonal" class="fill-height">
                    <VCardText>
                        <div class="text-caption">{{ $t('Database') }}</div>
                        <div class="text-h6">{{ health.database?.ok ? 'OK' : $t('Error') }}</div>
                    </VCardText>
                </VCard>
            </VCol>
            <VCol cols="12" md="3">
                <VCard variant="tonal" class="fill-height">
                    <VCardText>
                        <div class="text-caption">{{ $t('Speech analyzer') }}</div>
                        <div class="text-h6">{{ health.speech_analyzer?.success ? 'OK' : $t('Not configured') }}</div>
                    </VCardText>
                </VCard>
            </VCol>
            <VCol cols="12" md="3">
                <VCard variant="tonal" class="fill-height">
                    <VCardText>
                        <div class="text-caption">Novofon</div>
                        <div class="text-h6">{{ health.novofon?.configured ? $t('Configured') : $t('Not configured') }}</div>
                        <div class="text-caption">{{ $t('Last sync') }}: {{ formatDate(health.novofon?.last_sync) }}</div>
                    </VCardText>
                </VCard>
            </VCol>
        </VRow>

        <VCard
            v-for="job in jobs"
            :key="job.key"
            variant="text" border="md" class="border-dashed mb-4">
            <VCardTitle class="d-flex align-center">
                <VIcon
                    :color="job.enabled ? 'success' : 'grey'"
                    :icon="job.enabled ? 'mdi-calendar-check' : 'mdi-calendar-remove'"
                    class="mr-2" />
                {{ job.title }}
                <VChip
                    size="small"
                    class="ml-3"
                    :color="job.enabled ? 'success' : 'grey'"
                    variant="tonal">
                    {{ job.enabled ? $t('Enabled') : $t('Pause') }}
                </VChip>
                <VSpacer />
                <VProgressCircular
                    v-if="job.running"
                    indeterminate
                    size="20"
                    color="info" />
            </VCardTitle>
            <VCardText>
                <div class="text-body-2 mb-2">{{ job.description }}</div>
                <div class="d-flex flex-wrap align-center ga-2">
                    <VChip size="small" prepend-icon="mdi-clock-outline">{{ job.cron }}</VChip>
                    <VChip size="small" prepend-icon="mdi-earth">{{ job.timezone }}</VChip>
                    <VChip size="small" prepend-icon="mdi-calendar-arrow-right">
                        {{ $t('Next run') }}: {{ formatDate(job.next_run_at) }}
                    </VChip>
                    <VChip
                        v-if="job.last_run"
                        size="small"
                        :color="statusColor(job.last_run.status)"
                        variant="tonal">
                        {{ $t('Last run') }}: {{ job.last_run.status }} · {{ job.last_run.duration_ms }} ms
                    </VChip>
                </div>
                <VAlert
                    v-if="job.last_run?.error"
                    type="error"
                    variant="tonal"
                    density="compact"
                    class="mt-3">
                    {{ job.last_run.error }}
                </VAlert>
            </VCardText>
            <VCardActions>
                <VBtn
                    prepend-icon="mdi-play"
                    :text="$t('Run')"
                    :disabled="job.running || !job.enabled"
                    @click="runJob(job)" />
                <VBtn
                    :prepend-icon="job.enabled ? 'mdi-pause' : 'mdi-play'"
                    :text="job.enabled ? $t('Pause') : $t('Resume')"
                    variant="text"
                    @click="toggleJob(job)" />
                <VBtn
                    prepend-icon="mdi-pencil"
                    :text="$t('Schedule')"
                    variant="text"
                    @click="openEdit(job)" />
                <VBtn
                    prepend-icon="mdi-history"
                    :text="$t('History')"
                    variant="text"
                    @click="openHistory(job)" />
            </VCardActions>
        </VCard>

        <ModalDialog
            v-model="editOpen"
            :title="`${$t('Schedule')}: ${model.title}`">
            <VTextField
                v-model="model.cron"
                label="Cron"
                placeholder="0 */4 * * *"
                class="mb-3" />
            <div class="d-flex flex-wrap ga-2 mb-3">
                <VChip
                    v-for="preset in presets"
                    :key="preset.cron"
                    size="small"
                    @click="applyPreset(preset.cron)">
                    {{ $t(preset.label) }}
                </VChip>
            </div>
            <VTextField
                v-model="model.timezone"
                :label="$t('Timezone')"
                class="mb-3" />
            <VSwitch
                v-model="model.enabled"
                :label="$t('Enabled')"
                class="mb-3" />
            <div class="text-caption mb-2">{{ $t('Next runs') }}:</div>
            <div class="d-flex flex-wrap ga-2">
                <VChip
                    v-for="item in model.next_runs"
                    :key="item"
                    size="small"
                    variant="tonal">
                    {{ formatDate(item) }}
                </VChip>
            </div>
            <template #actions>
                <VBtn
                    prepend-icon="mdi-content-save"
                    :text="$t('Save')"
                    @click="saveJob" />
            </template>
        </ModalDialog>

        <ModalDialog
            v-model="historyOpen"
            :title="`${$t('History')}: ${historyJob?.title || ''}`">
            <VTable density="compact">
                <thead>
                    <tr>
                        <th>{{ $t('Start') }}</th>
                        <th>{{ $t('Trigger') }}</th>
                        <th>{{ $t('Status') }}</th>
                        <th>{{ $t('Duration') }}</th>
                        <th>{{ $t('Error') }}</th>
                    </tr>
                </thead>
                <tbody>
                    <tr v-for="run in runs" :key="run.id">
                        <td>{{ formatDate(run.started_at) }}</td>
                        <td>{{ run.trigger }}</td>
                        <td>
                            <VChip
                                size="small"
                                :color="statusColor(run.status)"
                                variant="tonal">
                                {{ run.status }}
                            </VChip>
                        </td>
                        <td>{{ run.duration_ms ?? '—' }} ms</td>
                        <td class="text-error">{{ run.error || '' }}</td>
                    </tr>
                    <tr v-if="runs.length === 0">
                        <td colspan="5" class="text-center text-medium-emphasis">{{ $t('No runs yet') }}</td>
                    </tr>
                </tbody>
            </VTable>
        </ModalDialog>
    </VSheet>
</template>
